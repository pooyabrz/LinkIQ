import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Database Configuration
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:password@localhost:5432/urlshortener"
    )
    
    # Application Configuration
    APP_NAME: str = "URL Shortener"
    APP_VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    
    # TTL Configuration (in minutes)
    APP_TTL_MINUTES: int = int(os.getenv("APP_TTL_MINUTES", "1440"))
    
    class Config:
        case_sensitive = True
        env_file = ".env"


settings = Settings()
