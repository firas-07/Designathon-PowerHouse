"""Central settings. Every module reads config from here, never from os.environ directly."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # repo-root .env first, backend/.env may override
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Hexa Guard"
    log_level: str = "INFO"

    # LLM (OpenAI-compatible; OpenRouter by default)
    llm_base_url: str = "https://openrouter.ai/api/v1"
    # Comma-separated. Tried in order; later keys are backups when one is rate-limited / out of quota.
    llm_api_keys: SecretStr = SecretStr("")
    llm_model: str = "particle-ai/particle-1:free"
    # Comma-separated backup models, tried after the primary has failed on every key.
    llm_fallback_models: str = ""
    llm_timeout_seconds: float = 120
    llm_temperature: float = 0
    llm_max_tokens: int = 12000
    llm_json_mode: bool = True
    llm_mode: str = Field(default="cache_first", pattern="^(cache_first|live|cache_only)$")
    llm_cache_dir: str = "data/cache"
    pipeline_workers: int = 3  # parallel LLM calls per stage (DB writes stay single-threaded)
    extract_batch_chars: int = 5000
    map_batch_size: int = 3

    # Database
    database_url: str = "sqlite:///./data/app.db"

    # SSO (Microsoft Entra ID). Empty client id = demo role switcher.
    azure_ad__client_id: str = ""
    azure_ad__client_secret: SecretStr = SecretStr("")
    azure_ad__tenant_id: str = ""
    public_base_url: str = "http://localhost:8000"
    sso_admin_emails: str = ""
    sso_full_logout: bool = False
    session_secret: SecretStr = SecretStr("")

    # API
    cors_origins: str = "http://localhost:5173"

    # Compliance rules
    confidence_low_threshold: float = 0.6
    confidence_high_threshold: float = 0.8
    unverified_citation_confidence_cap: float = 0.3
    review_sla_days: int = 3

    @property
    def sso_enabled(self) -> bool:
        return bool(self.azure_ad__client_id and self.azure_ad__tenant_id and self.azure_ad__client_secret.get_secret_value())

    @property
    def sso_admin_list(self) -> list[str]:
        return [e.strip().lower() for e in self.sso_admin_emails.split(",") if e.strip()]

    @property
    def api_key_list(self) -> list[str]:
        return [k.strip() for k in self.llm_api_keys.get_secret_value().split(",") if k.strip()]

    @property
    def model_list(self) -> list[str]:
        extra = [m.strip() for m in self.llm_fallback_models.split(",") if m.strip()]
        return [self.llm_model, *[m for m in extra if m != self.llm_model]]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cache_path(self) -> Path:
        p = Path(self.llm_cache_dir)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative sqlite paths against backend/ so cwd doesn't matter."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix) and not self.database_url.startswith(prefix + "/"):
            rel = self.database_url[len(prefix):]
            return prefix + str((BACKEND_DIR / rel).resolve())
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
