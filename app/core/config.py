from pydantic import Field, HttpUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", case_sensitive=True
    )
    DATABASE_URL: str = "sqlite:///./linkiq.db"
    BASE_URL: str = "http://localhost:8000"
    APP_TTL_MINUTES: int = Field(1440, gt=0)
    REDIS_URL: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    MAIL_FROM: str = "linkiq@localhost"
    ALLOW_SIGNUP: bool = False
    MODERATOR_EMAIL: str = ""
    AUTH_LIMIT: int = 20
    CREATE_LIMIT: int = 120
    REDIRECT_LIMIT: int = 1200
    ANALYTICS: bool = True
    EVENT_WORKER: bool = False
    QUEUE_LIMIT: int = Field(100000, gt=0)
    ATTRIBUTION_DAYS: int = Field(7, gt=0)
    RAW_DAYS: int = 30
    AGGREGATE_DAYS: int = 365
    SECURITY_DAYS: int = 90
    ASSIGNMENT_SECRET: str = ""
    RISK_MODEL: str = ""
    COUNTRY_PROXY: str = ""

    @property
    def local(self):
        return HttpUrl(self.BASE_URL).host in ("localhost", "127.0.0.1")

    @model_validator(mode="after")
    def check_origin(self):
        url = HttpUrl(self.BASE_URL)
        if (
            url.username
            or url.password
            or url.path != "/"
            or url.query
            or url.fragment
            or (not self.local and url.scheme != "https")
        ):
            raise ValueError(
                "BASE_URL must be an HTTPS origin or local development origin"
            )
        self.BASE_URL = str(url).rstrip("/")
        return self


settings = Settings()
