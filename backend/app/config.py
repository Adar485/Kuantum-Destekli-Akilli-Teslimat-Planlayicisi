from functools import lru_cache
from typing import Literal
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)
    app_env: str = "development"
    app_secret: SecretStr = SecretStr("")
    database_url: SecretStr = SecretStr("postgresql+psycopg://quantum_app@127.0.0.1:5432/quantum_delivery")
    migration_database_url: SecretStr | None = None
    auto_migrate: bool = True
    cors_origins: list[str] = ["http://127.0.0.1:3000", "http://localhost:3000"]
    frontend_url: str = "http://127.0.0.1:3000"
    cookie_secure: bool = False
    osrm_url: str | None = None
    geoapify_api_key: SecretStr | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    smtp_from: str | None = None
    ibm_quantum_token: SecretStr | None = None
    ibm_quantum_instance: str | None = None
    ibm_quantum_backend: str | None = None
    enable_qpu: bool = False
    # "device": every optimiser step runs on the QPU (many jobs). "simulator": parameters are optimised
    # locally (Aer, ideal) and only the final sampling runs on the QPU (one job per circuit).
    ibm_quantum_optimizer: Literal["device", "simulator"] = "device"
    # Stop submitting once the QPU time used by one run reaches this many seconds (None = no limit).
    ibm_quantum_max_seconds: float | None = Field(default=None, gt=0)
    allowed_osrm_urls: list[str] = ["https://router.project-osrm.org", "http://127.0.0.1:5000"]
    artifact_dir: str = "var/artifacts"
    local_qubit_limit: int = Field(default=16, ge=1, le=16)
    # "Continue without signing in": read-only sessions on this existing account (None = disabled).
    guest_user_email: str | None = None
    guest_session_hours: int = Field(default=8, ge=1, le=72)

    @model_validator(mode="after")
    def validate_security(self):
        if self.app_env != "test" and len(self.app_secret.get_secret_value()) < 32:
            raise ValueError("APP_SECRET must contain at least 32 random characters.")
        if self.app_env == "production" and (not self.cookie_secure or self.auto_migrate):
            raise ValueError("Production requires COOKIE_SECURE=true and a separate migration step.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
