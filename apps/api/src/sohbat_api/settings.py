from functools import lru_cache
from typing import Literal, Self

from pydantic import (
    AnyHttpUrl,
    NonNegativeInt,
    PositiveInt,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from sohbat_common.media import MediaConfig
from sohbat_common.prompts import missing


class Settings(BaseSettings):
    """Every setting is an env var with the ``SOHBAT_`` prefix.

    ``docs/configuration.md`` is generated from this class (``scripts/config_table.py``).
    """

    model_config = SettingsConfigDict(
        env_prefix="SOHBAT_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    root_path: str = ""  # HTTPRoute rewrites /api → /
    public_url: AnyHttpUrl = AnyHttpUrl("https://sohbat.resana.ai")  # event source and links
    room_url: AnyHttpUrl = AnyHttpUrl(
        "https://room.sohbat.resana.ai"
    )  # candidate links (/r/<token>)
    web_url: AnyHttpUrl = AnyHttpUrl("https://sohbat.resana.ai")  # edit and report links
    database_url: PostgresDsn  # postgresql+asyncpg://…
    # connections one web worker may hold: replicas x web_workers x (db_pool_size + db_max_overflow)
    # must stay below the database's max_connections
    db_pool_size: PositiveInt = 10  # connections kept open per web worker
    db_max_overflow: NonNegativeInt = 5  # extra connections in a rush
    web_workers: PositiveInt = 1  # API processes in one container
    redis_url: RedisDsn | None = None  # Valkey: idempotency, rate limits, session state, streams
    kafka_bootstrap: str | None = None  # None disables the outbox relay and consumers (local runs)
    oidc_issuer: AnyHttpUrl  # Resana identity ("Sign in with Resana")
    oidc_jwks_url: AnyHttpUrl  # signing keys of the identity provider
    oidc_audience: str = "sohbat"  # expected `aud` of access tokens
    # "fake" = in-process stand-in for Resana Core (tests and standalone demos)
    platform_mode: Literal["http", "fake"] = "http"
    platform_api_url: AnyHttpUrl = AnyHttpUrl(
        "https://api.resana.ai/platform/v1"
    )  # Core Platform API
    platform_token_url: AnyHttpUrl | None = None  # client-credentials endpoint of Core
    platform_client_id: str = "sohbat-api"  # service client of this product in Core (manifest)
    platform_client_secret: SecretStr = SecretStr("")  # from Vault
    core_register: bool = (
        False  # PUT the manifest to Core at startup (Core normally loads the file)
    )
    manifest_path: str | None = (
        None  # deploy/resana/product.yaml; found next to the package if unset
    )
    gateway_base_url: AnyHttpUrl | None = (
        None  # where Core's MCP and product gateway reach this API
    )
    platform_timeout_seconds: float = 5.0  # per call to Core
    ai_timeout_seconds: float = 20.0  # per Core AI call (evaluation, kit drafting)
    # model calls one web worker waits for at once; above it the rule-based draft is used
    ai_max_parallel: PositiveInt = 4
    secret_key: SecretStr  # HMAC contact keys, field encryption and session tokens (Vault)
    otel_endpoint: str | None = None  # OTLP/HTTP, e.g. http://otel-collector:4318
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    cors_origins: list[str] = []  # the room app and the web BFF call from these origins
    mcp_allowed_hosts: list[str] = [  # Host headers the MCP endpoint accepts (DNS rebinding guard)
        "sohbat.resana.ai",
        "sohbat-api.sohbat.svc",
        "sohbat-api.sohbat.svc:8000",
        "localhost",
        "localhost:8000",
        "localhost:8800",
        "127.0.0.1:8800",
        "sohbat-api.localhost:8800",
        "sohbat-api:8000",
        "api:8000",
        "test",
    ]
    authz_cache_seconds: int = 60  # cache of Core authorisation answers
    rate_limits: bool = (
        True  # false: no rate limits (CI's contract fuzzing); refused in staging/prod
    )

    # --- interviews -------------------------------------------------------------------------
    session_token_minutes: int = 240  # life of a candidate's session token (after join)
    public_link_otp: bool = False  # public links verify the phone with a Core OTP (prod: true)
    # what the evaluator does when no model answers: "rules" = a labelled, preliminary report from
    # simple rules; "queue" = keep the session queued and tell the candidate "within 24 hours"
    evaluator_fallback: Literal["rules", "queue"] = "rules"
    probe_selector: Literal["auto", "model", "rules"] = "auto"  # conductor follow-up selection
    resume_limit: int = 2  # resume links per interrupted session
    reconnect_grace_seconds: int = 120  # a drop shorter than this resumes from the same question
    heartbeat_ttl_seconds: int = 120  # room heartbeat lifetime before an interrupted session
    practice_audio_keep_default_hours: int = 24  # default practice audio retention
    practice_audio_keep_days: int = 30  # extended retention requested by the participant
    transcript_min_asr_confidence: float = 0.6  # below: flagged for the reviewer

    # --- speech (Core offers speech to text only; synthesis is the browser's) ----------------
    speech_enabled: bool = False  # uploaded answers transcribed through Core's AI API
    livekit_url: str | None = None  # http://… of sohbat-media (server API); None = text only
    livekit_public_url: str | None = None  # wss://… browsers connect to (default: from livekit_url)
    livekit_api_key: str | None = None  # media server API key for room access
    livekit_api_secret: SecretStr = SecretStr("")  # signs short-lived LiveKit access tokens
    livekit_token_seconds: int = 600  # a media token is only needed to connect (spec: 10 minutes)
    livekit_recording: bool = False  # audio-only egress to S3, and only with every consent
    livekit_egress_s3_endpoint: str | None = None  # the S3 address as the egress pod reaches it

    # --- storage ----------------------------------------------------------------------------
    s3_endpoint: str | None = None  # http://localhost:9000 (MinIO); None = in-memory blob store
    s3_bucket: str = "sohbat"  # private bucket for consented recordings and uploads
    s3_region: str = "ir-thr-1"  # S3 signing region
    s3_access_key: str | None = None  # storage access key ID
    s3_secret_key: SecretStr = SecretStr("")  # storage secret from the secret store
    s3_server_side_encryption: str = "AES256"  # "" on a MinIO without a KMS key (local runs)
    playback_url_seconds: int = 300  # signed playback links live five minutes

    # --- other products (off until they are reachable) -------------------------------------
    vaght_enabled: bool = False  # consume vaght.booking.* and create live sessions from bookings
    vaght_kits: dict[str, str] = {}  # Vaght event type IDs mapped to published interview kit IDs
    tavan_enabled: bool = False  # offer Tavan's code sandbox in technical interviews
    tavan_url: AnyHttpUrl | None = None  # private Tavan API origin, without /v1

    # --- services (internal) ----------------------------------------------------------------
    internal_clients: list[str] = ["sohbat-api"]  # Core service clients allowed on /internal/v1

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.env in {"staging", "prod"}:
            for name, value in self:
                secret = value.get_secret_value() if isinstance(value, SecretStr) else ""
                if secret.startswith(("dev-only", "change-me")) or secret.endswith("-dev-secret"):
                    raise ValueError(f"{name} still has its development value")
            if not self.platform_client_secret.get_secret_value():
                raise ValueError("platform_client_secret is required in staging and prod")
            if absent := missing():
                raise ValueError(
                    f"SOHBAT_PROMPTS_DIR has no file for the prompts {', '.join(absent)}"
                )
            if self.platform_mode != "http":
                raise ValueError("platform_mode must be 'http' outside dev and test")
            if self.redis_url is None or self.kafka_bootstrap is None:
                raise ValueError("redis_url and kafka_bootstrap are required in staging and prod")
            if len(self.secret_key.get_secret_value()) < 32:
                raise ValueError("secret_key must be at least 32 characters")
            if not self.rate_limits:
                raise ValueError("rate_limits cannot be switched off in staging and prod")
            if not self.public_link_otp:
                raise ValueError("public_link_otp must be on in staging and prod")
        return self

    @property
    def media(self) -> MediaConfig:
        return MediaConfig(
            url=self.livekit_url,
            public_url=self.livekit_public_url,
            api_key=self.livekit_api_key,
            api_secret=self.livekit_api_secret.get_secret_value() or None,
            token_seconds=self.livekit_token_seconds,
        )

    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.get_secret_value().encode()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
