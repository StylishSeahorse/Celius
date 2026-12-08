"""Application configuration, loaded from environment variables.

All values are placeholders until verified against the real deployment
(see docs/backlog.md, "Remaining assumptions"). Nothing here is sent to clients.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: `MODEL_MAX_OUTPUT_TOKENS=` in .env means "unset", not an empty string.
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", protected_namespaces=(), env_ignore_empty=True
    )

    # Application
    app_env: Literal["development", "test", "production"] = "development"
    app_public_url: str = "http://localhost:8000"
    app_secret_key: SecretStr = SecretStr("dev-insecure-secret-change-me")
    app_single_user_mode: bool = True
    app_session_ttl_hours: int = 24 * 14
    app_cookie_secure: bool | None = None  # defaults to True in production
    # Login throttling: failures allowed per window, per username and per address.
    login_window_minutes: int = Field(default=15, ge=1)
    login_max_failures_per_user: int = Field(default=10, ge=1)
    login_max_failures_per_ip: int = Field(default=30, ge=1)

    # Bootstrap account (single-user mode). Only used to seed the first user.
    bootstrap_username: str | None = None
    bootstrap_password: SecretStr | None = None

    # Persistence
    database_url: str = "postgresql+asyncpg://celius:celius@localhost:5432/celius"
    redis_url: str = "redis://localhost:6379/0"
    storage_root: str = "/data/app"
    workspace_root: str = "/data/workspaces"

    # Model gateway
    model_provider: Literal["llama_cpp", "openai_compatible"] = "llama_cpp"
    model_base_url: str = "http://localhost:8080/v1"
    model_api_key: SecretStr | None = None
    model_default_id: str = "local-model"
    model_connect_timeout_seconds: float = 10
    model_read_timeout_seconds: float = 300
    # Stop a reply that is repeating itself and recover (ADR C-15): retry the turn once
    # without thinking, then end with a note. Thinking longer than this many characters
    # (about 4 per token) is treated the same way; 0 for no cap.
    model_loop_guard: bool = True
    model_max_reasoning_chars: int = Field(default=48_000, ge=0)
    # Send each tool step's thinking back with that step for the rest of the same reply,
    # as interleaved-thinking templates (Qwen3.x) expect. Earlier turns never include it.
    model_keep_tool_reasoning: bool = True
    # Thinking budget (llama.cpp): after this many thinking tokens the server ends the
    # thinking with MODEL_REASONING_BUDGET_MESSAGE and the model answers from what it has.
    # A deployment default; a model's own limit (model registry) takes precedence. None: off.
    model_reasoning_budget_tokens: int | None = Field(default=None, ge=256)
    model_reasoning_budget_message: str = (
        "\n\nOkay, I have thought about this long enough. I will go with the best-supported "
        "answer from my work above, note any remaining uncertainty, and write the final "
        "response now.\n"
    )
    # Optional anti-repetition sampling, sent with every chat request when set. Presence
    # penalty 0-1.5 is Qwen's range for thinking models. Avoid DRY (llama.cpp's "don't
    # repeat yourself") for reasoning models: it stops an answer restating the numbers
    # its thinking derived, which can itself cause a loop (see .env.example).
    model_presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    model_repeat_penalty: float | None = Field(default=None, ge=0, le=2)
    model_dry_multiplier: float | None = Field(default=None, ge=0, le=5)
    model_max_retries: int = Field(default=1, ge=0, le=5)
    model_default_context_tokens: int | None = None
    model_max_output_tokens: int | None = None
    model_parallel_requests: int = Field(default=1, ge=1)
    model_enable_tool_calling: bool = True
    model_enable_vision: bool = False
    model_enable_embeddings: bool = False

    # Chat and runs
    default_system_prompt: str = "You are a helpful assistant."
    context_safety_margin_tokens: int = Field(default=256, ge=0)
    run_lease_seconds: int = Field(default=30, ge=5)
    run_max_attempts: int = Field(default=2, ge=1)
    run_delta_flush_ms: int = Field(default=100, ge=10)
    # Streamed-token events of finished runs are deleted after this long (the reply itself
    # is kept on its message).
    run_delta_retention_minutes: float = Field(default=10, ge=0)
    worker_poll_interval_seconds: float = Field(default=0.5, gt=0)
    sse_poll_interval_seconds: float = Field(default=0.25, gt=0)
    sse_keepalive_seconds: float = Field(default=15, gt=0)

    # Built web UI (apps/web/dist); served by the API when the directory exists.
    static_root: str | None = None

    # Limits
    max_upload_bytes: int = 50 * 1024 * 1024
    # Audio and video files are larger; they have their own limit (storage quotas still apply).
    max_media_upload_bytes: int = Field(default=2 * 1024 * 1024 * 1024, ge=1)
    max_user_storage_bytes: int = 10 * 1024 * 1024 * 1024

    # Files
    upload_session_ttl_minutes: int = Field(default=60, ge=1)
    # Preview images for PDFs (first page) and Office files (their embedded preview).
    file_previews: bool = True
    # Audio and video: duration and codecs read with ffprobe, a still frame of a video with
    # ffmpeg (both in a limited subprocess). Without them the files still upload and play.
    media_probe: bool = True
    max_extracted_text_chars: int = Field(default=500_000, ge=1000)
    # Most of one attachment's text that goes into a prompt. Longer documents are sent as
    # their beginning plus the passages most relevant to the question; tools can read the
    # rest from the workspace.
    max_attachment_prompt_chars: int = Field(default=60_000, ge=1000)
    # Share of the context window the newest message's attachments may use together.
    attachment_context_share: float = Field(default=0.4, ge=0.05, le=0.8)
    # Excerpt kept from files attached to earlier messages (already answered).
    attachment_history_chars: int = Field(default=3000, ge=0)
    # Earlier replies are replayed with a summary of the tools they used: this much of each
    # tool's result (0 = don't summarise tool use).
    tool_history_result_chars: int = Field(default=400, ge=0)
    # Share of the context budget that project knowledge files may use.
    project_files_context_share: float = Field(default=0.3, ge=0, le=0.9)
    archive_max_entries: int = Field(default=10_000, ge=1)
    archive_max_total_bytes: int = Field(default=1024 * 1024 * 1024, ge=1)
    archive_max_ratio: int = Field(default=100, ge=1)
    image_max_pixels: int = Field(default=50_000_000, ge=1)
    vision_max_side: int = Field(default=1024, ge=64)
    # Optional malware scanning with clamd (ClamAV). Unset = no scanning.
    clamav_host: str | None = None
    clamav_port: int = 3310
    job_parallel: int = Field(default=2, ge=1)
    job_lease_seconds: int = Field(default=600, ge=30)
    job_max_attempts: int = Field(default=2, ge=1)

    # Memory and recall (ADR 0009). These are defaults; each user can change their own.
    memory_enabled: bool = True
    # After each reply, ask the model what is worth remembering (uses inference time).
    memory_auto_extraction: bool = True
    # Proposed memories wait in a review queue until approved.
    memory_require_review: bool = True
    # Embeddings (optional; keyword search is used without them). An OpenAI-compatible
    # /v1/embeddings endpoint, e.g. a second llama-server started with --embeddings.
    embedding_base_url: str | None = None  # defaults to MODEL_BASE_URL
    embedding_model: str | None = None
    embedding_api_key: SecretStr | None = None
    # How much memory goes into a prompt.
    # At most this many memories relevant to the message (plus up to 10 "always use" ones).
    memory_prompt_max_items: int = Field(default=8, ge=0, le=200)
    # How close in meaning a memory must be to the message to be given (with embeddings).
    memory_min_similarity: float = Field(default=0.55, ge=0, le=1)
    # ...or share enough of its words (keyword score, 0..1). Measure with
    # devtools/memory_eval.py before changing either.
    memory_min_keyword_score: float = Field(default=0.2, ge=0, le=1)
    # Excerpts of other chats given to a chat: at most this many, and only those close in
    # meaning (embeddings: at least MEMORY_RECALL_MIN_SIMILARITY; this is stricter than for
    # memories, since an excerpt is long and costs more of the prompt when it's off-topic).
    memory_recall_chats: bool = True
    memory_recall_chunks: int = Field(default=2, ge=0, le=20)
    memory_recall_min_similarity: float = Field(default=0.55, ge=0, le=1)
    memory_context_share: float = Field(default=0.15, ge=0, le=0.5)
    memory_extraction_max_per_turn: int = Field(default=2, ge=0, le=10)
    # Hybrid ranking (ADR-C03): weights of the four signals. They needn't sum to 1; the
    # score is divided by the weights of the signals that exist for a memory (no embedding
    # means no semantic signal). Confidence scales the result (an inference ranks lower).
    memory_weight_semantic: float = Field(default=0.50, ge=0, le=1)
    memory_weight_keyword: float = Field(default=0.25, ge=0, le=1)
    memory_weight_recency: float = Field(default=0.15, ge=0, le=1)
    memory_weight_importance: float = Field(default=0.10, ge=0, le=1)
    # Recency halves every this many days (last used, else last updated).
    memory_recency_half_life_days: float = Field(default=30, gt=0)
    # Memories below this confidence are never given to a chat.
    memory_min_confidence: float = Field(default=0.3, ge=0, le=1)
    # Upkeep (ADR C-12): look for likely duplicates and stale inferences this often (days;
    # 0 turns it off); an inference never confirmed nor used for this long goes back to
    # review.
    memory_consolidation_days: int = Field(default=7, ge=0, le=365)
    memory_stale_days: int = Field(default=90, ge=0, le=3650)

    # Skills (ADR C-06). Defaults; each user can change trust and auto-generation.
    skill_trust_default: Literal["conservative", "balanced", "autonomous"] = "balanced"
    # Propose a skill after a run that completed a multi-step task with tools.
    skill_autogen_enabled: bool = True
    skill_autogen_min_tool_calls: int = Field(default=4, ge=1, le=100)
    # At most this many relevant skills are listed in the system prompt (names and
    # descriptions only; the model loads one with skill_read). 0 turns the index off.
    skill_index_max_items: int = Field(default=6, ge=0, le=50)
    skill_test_timeout_seconds: int = Field(default=120, ge=5, le=3600)

    # Tools (ADR 0008)
    # Profile for conversations that don't pick one (users can change their own default).
    tool_default_profile: Literal["read_only", "standard", "developer", "administrator"] = (
        "standard"
    )
    # The sandbox service (services/sandbox). Unset: Python, shell, Git and the document
    # and image tools are not offered at all.
    sandbox_url: str | None = None
    sandbox_token: SecretStr | None = None
    # Code in the sandbox may use the internet through the egress proxy (public addresses
    # only; never the LAN). Off: the sandbox has no network at all.
    tool_sandbox_network: bool = True
    # Web access (web_fetch, git_clone) from the worker, through the SSRF guard.
    tool_network_enabled: bool = True
    # Comma-separated host suffixes (e.g. "github.com,python.org"). Empty: any public host.
    tool_web_allowlist: str = ""
    tool_web_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    # Web search (the web_search tool) through Exa. Without a key the tool isn't offered.
    exa_api_key: SecretStr | None = None
    exa_base_url: str = "https://api.exa.ai"
    web_search_max_results: int = Field(default=8, ge=1, le=25)
    # Excerpts per result most relevant to the query (Exa "highlights"), in characters.
    web_search_excerpt_chars: int = Field(default=1200, ge=200, le=10000)
    # Tool steps, and total tool time, per reply: 0 (the default) is no limit. A stuck
    # model is still caught by loop detection and by refusing a failed call made again
    # unchanged; a single call still stops after TOOL_CALL_TIMEOUT_SECONDS.
    tool_max_iterations: int = Field(default=0, ge=0, le=1000)
    tool_max_run_seconds: int = Field(default=0, ge=0)
    tool_call_timeout_seconds: int = Field(default=120, ge=1, le=3600)
    tool_memory_mb: int = Field(default=1024, ge=64)
    tool_max_result_chars: int = Field(default=20_000, ge=500)
    # Auto-review (ADR C-13): a reviewer model decides calls that would ask the user.
    # Off unless a user turns it on (or this default changes). Empty model: the chat's.
    tool_auto_review_default: bool = False
    tool_auto_review_model: str | None = None
    tool_auto_review_max_per_run: int = Field(default=20, ge=1, le=200)

    # Personal assistant (ADR C-10). Each user can set their own time zone.
    default_timezone: str = "UTC"
    # Notice deadlines and to-dos mentioned in chats and suggest them as tasks (they wait
    # for the user to accept them). Part of the memory extraction call: no extra model use.
    assistant_suggest_tasks: bool = True

    # Prompt profiles (ADR C-09): how much the prompt asks of the model and gives it.
    # "auto" picks one from the model's measured context window (never from its name);
    # an administrator can set one per model.
    model_default_profile: Literal["auto", "lite", "standard", "advanced"] = "auto"
    profile_lite_below_context_tokens: int = Field(default=16_384, ge=0)
    profile_advanced_from_context_tokens: int = Field(default=65_536, ge=0)
    # Whether the server can constrain output to JSON (llama.cpp: response_format /
    # grammars). Off until configured or set per model: it is not detected.
    model_enable_structured_output: bool = False
    # Tool definitions are sent with every request. With a known context window they may
    # use at most this share of it; beyond that, non-core tools are left out (cheapest
    # kept first). Large models never reach it.
    tool_context_share: float = Field(default=0.35, ge=0.05, le=0.9)
    tool_approval_ttl_minutes: int = Field(default=60, ge=1)
    mcp_timeout_seconds: float = Field(default=30, gt=0)
    schedule_min_interval_minutes: int = Field(default=15, ge=1)
    schedule_max_per_user: int = Field(default=20, ge=0)

    # Backups (infra/scripts/backup.sh writes them; the app only reads their status)
    backup_root: str = "/data/backups"
    backup_retention_days: int = 30

    # Monitoring and alerts (docs/operations/monitoring.md)
    # POSTed when a check becomes a warning or critical, or recovers. Formats: json
    # (Home Assistant webhooks, n8n…), ntfy (ntfy.sh topics), text.
    alert_webhook_url: str | None = None
    alert_webhook_format: Literal["json", "ntfy", "text"] = "json"
    alert_repeat_hours: float = Field(default=6, gt=0)
    alert_disk_warning_percent: float = 15
    alert_disk_critical_percent: float = 5
    alert_queue_warning_minutes: float = 10
    alert_queue_critical_minutes: float = 60
    alert_failed_jobs_per_day: int = 5
    alert_backup_warning_hours: float = 26
    alert_backup_critical_hours: float = 72
    # "Sign in with Google" for Gmail (ADR C-14): an OAuth client of type "Web application"
    # from Google Cloud Console. The redirect URI to register is
    # APP_PUBLIC_URL + /api/v1/integrations/google/callback (or set it here).
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: SecretStr | None = None
    google_oauth_redirect_url: str | None = None
    # Web Push notifications (replies ready, approvals). Keys are derived from APP_SECRET_KEY.
    push_enabled: bool = True
    # VAPID contact, e.g. mailto:you@example.com (defaults to APP_PUBLIC_URL).
    push_contact: str | None = None
    # Push services subscriptions may point at (comma-separated host suffixes; empty = the
    # browser vendors' services).
    push_allowed_hosts: str = ""
    push_ttl_seconds: int = Field(default=86400, ge=0)

    # Bearer token for GET /api/v1/metrics (Prometheus). Unset: the endpoint is off.
    metrics_token: SecretStr | None = None

    # Celius Remote (ADR C-16, docs/remote/). Machines connect out to this server over a
    # WebSocket; nothing is reachable on them. Off: the remote endpoints answer 404.
    remote_agents_enabled: bool = True
    # How long a `celius login` waits for someone to accept the device in Celius.
    remote_device_login_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    # Short-lived access tokens agents exchange their credential for.
    remote_token_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    # After a credential rotation, the old credential works this long (or until the new
    # one is first used).
    remote_credential_grace_minutes: int = Field(default=60, ge=0)
    remote_heartbeat_seconds: int = Field(default=15, ge=2, le=300)
    remote_poll_interval_seconds: float = Field(default=0.25, gt=0)
    # A tool call waits this long for an offline machine to come back before failing.
    remote_offline_wait_seconds: int = Field(default=60, ge=0)
    remote_max_events_per_batch: int = Field(default=500, ge=1, le=5000)
    # Uvicorn's own WebSocket message limit is 16 MB; agents keep frames well below it.
    remote_max_frame_bytes: int = Field(default=16 * 1024 * 1024, ge=64 * 1024)
    # Terminal output kept for finished sessions; other session events stay with the chat.
    remote_output_retention_days: int = Field(default=30, ge=1)
    # Downloads travel base64-encoded in one frame: 8 MB of file is about 11 MB.
    remote_file_fetch_max_bytes: int = Field(default=8 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    # The device installers and the celius package served at /install.sh, /install.ps1 and
    # /install/<wheel> (the image puts them here). Unset: the repository's
    # services/remote-agent/install and services/remote-agent/dist (after `make agent-wheel`).
    remote_agent_dist_dir: str | None = None

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        if self.app_env == "production":
            secret = self.app_secret_key.get_secret_value()
            if secret.startswith("dev-insecure") or len(secret) < 32:
                raise ValueError("APP_SECRET_KEY must be a random value of at least 32 characters")
        return self

    def tool_budget_used(self, iterations: int, tool_ms: int) -> bool:
        """Whether a reply has used all of its tool steps or tool time (0: no limit)."""
        return bool(
            (self.tool_max_iterations and iterations >= self.tool_max_iterations)
            or (self.tool_max_run_seconds and tool_ms >= self.tool_max_run_seconds * 1000)
        )

    @property
    def web_allowlist(self) -> list[str]:
        hosts = (h.strip().lower().lstrip(".") for h in self.tool_web_allowlist.split(","))
        return [h for h in hosts if h]

    @property
    def cookie_secure(self) -> bool:
        if self.app_cookie_secure is not None:
            return self.app_cookie_secure
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
