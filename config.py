from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Neon/Vercel отдают postgresql:// — для async SQLAlchemy нужен asyncpg."""
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str = ""
    getcourse_account: str = ""
    getcourse_api_key: str = ""
    getcourse_course_id: int = 0
    getcourse_questionnaire_url: str = ""
    support_url: str = "https://t.me/support"
    database_url: str = "sqlite+aiosqlite:///./tracker.db"
    dev_mode: bool = False

    webhook_host: str = "0.0.0.0"
    webhook_port: int = 8080
    webhook_secret: str = ""
    webhook_public_url: str = ""
    admin_telegram_ids: list[int] = []

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def parse_admin_ids(cls, value: object) -> list[int]:
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return [int(item) for item in value]
        if isinstance(value, int):
            return [value]
        if isinstance(value, str):
            return [int(part.strip()) for part in value.split(",") if part.strip()]
        return []

    @field_validator("getcourse_course_id", mode="before")
    @classmethod
    def empty_course_id(cls, value: object) -> object:
        if value == "" or value is None:
            return 0
        return value


settings = Settings()
settings.database_url = normalize_database_url(settings.database_url)
