"""Application settings, loaded from environment variables and `backend/.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "NextBanyan"

    # Database
    database_url: str = "postgresql+psycopg://double:double@127.0.0.1:5432/double"
    test_database_url: str = "postgresql+psycopg://double:double@127.0.0.1:5432/double_test"
    db_pool_size: int = 4
    db_max_overflow: int = 2

    # Secrets (must be overridden outside tests; generated on the server into .env)
    secret_key: str = Field(default="dev-insecure-secret-key-change-me-0000000000", min_length=32)
    hash_secret: str = Field(default="dev-insecure-hash-secret-change-me-000000000", min_length=32)

    # Auth cookies / tokens
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    password_reset_minutes: int = 60
    argon2_time_cost: int = 2  # OWASP baseline (m=19 MiB, t=2, p=1); fits a 1 GB server
    argon2_memory_kib: int = 19456
    cookie_secure: bool = False
    cookie_domain: str | None = None

    # Web
    public_base_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"
    docs_mode: Literal["public", "admin", "off"] = "public"
    rate_limit_enabled: bool = True

    # Files
    upload_dir: Path = BACKEND_DIR.parent / "uploads"
    max_upload_bytes: int = 5 * 1024 * 1024
    backup_dir: Path = Path("/var/backups/double")  # where deploy/scripts/backup.sh writes

    # Email updates: off until SMTP_HOST and SMTP_FROM are set
    smtp_host: str = ""
    smtp_port: int = 587  # 587 upgrades to TLS, 465 starts with it; nothing is sent unencrypted
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # NextBanyan <updates@nextbanyan.in>

    # WhatsApp updates (Meta's Cloud API): off until the first five are set
    whatsapp_number: str = ""  # the number people write to, with country code
    whatsapp_phone_number_id: str = ""
    whatsapp_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_template: str = "account_update"
    whatsapp_language: str = "en"

    # Razorpay: online payments (app/services/razorpay.py)
    razorpay_key_id: str = ""  # rzp_test_… or rzp_live_…
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # Instagram: proves who runs a page and reads its numbers (app/services/instagram.py)
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    meta_app_secret: str = ""  # optional: the Meta app's own secret, for its "app removed" calls

    # Fraud checks
    staff_velocity_limit: int = 10  # flag when one staff user redeems more than N codes in 10 min
    fast_redeem_seconds: int = 60
    high_bill_multiplier: int = 5
    high_bill_min_samples: int = 3
    code_ip_limit_per_hour: int = 5
    code_deal_limit_per_hour: int = 300

    @model_validator(mode="after")
    def _require_real_secrets_in_production(self) -> "Settings":
        if self.environment == "production" and any(
            "dev-insecure" in v for v in (self.secret_key, self.hash_secret)
        ):
            raise ValueError(
                "SECRET_KEY and HASH_SECRET must be set to random values in production."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
