"""
Centralized application configuration.

All values are sourced from environment variables (or a local .env file for
development). Nothing here is hardcoded — see `.env.example` for the full
list of variables an operator needs to provide.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- General ---
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    PROJECT_NAME: str = "Meeting Intelligence Platform"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # --- Security / Auth ---
    JWT_SECRET_KEY: str = Field(..., description="Secret used to sign JWTs. Must be set in env.")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    # --- Database ---
    DATABASE_URL: PostgresDsn | str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/meetings",
    )

    # --- Redis / Celery ---
    REDIS_URL: RedisDsn | str = Field(default="redis://localhost:6379/0")
    CELERY_BROKER_URL: str = Field(default="redis://localhost:6379/1")
    CELERY_RESULT_BACKEND: str = Field(default="redis://localhost:6379/2")
    # On Render's free tier there is no Redis service and no separate
    # worker process. Setting this true makes Celery execute tasks
    # synchronously, in-process, instead of publishing to a broker --
    # see app/workers/celery_app.py.
    CELERY_TASK_ALWAYS_EAGER: bool = Field(default=False)

    # --- Object storage (S3-compatible; MinIO locally) ---
    S3_ENDPOINT_URL: str | None = Field(default="http://localhost:9000")
    S3_ACCESS_KEY: str | None = Field(default=None)
    S3_SECRET_KEY: str | None = Field(default=None)
    S3_BUCKET_NAME: str = Field(default="AI-MEETING-AGENT")
    S3_REGION: str = Field(default="us-east-005")

    # --- Transcription provider ---
    TRANSCRIPTION_PROVIDER: Literal["deepgram", "groq", "whisper", "assemblyai"] = "deepgram"
    DEEPGRAM_API_KEY: str | None = Field(default=None)
    ASSEMBLYAI_API_KEY: str | None = Field(default=None)
    # Groq's free tier hosts Whisper transcription with no credit card
    # required, unlike Deepgram -- see app/services/transcription.py
    # (GroqProvider) for the trade-off (no speaker diarization).
    GROQ_WHISPER_MODEL: str = Field(default="whisper-large-v3")

    # --- LLM provider (summaries / action items) ---
    # "groq" points the same AsyncOpenAI client every agent already uses at
    # Groq's OpenAI-compatible endpoint instead of OpenAI's own API. Groq's
    # free tier requires no credit card (OpenAI does, even for light
    # usage), so this is the $0 path -- see app/agents/graph.py
    # (_build_llm_client) and app/agents/base.py for where this is read.
    LLM_PROVIDER: Literal["openai", "groq"] = "openai"
    OPENAI_API_KEY: str | None = Field(default=None)
    OPENAI_MODEL: str = Field(default="gpt-4.1")
    GROQ_API_KEY: str | None = Field(default=None)
    GROQ_LLM_MODEL: str = Field(default="llama-3.3-70b-versatile")
    GROQ_BASE_URL: str = Field(default="https://api.groq.com/openai/v1")

    @property
    def LLM_MODEL(self) -> str:
        """Single source of truth for 'which model name to send in the
        chat-completions request' -- read by every agent (base.py) and by
        the provenance manifest (graph.py)."""
        return self.GROQ_LLM_MODEL if self.LLM_PROVIDER == "groq" else self.OPENAI_MODEL

    # --- Vector store (RAG / cross-meeting search) ---
    QDRANT_URL: str = Field(default="http://localhost:6333")
    # Required for Qdrant Cloud (the free-tier, no-credit-card hosted
    # option -- see app/rag/indexing.py's get_qdrant_client()); left None
    # for a local/self-hosted Qdrant with no auth, which doesn't need one.
    QDRANT_API_KEY: str | None = Field(default=None)

    @field_validator(
        "QDRANT_URL",
        "QDRANT_API_KEY",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "DEEPGRAM_API_KEY",
        "S3_ENDPOINT_URL",
        "S3_ACCESS_KEY",
        "S3_SECRET_KEY",
        mode="before",
    )
    @classmethod
    def strip_whitespace_from_pasted_settings(cls, v: str | None) -> str | None:
        """Render's env-var editor (and copy/paste in general) can leave a
        trailing newline or stray space on a pasted value -- e.g. the key
        ends up as "eyJhbGci...Jw_ouM\\n". HTTP headers can't contain
        newlines, so the qdrant-client call fails with
        `Illegal header value b'...\\n'` before it ever reaches Qdrant.
        Stripping here means a sloppy paste in the dashboard can never
        break this again."""
        if v is None:
            return v
        return v.strip()

    # --- Automation / notifications ---
    SLACK_WEBHOOK_URL: str | None = Field(default=None)
    APP_BASE_URL: str = Field(default="http://localhost:3000")

    # --- GitHub integration ---
    GITHUB_TOKEN: str | None = Field(default=None)
    GITHUB_DEFAULT_REPO: str | None = Field(
        default=None, description="owner/name, e.g. 'acme/backend'"
    )

    # --- Jira integration ---
    JIRA_BASE_URL: str | None = Field(default=None, description="e.g. 'https://acme.atlassian.net'")
    JIRA_EMAIL: str | None = Field(default=None)
    JIRA_API_TOKEN: str | None = Field(default=None)
    JIRA_DEFAULT_PROJECT_KEY: str | None = Field(default=None)

    # --- OAuth2 (Google / Microsoft) ---
    GOOGLE_CLIENT_ID: str | None = Field(default=None)
    GOOGLE_CLIENT_SECRET: str | None = Field(default=None)
    GOOGLE_REDIRECT_URI: str = Field(
        default="http://localhost:8000/api/v1/auth/oauth/google/callback"
    )

    MICROSOFT_CLIENT_ID: str | None = Field(default=None)
    MICROSOFT_CLIENT_SECRET: str | None = Field(default=None)
    MICROSOFT_TENANT_ID: str = Field(default="common")
    MICROSOFT_REDIRECT_URI: str = Field(
        default="http://localhost:8000/api/v1/auth/oauth/microsoft/callback"
    )

    # --- CORS ---
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def secret_must_not_be_placeholder(cls, v: str) -> str:
        if v.strip().lower() in {"changeme", "secret", ""}:
            raise ValueError(
                "JWT_SECRET_KEY must be set to a real secret via environment variable "
                "(e.g. `openssl rand -hex 32`), not left as a placeholder."
            )
        return v


@lru_cache
def get_settings() -> Settings:
    """Settings are cached so env parsing happens once per process."""
    return Settings()  # type: ignore[call-arg]