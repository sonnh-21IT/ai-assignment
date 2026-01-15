from pydantic_settings import BaseSettings
from typing import Optional
import os


class Settings(BaseSettings):
    # Database - DATABASE_URL takes priority (from docker-compose environment)
    # pydantic-settings automatically maps DATABASE_URL (env) to database_url (field)
    database_url: Optional[str] = None
    postgres_user: str = "molecule_user"
    postgres_password: str = "molecule_pass"
    postgres_db: str = "molecule_db"
    
    def get_database_url(self) -> str:
        """Build database URL from components if not provided"""
        # Priority: DATABASE_URL env var > database_url from .env > build from components
        # Check environment variable directly first (docker-compose sets this)
        env_database_url = os.getenv("DATABASE_URL")
        if env_database_url:
            return env_database_url
        
        if self.database_url:
            return self.database_url
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@localhost:5432/{self.postgres_db}"
    
    # Redis
    redis_url: str = "redis://localhost:6379/1"
    
    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    
    # OpenAI
    openai_api_key: str
    
    # Pipeline configuration
    candidates_per_round: int = 10
    top_k_export: int = 10
    
    # Lipinski + TPSA filter configuration
    lipinski_mw_max: float = 500.0
    lipinski_logp_max: float = 5.0
    lipinski_hbd_max: int = 5
    lipinski_hba_max: int = 10
    tpsa_max: float = 140.0
    max_lipinski_violations: int = 1
    violation_penalty: float = 0.1
    
    # App Settings
    environment: str = "development"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()

