import os
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database Settings
    DB_HOST: Optional[str] = None
    DB_PORT: Optional[str] = None
    DB_USER: Optional[str] = None
    DB_PASSWORD: Optional[str] = None
    DB_NAME: Optional[str] = None

    @property
    def DATABASE_URL(self) -> str:
        if (
            self.DB_USER
            and self.DB_PASSWORD
            and self.DB_HOST
        ):
            return (
                f"postgresql://{self.DB_USER}:"
                f"{self.DB_PASSWORD}@{self.DB_HOST}:"
                f"{self.DB_PORT}/{self.DB_NAME}"
            )

        backend_dir = os.path.dirname(
            os.path.dirname(
                os.path.abspath(__file__)
            )
        )

        db_path = os.path.join(
            backend_dir,
            "sales_automation.db",
        )

        return f"sqlite:///{db_path}"

    @property
    def ASYNC_DATABASE_URL(self) -> str:
        return self.DATABASE_URL

    # LLM Settings
    OLLAMA_BASE_URL: str = (
        "http://localhost:11434"
    )

    OLLAMA_MODEL: str = "qwen2.5:3b"

    SIMULATE_LLM: bool = True

    
    # Email Integration Settings
    RESEND_API_KEY: Optional[str] = None
    TEST_RECIPIENT_EMAIL: Optional[str] = None


settings = Settings()