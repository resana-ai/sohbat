from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from sohbat_common.prompts import missing


class Settings(BaseSettings):
    """The conductor's settings (``SOHBAT_CONDUCTOR_*``; the product's ``SOHBAT_*`` values are shared)."""

    model_config = SettingsConfigDict(
        env_prefix="SOHBAT_CONDUCTOR_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    api_url: AnyHttpUrl = AnyHttpUrl("http://sohbat-api:8000")  # the product API (/internal/v1)
    redis_url: RedisDsn | None = (
        None  # Valkey: the session bus; None = in-process (single-process demo)
    )
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")  # Core
    platform_token_url: AnyHttpUrl | None = None  # Core token endpoint for platform calls
    platform_client_id: str = "sohbat-api"  # service client registered in Core
    platform_client_secret: SecretStr = SecretStr("")  # OAuth client secret from the secret store
    token_url: AnyHttpUrl | None = (
        None  # the client-credentials endpoint for the product API (= Core's)
    )
    max_sessions: int = 20  # concurrent sessions per worker (spec §4)
    probe_timeout_ms: int = 800  # budget of the follow-up selection (spec §3)
    probe_selector: Literal["auto", "model", "rules"] = "auto"  # choose among approved follow-ups
    metrics_port: int = 8801  # Prometheus listener
    reconnect_after_seconds: float = 15.0  # the room is quiet this long: "reconnecting"
    interrupt_after_seconds: float = 120.0  # … and this long: "interrupted", with a resume link
    log_level: str = "INFO"  # logging severity threshold
    worker_name: str = "conductor-1"  # unique stream consumer name per worker
    ai_enabled: bool = True  # false: never call a model (rule-based follow-ups only)
    speech_enabled: bool = False  # speech to text through Core (uploaded or room audio)
    livekit_url: str | None = None  # the media server's address; None = text transport only
    livekit_api_key: str | None = None  # media server API key for the conductor
    livekit_api_secret: SecretStr = SecretStr("")  # signs the conductor's room tokens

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
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
