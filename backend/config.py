"""Central configuration.

Every tunable and secret comes from the environment (or a local .env file) —
nothing is hardcoded. Defaults are chosen for local development; docker-compose
overrides the service hosts.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# The one env file: the repo root's .env (also docker-compose's). It never
# holds DATABASE_URL or MIGRATION_DATABASE_URL: Compose and scripts/neon.py
# set those per process, so a local run or test can't reach Neon by accident.
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # --- LLM (all reasoning calls go through the gateway in llm.py) ---
    llm_provider: Literal["gemini", "anthropic"] = "gemini"
    gemini_api_key: str | None = None      # required when llm_provider=gemini
    anthropic_api_key: str | None = None   # required when llm_provider=anthropic
    # Empty -> the provider's default from PROVIDER_DEFAULT_MODELS below, so
    # switching LLM_PROVIDER alone is enough. Set either to pin a model.
    generation_model: str = ""   # answer generation
    grading_model: str = ""      # relevance grading + groundedness checks
    # Gemini thinking level for the two checker calls (a yes/no verdict needs
    # little reasoning). "minimal" is the lowest the Gemini 3 docs allow;
    # thinking can't be fully disabled. Empty = the model's default.
    # Generation stays at the model default. Ignored by the Anthropic provider.
    grading_thinking_level: Literal["", "minimal", "low", "medium", "high"] = "minimal"
    # Attempts per call on 429/overloaded errors (exponential backoff between).
    llm_max_attempts: int = 5
    # Seconds before a single Gemini request is abandoned and retried (counts
    # as one failed attempt). Free-tier requests occasionally hang for minutes.
    llm_request_timeout_s: float = 60.0
    # Seconds for a whole call, retries and their waits included, so one slow
    # or overloaded model can't hang a request (raises TimeoutError, which
    # /ask reports as "timeout"). Raise it for long batch jobs if needed.
    llm_call_timeout_s: float = 45.0

    # --- Embeddings (embeddings.py) ---
    # gemini (default): gemini-embedding-2 via the Gemini API key, or Vertex
    # AI with EMBEDDING_USE_VERTEXAI=true. local: sentence-transformers on the
    # CPU, no key or network (CI, offline dev).
    embedding_provider: Literal["local", "gemini"] = "gemini"
    # Empty -> the provider's default from EMBEDDING_DEFAULT_MODELS below.
    embedding_model: str = ""
    # Vector size: Gemini's output_dimensionality (128-3072; Google
    # recommends 768/1536/3072), or the local model's fixed size. 0 = the
    # default from EMBEDDING_DEFAULT_DIMENSIONS. The chunks table's vector
    # column is created with this size (migration 0002).
    embedding_dimensions: int = 0
    embedding_batch_size: int = 100   # texts per Gemini embedding request
    embedding_use_vertexai: bool = False
    google_cloud_project: str | None = None   # Vertex only
    google_cloud_location: str = "us-central1"

    # --- Postgres: chunk store (pgvector + full-text) and query log ---
    # Required: the chunks live here. The app connects as the finpilot_app
    # role, which row-level security applies to; the store refuses to start
    # on a superuser, BYPASSRLS or table-owner connection.
    database_url: str | None = None
    # The owner role, for the one-shot migrate step only (migrate.py): it
    # runs the migrations and sets finpilot_app's password from DATABASE_URL.
    # The backend refuses to start if this is set in its environment.
    migration_database_url: str | None = None

    # --- Public sources (bank/public.py) ---
    # EDGAR requires a User-Agent naming a contact: "FinPilot research project
    # <name> <email>". In .env only, never committed.
    sec_user_agent: str | None = None
    # Market data (bank/market.py): free keys, in .env only.
    alpha_vantage_api_key: str | None = Field(default=None, validation_alias=AliasChoices(
        "ALPHA_VANTAGE_API_KEY", "ALPHAVANTAGE_API_KEY"))
    fred_api_key: str | None = None

    # --- Langfuse (observability.py): masked LLM traces, in .env only ---
    # All three set: every /ask also goes to Langfuse, masked first. Unset:
    # nothing leaves the app. Postgres traces (tracing.py) are always kept.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_base_url: str | None = Field(default=None, validation_alias=AliasChoices(
        "LANGFUSE_BASE_URL", "LANGFUSE_HOST", "langfuse_base_url"))
    # Eval only: "full" (the default: code checks, then the model's validators),
    # "code" (the code checks only) or "off" (none), to measure what each adds.
    # Not in the API or the UI; an app always runs them in full. true/false
    # still mean full/off.
    eval_validation: Literal["full", "code", "off"] = "full"

    @field_validator("eval_validation", mode="before")
    @classmethod
    def _validation_mode(cls, value):
        mapping = {"true": "full", "1": "full", "false": "off", "0": "off"}
        if isinstance(value, bool):
            return "full" if value else "off"
        return mapping.get(str(value).strip().lower(), str(value).strip().lower())

    # Salt for the one-way hashes that stand in for user, org and customer ids
    # in Langfuse (the same user groups together, and can't be read back).
    # Unset: those ids are masked outright.
    observability_salt: str | None = None

    # --- Auth (auth.py) ---
    # Firebase project whose ID tokens are accepted. The service account key
    # (GOOGLE_APPLICATION_CREDENTIALS) is read by the Firebase SDK itself.
    firebase_project_id: str | None = None
    # Seconds of clock difference tolerated when checking a token's iat/exp.
    # Firebase stamps iat with Google's clock; a server whose clock lags by
    # even a second rejects a token used right after sign-in as "used too
    # early" (seen live: this machine ran ~1.5 s behind). Firebase allows 0-60.
    firebase_clock_skew_seconds: int = Field(default=5, ge=0, le=60)

    # --- "Try the demo" sign-in and usage caps (demo.py) ---
    # POST /demo/sign-in mints a Firebase custom token for one of the three
    # demo customers (never staff). On by default; DEMO_SIGNIN_ENABLED=false
    # turns it off (404). Rate limits are per instance, in memory.
    demo_signin_enabled: bool = True
    demo_signin_per_client: int = Field(default=5, ge=1)        # per client...
    demo_signin_window_s: int = Field(default=600, ge=1)        # ...in this many seconds
    demo_signin_per_instance_hour: int = Field(default=60, ge=1)
    # /ask requests per user per day (UTC), counted in `traces`. 0 = no cap.
    daily_question_limit: int = Field(default=30, ge=0)
    # Browser origins allowed to call the API directly (comma-separated). The
    # frontend calls it through its own nginx (same origin), so production
    # needs none; the defaults are the Vite and Compose dev servers.
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # --- Demo date ---
    # The synthetic data ends on 2026-06-30: "today", "this month" and as-of
    # dates mean this day, and /ask returns it so the UI can show it.
    demo_today: date = date(2026, 6, 30)

    # --- Retrieval ---
    top_k: int = 6            # chunks handed to the LLM after fusion
    rrf_candidates: int = 12  # candidates pulled from EACH retriever before fusion
    rrf_k: int = 60           # standard RRF damping constant
    # "dense": chunk vectors only. "hybrid": chunk vectors + full-text +
    # the hypothetical-question index, fused with RRF. Defaults: hybrid, no
    # rerank, decided in Phase 10 by the retrieval replay (run 1's queries
    # through each setup) on the eval set's 14 document questions: rerank
    # didn't raise recall@5 (0.929 either way) and lowered MRR (0.714 to
    # 0.651); eval/runs/20261125T223500Z-retrieval-replay.
    retrieval_mode: Literal["dense", "hybrid"] = "hybrid"
    # Rerank the fused candidates with a local cross-encoder (ONNX, no torch).
    rerank: bool = False
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = 20  # fused candidates the cross-encoder scores
    # Give the model each hit's parent section (title > heading), grown
    # around the hit up to this many tokens, instead of the chunk alone.
    parent_expansion: bool = False
    parent_max_tokens: int = 1500

    # --- Chunking (~600 tokens with 15% overlap) ---
    chunk_size_tokens: int = 600
    chunk_overlap_tokens: int = 90

    # --- Input limits (validated before any model spend) ---
    max_query_chars: int = 2000
    max_pages: int = 300

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _psycopg2_url(cls, url: str | None) -> str | None:
        return sqlalchemy_url(url)

    @model_validator(mode="after")
    def _fill_default_models(self) -> "Settings":
        generation, grading = PROVIDER_DEFAULT_MODELS[self.llm_provider]
        self.generation_model = self.generation_model or generation
        self.grading_model = self.grading_model or grading
        self.embedding_model = self.embedding_model or EMBEDDING_DEFAULT_MODELS[self.embedding_provider]
        if not self.embedding_dimensions:
            try:
                self.embedding_dimensions = EMBEDDING_DEFAULT_DIMENSIONS[self.embedding_model]
            except KeyError:
                raise ValueError(f"Set EMBEDDING_DIMENSIONS for embedding model "
                                 f"'{self.embedding_model}'") from None
        return self


# (generation, grading) per provider. Gemini defaults are free-tier models
# (Google AI Studio, no billing). Generation defaults to Flash-Lite, not
# Flash: gemini-3.6-flash allows only 20 requests/day on the free tier, too
# few for repeated baselines plus development traffic. Set
# GENERATION_MODEL=gemini-3.6-flash for demos.
PROVIDER_DEFAULT_MODELS = {
    "gemini": ("gemini-3.5-flash-lite", "gemini-3.5-flash-lite"),
    "anthropic": ("claude-opus-4-8", "claude-haiku-4-5"),
}


EMBEDDING_DEFAULT_MODELS = {
    "local": "all-MiniLM-L6-v2",
    "gemini": "gemini-embedding-2",
}
EMBEDDING_DEFAULT_DIMENSIONS = {
    "all-MiniLM-L6-v2": 384,      # fixed by the model
    "gemini-embedding-2": 1536,   # reduced from its native 3072
}


def sqlalchemy_url(url: str | None) -> str | None:
    """A Postgres URL for the driver the backend ships (psycopg2). Neon hands
    out postgresql:// or postgresql+psycopg:// (psycopg 3) URLs; other
    schemes (sqlite) pass through."""
    scheme, sep, rest = (url or "").partition("://")
    if sep and scheme in ("postgres", "postgresql", "postgresql+psycopg"):
        return f"postgresql+psycopg2://{rest}"
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
