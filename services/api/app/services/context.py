"""Builds the prompt for a run from the branch history within the model's context budget.

Token counts are estimated (≈3 characters per token plus per-message overhead), which
overestimates for English text. Calling the server's /tokenize for every message
would add a round trip per message to every run, and an underestimate only costs
an HTTP 400 from the model server, which is reported as `model_request_rejected`.
"""

import json
import math
from dataclasses import dataclass, field

from app.errors import AppError
from app.services.model_gateway import ChatMessage

CHARS_PER_TOKEN = 3
MESSAGE_OVERHEAD_TOKENS = 4
# Rough cost of one downscaled image for a vision model (varies by model and projector).
IMAGE_TOKENS = 800


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) + MESSAGE_OVERHEAD_TOKENS


@dataclass
class HistoryItem:
    role: str  # "user" | "assistant" | "tool"
    text: str
    images: list[str] = field(default_factory=list)  # data URIs, vision models only
    # An earlier reply's tool use, replayed as the model's own structured calls (not as
    # text it could imitate): an assistant turn with tool_calls, then one "tool" turn per
    # call. Items of one reply share `group`, so they are kept or dropped together.
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    group: int | None = None

    @property
    def structured(self) -> bool:
        return bool(self.tool_calls) or self.role == "tool"

    @property
    def cost(self) -> int:
        calls = estimate_tokens(json.dumps(self.tool_calls)) if self.tool_calls else 0
        return estimate_tokens(self.text) + IMAGE_TOKENS * len(self.images) + calls

    def content(self) -> str | list[dict]:
        if not self.images:
            return self.text
        return [{"type": "text", "text": self.text}] + [
            {"type": "image_url", "image_url": {"url": uri}} for uri in self.images
        ]


@dataclass
class BuiltContext:
    messages: list[ChatMessage]
    estimated_tokens: int
    dropped_messages: int


def context_budget(
    context_tokens: int | None, max_output_tokens: int | None, safety_margin: int
) -> int | None:
    """Tokens available for the prompt, or None when the context size is unknown."""
    if not context_tokens:
        return None
    reserved = max_output_tokens or context_tokens // 4
    return max(context_tokens - reserved - safety_margin, 0)


def _merge_consecutive(history: list[HistoryItem]) -> list[HistoryItem]:
    # Some chat templates (e.g. Mistral's) reject two consecutive turns with the same role,
    # which happens when an assistant turn failed or was cancelled with no output.
    # Structured tool turns are never merged: their order is what the template expects.
    merged: list[HistoryItem] = []
    for item in history:
        if not item.structured and not item.text and not item.images:
            continue
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and previous.role == item.role
            and not previous.structured
            and not item.structured
        ):
            merged[-1] = HistoryItem(
                item.role,
                f"{previous.text}\n\n{item.text}",
                previous.images + item.images,
                group=previous.group if previous.group is not None else item.group,
            )
        else:
            merged.append(item)
    return merged


def _units(turns: list[HistoryItem]) -> list[list[HistoryItem]]:
    """Turns that must be kept or dropped together: one reply's tool calls, their results
    and its answer (same `group`); every other turn on its own."""
    units: list[list[HistoryItem]] = []
    for item in turns:
        if units and item.group is not None and units[-1][-1].group == item.group:
            units[-1].append(item)
        else:
            units.append([item])
    return units


def _message(item: HistoryItem) -> ChatMessage:
    if item.role == "tool":
        return ChatMessage(role="tool", tool_call_id=item.tool_call_id, content=item.text)
    if item.tool_calls:
        return ChatMessage(role="assistant", content=item.text or None, tool_calls=item.tool_calls)
    return ChatMessage(role=item.role, content=item.content())  # type: ignore[arg-type]


def build_context(
    system_prompt: str, history: list[HistoryItem], budget: int | None
) -> BuiltContext:
    """Keep the system prompt and the newest turns; drop the oldest turns to fit `budget`."""
    turns = _merge_consecutive(history)
    if not turns or turns[-1].role != "user":
        raise AppError(422, "no_user_message", "The prompt must end with a user message")

    system_cost = estimate_tokens(system_prompt) if system_prompt else 0
    kept_units: list[list[HistoryItem]] = []
    used = system_cost
    for index, unit in enumerate(reversed(_units(turns))):
        cost = sum(item.cost for item in unit)
        if budget is not None and used + cost > budget:
            if index == 0:
                raise AppError(
                    422,
                    "context_overflow",
                    "The message is too long for the model's context window",
                    estimated_tokens=used + cost,
                    budget_tokens=budget,
                )
            break
        kept_units.append(unit)
        used += cost
    kept_units.reverse()

    # A history that starts with an assistant turn confuses some templates; trim it.
    while len(kept_units) > 1 and kept_units[0][0].role != "user":
        used -= sum(item.cost for item in kept_units.pop(0))
    kept = [item for unit in kept_units for item in unit]

    messages = [ChatMessage(role="system", content=system_prompt)] if system_prompt else []
    messages += [_message(item) for item in kept]
    return BuiltContext(
        messages=messages, estimated_tokens=used, dropped_messages=len(turns) - len(kept)
    )
