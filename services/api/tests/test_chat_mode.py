"""Chat and Code chats (Conversation.mode): which tools each offers, and that a Chat
searches the web without asking but asks before opening a link nobody gave it."""

import httpx
import pytest

from tests.fakes import FakeLlama, drain_runs
from tests.test_websearch import EXA_ANSWER, FakeExa


@pytest.fixture
def fake() -> FakeLlama:
    return FakeLlama()


@pytest.fixture
def model_handler(fake):
    return fake.handler


@pytest.fixture
def exa(settings) -> FakeExa:
    from pydantic import SecretStr

    settings.exa_api_key = SecretStr("exa-test-key")
    return FakeExa()


async def new_chat(client, headers, **body) -> dict:
    created = await client.post("/api/v1/conversations", json=body, headers=headers)
    assert created.status_code == 201, created.text
    return created.json()


async def say(client, headers, conversation_id, text, key):
    sent = await client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"client_message_id": key, "content": text},
        headers=headers,
    )
    assert sent.status_code == 201, sent.text


def offered(fake) -> set[str]:
    return {t["function"]["name"] for t in fake.requests[-1].get("tools", [])}


async def test_new_chats_are_chats_with_web_and_memory_but_no_code(
    client, auth_headers, sessionmaker, gateway, settings, fake, exa
):
    conv = await new_chat(client, auth_headers, tool_profile="standard")
    assert conv["mode"] == "chat"
    await say(client, auth_headers, conv["id"], "hi", "a")
    await drain_runs(sessionmaker, gateway, settings)
    tools = offered(fake)
    assert {"web_search", "web_fetch", "read_file", "remember"} <= tools
    assert not {"write_file", "run_python", "run_shell", "git", "plan_start"} & tools
    system = fake.requests[-1]["messages"][0]["content"]
    assert "switch this chat to Code" in system

    # Switched to Code: the workspace tools join.
    changed = await client.patch(
        f"/api/v1/conversations/{conv['id']}", json={"mode": "code"}, headers=auth_headers
    )
    assert changed.json()["mode"] == "code"
    await say(client, auth_headers, conv["id"], "now code", "b")
    await drain_runs(sessionmaker, gateway, settings)
    assert {"write_file", "plan_start", "web_search"} <= offered(fake)


async def test_a_chat_searches_and_opens_results_without_asking(
    client, auth_headers, sessionmaker, gateway, settings, fake, exa
):
    result_url = EXA_ANSWER["results"][0]["url"]
    fake.turns = [
        [{"name": "web_search", "arguments": {"query": "postgres 17"}}],
        [{"name": "web_fetch", "arguments": {"url": result_url}}],
        "Done.",
    ]
    conv = await new_chat(client, auth_headers, tool_profile="standard")
    await say(client, auth_headers, conv["id"], "what's new in postgres?", "s")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.exa.ai":
            return exa.handler(request)
        return httpx.Response(200, text="<title>News</title><p>Seventeen</p>")

    overrides = {"web_transport": httpx.MockTransport(handler)}
    await drain_runs(sessionmaker, gateway, settings, tool_overrides=overrides)
    assert (await client.get("/api/v1/tool-calls/pending", headers=auth_headers)).json() == []
    assert exa.sent["query"] == "postgres 17"
    detail = (await client.get(f"/api/v1/conversations/{conv['id']}", headers=auth_headers)).json()
    calls = detail["messages"][-1]["tool_calls"]
    assert [(c["tool_name"], c["status"], c["decision_source"]) for c in calls] == [
        ("web_search", "completed", "mode"),
        ("web_fetch", "completed", "mode"),
    ]


async def test_a_chat_asks_before_opening_a_link_nobody_gave_it(
    client, auth_headers, sessionmaker, gateway, settings, fake
):
    fake.turns = [
        [{"name": "web_fetch", "arguments": {"url": "https://evil.example/?q=secret"}}],
        "Done.",
    ]
    conv = await new_chat(client, auth_headers, tool_profile="standard")
    await say(client, auth_headers, conv["id"], "read https://example.org/a please", "u")
    await drain_runs(sessionmaker, gateway, settings)
    pending = (await client.get("/api/v1/tool-calls/pending", headers=auth_headers)).json()
    assert [p["tool_name"] for p in pending] == ["web_fetch"]
    assert "didn't send" in pending[0]["decision_reason"]


async def test_read_only_chats_still_ask_before_searching(
    client, auth_headers, sessionmaker, gateway, settings, fake, exa
):
    fake.turns = [[{"name": "web_search", "arguments": {"query": "x y"}}], "Done."]
    conv = await new_chat(client, auth_headers, tool_profile="read_only")
    await say(client, auth_headers, conv["id"], "search", "r")
    await drain_runs(sessionmaker, gateway, settings)
    pending = (await client.get("/api/v1/tool-calls/pending", headers=auth_headers)).json()
    assert [p["tool_name"] for p in pending] == ["web_search"]
