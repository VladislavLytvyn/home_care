from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All configuration is read from environment variables (case-insensitive).
    Fields without a default are required — the service will refuse to start if
    they are missing.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database — assembled into a URL via the computed field below.
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "home_care"
    postgres_user: str = "postgres"
    postgres_password: str  # required — no default

    db_pool_min_size: int = 2
    db_pool_max_size: int = 10

    # Security — required, no default so the service won't start without it.
    fastapi_api_key: str

    @computed_field
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


# Single instance imported everywhere — no global state scattered across modules.
settings = Settings()
