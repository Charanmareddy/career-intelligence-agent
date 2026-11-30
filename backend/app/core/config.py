from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
import os

class Settings(BaseSettings):
    PROJECT_NAME: str = "AI Career Intelligence Agent"
    API_V1_STR: str = "/api/v1"
    
    # Storage settings
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    STORAGE_DIR: Path = BASE_DIR.parent / "storage"
    RESUME_STORAGE_DIR: Path = STORAGE_DIR / "resumes"
    
    # Upload constraints
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_EXTENSIONS: set = {".pdf", ".docx"}
    ALLOWED_MIME_TYPES: set = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream"
    }
    
    # Gemini API settings
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    DEFAULT_GEMINI_MODEL: str = "gemini-2.5-flash"
    
    # Database & Redis settings
    DATABASE_URL: str = ""
    REDIS_URL: str = ""

    @property
    def async_database_url(self) -> str:
        """Returns async database URL for SQLAlchemy 2.0 async engine."""
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            return url
        db_file = self.STORAGE_DIR / "career_agent.db"
        return f"sqlite+aiosqlite:///{db_file.as_posix()}"

    @property
    def sync_database_url(self) -> str:
        """Returns sync database URL for Alembic migrations and synchronous tooling."""
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if "+asyncpg" in url:
                url = url.replace("+asyncpg", "", 1)
            elif "+aiosqlite" in url:
                url = url.replace("+aiosqlite", "", 1)
            return url
        db_file = self.STORAGE_DIR / "career_agent.db"
        return f"sqlite:///{db_file.as_posix()}"

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
settings.RESUME_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
