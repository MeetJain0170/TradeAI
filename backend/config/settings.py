"""Application configuration via Pydantic Settings.

All environment variables are declared here as typed fields.
No other module may call ``os.getenv`` directly; they must read
from the ``Settings`` instance returned by ``get_settings()``.

``pydantic-settings`` handles ``.env`` file loading natively - no
``python-dotenv`` import is required or used.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnvironment(StrEnum):
    """Valid deployment environments."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Centralised, validated application configuration.

    All values are read from environment variables (or the backend-local
    ``.env`` file).  Required fields raise a ``ValidationError``
    at import time if they are absent or invalid, causing a fast-fail
    before the server binds any port.
    """

    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(__file__), "..", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Application                                                          #
    # ------------------------------------------------------------------ #

    APP_ENV: AppEnvironment = Field(
        default=AppEnvironment.DEVELOPMENT,
        description="Deployment environment: development | staging | production.",
    )
    APP_DEBUG: bool = Field(
        default=False,
        description="Enable debug mode.  Must be False in production.",
    )
    DEVELOPER_MODE_USERNAME: str = Field(
        default="",
        description="Admin username required to unlock Developer Mode in Settings.",
    )
    DEVELOPER_MODE_PASSWORD: SecretStr = Field(
        default=SecretStr(""),
        description="Admin password required to unlock Developer Mode in Settings.",
    )

    # ------------------------------------------------------------------ #
    # Server                                                               #
    # ------------------------------------------------------------------ #

    HOST: str = Field(
        default="0.0.0.0",  # noqa: S104 - intentional for container binding
        description="Host address the Uvicorn server binds to.",
    )
    PORT: int = Field(
        default=8000,
        description="Port the Uvicorn server listens on.",
        gt=0,
        le=65535,
    )

    # ------------------------------------------------------------------ #
    # Logging                                                              #
    # ------------------------------------------------------------------ #

    LOG_LEVEL: str = Field(
        default="INFO",
        description="Root log level: DEBUG | INFO | WARNING | ERROR | CRITICAL.",
        pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$",
    )

    # ------------------------------------------------------------------ #
    # Database                                                             #
    # ------------------------------------------------------------------ #

    DATABASE_URL: str = Field(
        description=(
            "SQLAlchemy async database URL, e.g. "
            "postgresql+asyncpg://user:pass@host:5432/db"
        ),
    )

    # ------------------------------------------------------------------ #
    # Redis                                                                #
    # ------------------------------------------------------------------ #

    REDIS_URL: str = Field(
        description="Redis connection URL, e.g. redis://redis:6379/0",
    )

    # ------------------------------------------------------------------ #
    # Vector Database                                                      #
    # ------------------------------------------------------------------ #

    VECTOR_DB_URL: str = Field(
        description="Qdrant (or compatible) vector database URL.",
    )

    # ------------------------------------------------------------------ #
    # Authentication / JWT                                                 #
    # ------------------------------------------------------------------ #

    JWT_SECRET_KEY: SecretStr = Field(
        description=(
            "Secret used to sign JWT tokens.  Must be at least 32 characters "
            "and should be a cryptographically random string in staging/production."
        ),
    )
    JWT_ALGORITHM: str = Field(
        default="HS256",
        description="JWT signing algorithm.",
    )
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: Annotated[int, Field(gt=0)] = Field(
        default=30,
        description="Access token lifetime in minutes.",
    )
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: Annotated[int, Field(gt=0)] = Field(
        default=60,
        description="Sliding refresh token lifetime in days (prevents idle logouts).",
    )

    # ------------------------------------------------------------------ #
    # Cloud LLM Failover Router (Groq -> OpenRouter -> Gemini -> Ollama)  #
    # ------------------------------------------------------------------ #

    LLM_PROVIDER: str = Field(
        default="auto",
        description="LLM routing mode: auto (cloud if keys set, else ollama) | cloud | ollama.",
        pattern=r"^(auto|cloud|ollama)$",
    )
    GROQ_API_KEY: SecretStr | None = Field(
        default=None,
        description="Primary Groq LPU API key (~0.3s TTFT for Qwen3-32B / Llama-3.3-70B).",
    )
    GROQ_MODEL: str = Field(
        default="qwen/qwen3-32b",
        description="Groq model identifier for fast JSON synthesis.",
    )
    OPENROUTER_API_KEY: SecretStr | None = Field(
        default=None,
        description="Failover OpenRouter API key for multi-model resiliency.",
    )
    OPENROUTER_MODEL: str = Field(
        default="qwen/qwen3-32b:free",
        description="OpenRouter fallback model identifier.",
    )
    GEMINI_API_KEY: SecretStr | None = Field(
        default=None,
        description="Secondary Google Gemini API key (OpenAI-compatible endpoint).",
    )
    GEMINI_MODEL: str = Field(
        default="gemini-2.5-flash",
        description="Google Gemini fallback model identifier.",
    )

    # ------------------------------------------------------------------ #
    # Production Observability, 24/7 Algo Worker & Alerts                 #
    # ------------------------------------------------------------------ #

    SENTRY_DSN: str | None = Field(
        default=None,
        description="Optional Sentry DSN for FastAPI exception & performance tracking.",
    )
    ALGO_WORKER_ENABLED: bool = Field(
        default=False,
        description="Run in-process Algo Bot scheduler inside API lifespan (false when using dedicated algo-worker container).",
    )
    ALGO_TICK_INTERVAL_SECONDS: int = Field(
        default=60,
        ge=15,
        le=3600,
        description="Polling interval in seconds for the 24/7 Algo Bot scheduler.",
    )
    ALGO_FORCE_24_7: bool = Field(
        default=False,
        description="When true, tick paper bots even outside NSE/US exchange hours (for testing).",
    )
    TELEGRAM_BOT_TOKEN: SecretStr | None = Field(
        default=None,
        description="Optional Telegram bot token for HITL approval & drift alerts.",
    )
    TELEGRAM_CHAT_ID: str | None = Field(
        default=None,
        description="Optional Telegram chat ID for alerts.",
    )

    # ------------------------------------------------------------------ #
    # LLM (local Phase 6 synthesis)                 #
    # ------------------------------------------------------------------ #

    OPENAI_API_KEY: SecretStr | None = Field(
        default=None,
        description=(
            "OpenAI-compatible API key. Optional; local Phase 6 inference "
            "does not require it."
        ),
    )
    FINNHUB_API_KEY: SecretStr | None = Field(
        default=None,
        description="Optional Finnhub API key for structured US company news.",
    )
    TAVILY_API_KEY: SecretStr | None = Field(
        default=None,
        description="Optional Tavily API key for full-text financial news search (US & India).",
    )
    FMP_API_KEY: SecretStr | None = Field(
        default=None,
        description="Optional Financial Modeling Prep API key for secondary global fundamentals & company profiles.",
    )

    # ------------------------------------------------------------------ #
    # Local RAG / AI (Phase 6)                                           #
    # ------------------------------------------------------------------ #

    RAG_EMBEDDING_MODEL: str = Field(
        default="BAAI/bge-m3",
        description="Local embedding model used for knowledge vectors.",
    )
    RAG_RERANKER_MODEL: str = Field(
        default="BAAI/bge-reranker-v2-m3",
        description="Local cross-encoder used to rerank retrieved evidence.",
    )
    RAG_EMBEDDING_DEVICE: str = Field(
        default="cpu",
        description=(
            "Embedding device: auto | cpu | cuda. CPU is the default to "
            "reserve limited VRAM for Qwen3-8B."
        ),
        pattern=r"^(auto|cpu|cuda)$",
    )
    RAG_RERANKER_DEVICE: str = Field(
        default="cpu",
        description=(
            "Reranker device: auto | cpu | cuda. CPU is the default to "
            "reserve limited VRAM for Qwen3-8B."
        ),
        pattern=r"^(auto|cpu|cuda)$",
    )
    RAG_EMBEDDING_BATCH_SIZE: int = Field(default=16, gt=0, le=256)
    RAG_RERANKER_BATCH_SIZE: int = Field(default=8, gt=0, le=128)
    RAG_RERANKER_MAX_LENGTH: int = Field(
        default=512,
        gt=0,
        le=8_192,
        description=(
            "Maximum CrossEncoder sequence length per (query, document) pair. "
            "Reranking quality saturates well below the model's 8k ceiling; "
            "unbounded pairs make CPU reranking pathologically slow."
        ),
    )
    RAG_RERANK_DOCUMENT_CHARS: int = Field(
        default=1_200,
        gt=0,
        le=20_000,
        description=(
            "Characters of each candidate kept for reranking. The lede carries "
            "the relevance signal; full article bodies only add cost."
        ),
    )
    RAG_EMBEDDING_CACHE_SIZE: int = Field(
        default=4_096,
        ge=0,
        le=1_000_000,
        description="Bounded in-process cache of text -> embedding vector.",
    )
    RAG_COLLECTION: str = Field(
        default="tradeai_knowledge",
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    RAG_CHUNK_SIZE: int = Field(default=350, gt=16, le=4_096)
    RAG_CHUNK_OVERLAP: int = Field(default=50, ge=0, le=2_048)
    RAG_TOP_K: int = Field(default=20, gt=0, le=100)
    RAG_TOP_N: int = Field(default=5, gt=0, le=50)
    RAG_FINAL_K: int = Field(
        default=10,
        gt=0,
        le=50,
        description="Maximum fused evidence items handed to the evidence gate.",
    )
    RAG_RETRIEVAL_CANDIDATE_LIMIT: int = Field(default=60, gt=0, le=400)
    RAG_RERANK_CANDIDATES: int = Field(default=40, gt=0, le=200)
    RAG_QDRANT_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0, le=120)

    # Evidence-gate policy. Thresholds are intentionally explicit so operators
    # can tune sufficiency without editing code.
    RAG_MIN_ENTITY_RELEVANCE: float = Field(default=0.75, ge=0, le=1)
    RAG_MIN_COMPANY_EVIDENCE: int = Field(default=3, ge=1, le=50)
    RAG_MIN_SOURCE_DIVERSITY: int = Field(default=2, ge=1, le=50)
    RAG_MIN_PRIMARY_SOURCES: int = Field(default=1, ge=0, le=50)
    RAG_MIN_DECISION_RELEVANCE: float = Field(default=0.30, ge=0, le=1)
    RAG_MIN_CONTENT_QUALITY: float = Field(default=0.35, ge=0, le=1)
    RAG_MAX_DOCUMENT_AGE_DAYS: int = Field(default=1_095, ge=1, le=10_950)

    # Fresh discovery data never silently becomes long-lived knowledge unless an
    # operator opts in explicitly.
    RAG_PERSIST_FRESH_NEWS: bool = Field(
        default=False,
        description="Persist in-request fresh news under the fresh_news origin.",
    )
    RAG_URL_RESOLUTION_ENABLED: bool = Field(default=True)
    RAG_URL_RESOLUTION_LIMIT: int = Field(default=12, ge=0, le=100)
    RAG_URL_RESOLUTION_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0, le=30)
    RAG_URL_RESOLUTION_CACHE_TTL_SECONDS: int = Field(default=3_600, ge=0, le=86_400)
    RAG_URL_RESOLUTION_CONCURRENCY: int = Field(default=4, ge=1, le=16)

    # Article-body acquisition. Discovery feeds (Google News RSS, GDELT) only
    # expose headlines and short snippets. Without fetching the publisher page
    # every fresh document is title-only, which starves the evidence gate of
    # substantive text. Fetching is bounded, cached and never fatal.
    RAG_ARTICLE_FETCH_ENABLED: bool = Field(
        default=True,
        description="Fetch and extract publisher article bodies for fresh news.",
    )
    RAG_ARTICLE_FETCH_LIMIT: int = Field(default=20, ge=0, le=100)
    RAG_ARTICLE_FETCH_CONCURRENCY: int = Field(default=6, ge=1, le=24)
    RAG_ARTICLE_FETCH_TIMEOUT_SECONDS: float = Field(default=8.0, gt=0, le=60)
    RAG_ARTICLE_FETCH_TOTAL_BUDGET_SECONDS: float = Field(
        default=20.0, gt=0, le=120
    )
    RAG_ARTICLE_FETCH_MIN_CHARS: int = Field(
        default=320,
        ge=80,
        le=4_000,
        description="Minimum extracted characters for a body to count as real.",
    )
    RAG_ARTICLE_FETCH_MAX_BYTES: int = Field(
        default=2_000_000, ge=10_000, le=20_000_000
    )
    RAG_ARTICLE_FETCH_CACHE_TTL_SECONDS: int = Field(
        default=21_600, ge=0, le=604_800
    )

    # ------------------------------------------------------------------
    # LLM context budget (Phase 6)
    # ------------------------------------------------------------------
    RAG_LLM_CONTEXT_BUDGET_TOKENS: int = Field(
        default=2_600,
        gt=512,
        le=32_768,
        description=(
            "Hard upper bound on the assembled LLM prompt. The application "
            "enforces this budget; the model server must never truncate."
        ),
    )
    RAG_LLM_OUTPUT_RESERVE_TOKENS: int = Field(
        default=1_024,
        gt=0,
        le=16_384,
        description="Tokens reserved for the model's JSON response.",
    )
    RAG_LLM_MAX_NUM_CTX: int = Field(
        default=4_096,
        gt=1_024,
        le=65_536,
        description="Upper clamp for the Ollama context window (sized for 8 GB GPU offload).",
    )
    RAG_PROMPT_EXCERPT_CHARS: int = Field(
        default=500,
        gt=0,
        le=8_000,
        description="Characters of each evidence excerpt in the LLM prompt.",
    )
    RAG_PROMPT_MIN_EVIDENCE_ITEMS: int = Field(
        default=3,
        gt=0,
        le=50,
        description="Evidence items the budget manager keeps before hard-slicing.",
    )

    OLLAMA_BASE_URL: str = Field(
        default="http://ollama:11434",
        description="Internal Ollama HTTP endpoint.",
    )
    OLLAMA_MODEL: str = Field(
        default="qwen3:8b",
        description="Local Ollama model for research synthesis.",
    )
    OLLAMA_TIMEOUT_SECONDS: float = Field(default=180.0, gt=1, le=600)
    OLLAMA_TEMPERATURE: float = Field(default=0.1, ge=0, le=2)
    OLLAMA_CONTEXT_LENGTH: int = Field(
        default=4_096,
        gt=512,
        le=65_536,
        description=(
            "Requested Ollama num_ctx. Must cover the Phase 6 prompt budget "
            "plus the response reserve while fitting cleanly in local GPU VRAM."
        ),
    )
    HF_ARTIFACTS_REPO: str = Field(
        default="Meet-Jain-0170/tradeai-artifacts",
        description="Hugging Face Hub repo ID hosting Lakehouse Parquet, LightGBM bundles, and LoRA adapter.",
    )
    HF_TOKEN: SecretStr | None = Field(
        default=None,
        description="Optional Hugging Face access token for private artifact repos.",
    )
    RESEARCH_NEWS_LIMIT: int = Field(default=12, gt=1, le=50)

    # ------------------------------------------------------------------ #
    # Brokers (optional - required only from Phase 14 onwards)            #
    # ------------------------------------------------------------------ #

    UPSTOX_API_KEY: SecretStr | None = Field(
        default=None,
        description="Upstox API key.  Optional until the broker phase.",
    )
    UPSTOX_API_SECRET: SecretStr | None = Field(
        default=None,
        description="Upstox API secret.  Optional until the broker phase.",
    )
    UPSTOX_ACCESS_TOKEN: SecretStr | None = Field(
        default=None,
        description=(
            "Upstox OAuth access token used for market-data APIs. Never "
            "expose to the frontend."
        ),
    )
    ZERODHA_API_KEY: SecretStr | None = Field(
        default=None,
        description="Zerodha API key.  Optional until the broker phase.",
    )
    ZERODHA_API_SECRET: SecretStr | None = Field(
        default=None,
        description="Zerodha API secret.  Optional until the broker phase.",
    )

    # ------------------------------------------------------------------ #
    # Market Data (Phase 4)                                                #
    # ------------------------------------------------------------------ #

    MARKET_DATA_QUOTE_TTL_SECONDS: int = Field(
        default=30,
        description="Redis TTL in seconds for cached market quotes.",
        gt=0,
    )
    MARKET_DATA_INDICES_TTL_SECONDS: int = Field(
        default=60,
        description="Redis TTL in seconds for cached market indices.",
        gt=0,
    )
    MARKET_DATA_HISTORY_TTL_SECONDS: int = Field(
        default=300,
        description="Redis TTL in seconds for cached OHLCV history.",
        gt=0,
    )
    MARKET_DATA_OPTIONS_TTL_SECONDS: int = Field(
        default=30,
        description="Redis TTL in seconds for cached options chain.",
        gt=0,
    )
    MARKET_DATA_WATCHLIST: list[str] = Field(
        default=["AAPL", "MSFT", "NVDA", "RELIANCE.NS"],
        description=(
            "Symbols ingested by the Celery background task. "
            "Set via comma-separated env var: "
            "MARKET_DATA_WATCHLIST=AAPL,MSFT,NVDA"
        ),
    )

    # ------------------------------------------------------------------ #
    # Celery (Phase 4)                                                     #
    # ------------------------------------------------------------------ #

    CELERY_BROKER_URL: str = Field(
        default="redis://localhost:6379/1",
        description=(
            "Celery broker URL.  Uses Redis db=1 to avoid key collisions "
            "with auth JTI keys stored in db=0."
        ),
    )
    CELERY_RESULT_BACKEND: str = Field(
        default="redis://localhost:6379/1",
        description="Celery result backend URL.",
    )

    # ------------------------------------------------------------------ #
    # Automation & n8n Workflows                                           #
    # ------------------------------------------------------------------ #

    AUTOMATION_API_KEY: SecretStr | None = Field(
        default=None,
        description=(
            "Scoped machine-to-machine key (X-Automation-Key header) for n8n workflows."
        ),
    )
    N8N_BASE_URL: str = Field(
        default="http://localhost:5678",
        description="Base URL for the n8n workflow engine.",
    )
    N8N_WEBHOOK_URL: str | None = Field(
        default=None,
        description="Optional outbound webhook endpoint in n8n for TradeAI alerts.",
    )
    N8N_WEBHOOK_SECRET: SecretStr | None = Field(
        default=None,
        description="HMAC-SHA256 signing secret for outbound n8n webhook payloads.",
    )

    # ------------------------------------------------------------------ #
    # Validators                                                           #
    # ------------------------------------------------------------------ #

    @field_validator(
        "OPENAI_API_KEY",
        "UPSTOX_API_KEY",
        "UPSTOX_API_SECRET",
        "UPSTOX_ACCESS_TOKEN",
        "ZERODHA_API_KEY",
        "ZERODHA_API_SECRET",
        "AUTOMATION_API_KEY",
        "N8N_WEBHOOK_URL",
        "N8N_WEBHOOK_SECRET",
        mode="before",
    )
    @classmethod
    def normalize_empty_optional_secrets(cls, value: object) -> object:
        """Convert empty strings or empty SecretStrs to None for optional API keys."""
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        if isinstance(value, SecretStr) and not value.get_secret_value().strip():
            return None
        return value

    @field_validator("JWT_SECRET_KEY", mode="before")
    @classmethod
    def jwt_secret_must_be_strong(cls, value: object) -> object:
        """Reject an absent or short JWT secret at startup.

        A minimum length of 32 characters is enforced so that trivially
        weak secrets (e.g. ``"123"`` or ``"secret"``) are caught before
        the server starts.
        """
        raw = str(value).strip() if value else ""
        if not raw:
            raise ValueError(
                "JWT_SECRET_KEY must not be empty. "
                "Set a cryptographically random secret in your .env file."
            )
        if len(raw) < 32:
            raise ValueError(
                f"JWT_SECRET_KEY must be at least 32 characters long "
                f"(got {len(raw)}).  Generate one with: "
                f'python -c "import secrets; print(secrets.token_hex(32))"'
            )
        return value

    # ------------------------------------------------------------------ #
    # Derived helpers                                                      #
    # ------------------------------------------------------------------ #

    @property
    def is_production(self) -> bool:
        """Return True when running in the production environment."""
        return self.APP_ENV == AppEnvironment.PRODUCTION

    @property
    def is_development(self) -> bool:
        """Return True when running in the development environment."""
        return self.APP_ENV == AppEnvironment.DEVELOPMENT

    @property
    def effective_log_level(self) -> str:
        """Return the effective log level.

        When ``APP_DEBUG`` is True the level is forced to ``DEBUG``
        regardless of the ``LOG_LEVEL`` setting.
        """
        return "DEBUG" if self.APP_DEBUG else self.LOG_LEVEL


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings singleton.

    The instance is created once on first call and reused for the
    lifetime of the process.  Tests that need different values should
    call ``get_settings.cache_clear()`` before and after the test.
    """
    return Settings()  # type: ignore[call-arg]
