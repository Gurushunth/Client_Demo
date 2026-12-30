from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PLACEHOLDER = "change-me"


class Settings(BaseSettings):
    """Every setting comes from the environment (.env via docker compose)."""

    model_config = SettingsConfigDict(extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "portal"
    postgres_password: str
    postgres_db: str = "people_portal"

    demo_super_admin_password: str = ""
    demo_org_admin_password: str = ""
    demo_dept_staff_password: str = ""
    demo_viewer_password: str = ""
    demo_mode: bool = False

    seed_persons: int = 85_000
    seed_random: int = 2026

    cookie_secure: bool = False
    session_hours: int = 8
    login_max_failures: int = 5
    login_window_minutes: int = 15

    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_from: str = "People Data Portal <portal@example.com>"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    def check_placeholders(self) -> None:
        left = [
            name.upper()
            for name in (
                "postgres_password",
                "demo_super_admin_password",
                "demo_org_admin_password",
                "demo_dept_staff_password",
                "demo_viewer_password",
            )
            if getattr(self, name) in ("", PLACEHOLDER)
        ]
        if left:
            raise SystemExit(
                "Set these in .env before starting (setup.ps1 / setup.sh does it for you): "
                + ", ".join(left)
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
