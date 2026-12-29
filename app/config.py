from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://bookstack:bookstack_dev_pass@localhost:5432/bookstack"
    test_database_url: str = "postgresql+psycopg://bookstack:bookstack_dev_pass@localhost:5432/bookstack_test"

    jwt_secret_key: str = "dev-only-change-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    hold_hours: int = 4
    student_max_active: int = 4
    student_loan_days: int = 14
    faculty_max_active: int = 10
    faculty_loan_days: int = 30
    max_renewals: int = 2
    daily_fine_inr: int = 5

    def model_post_init(self, __context: object) -> None:
        if self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if self.test_database_url.startswith("postgresql://"):
            self.test_database_url = self.test_database_url.replace("postgresql://", "postgresql+psycopg://", 1)

@lru_cache
def get_settings() -> Settings:
    return Settings()
