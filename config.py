# config.py
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Application
    APP_NAME: str = "VerifAI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/verifai"
    
    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    
    # Google Cloud Document AI
    GCP_PROJECT_ID: str = "678813934994"
    GCP_PROCESSOR_ID: str = "965509c5a0cd3495"
    GCP_LOCATION: str = "us"  # us or eu
    GOOGLE_APPLICATION_CREDENTIALS: Optional[str] = None  # Path to service account JSON
    
    # File Storage
    STORAGE_TYPE: str = "local"  # local, s3, or gcs
    STORAGE_PATH: str = "D:\\verifai_storage"  # For local storage (Windows default)
    
    # Google Cloud Storage
    GCS_BUCKET_NAME: Optional[str] = None  # For GCS storage
    
    # AWS S3 (if using S3)
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_BUCKET_NAME: Optional[str] = None
    AWS_REGION: Optional[str] = "us-east-1"
    
    # File Upload Limits
    MAX_FILE_SIZE_MB: int = 10
    ALLOWED_FILE_TYPES: list = [".pdf", ".png", ".jpg", ".jpeg"]
    
    # API
    API_V1_PREFIX: str = "/api/v1"
    
    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Processing
    PROCESSING_TIMEOUT_SECONDS: int = 300  # 5 minutes
    MAX_RETRY_ATTEMPTS: int = 3
    
    # Webhooks
    WEBHOOK_TIMEOUT_SECONDS: int = 10
    WEBHOOK_MAX_RETRIES: int = 3
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"

# Singleton settings instance
settings = Settings()

# Create storage directory if using local storage
if settings.STORAGE_TYPE == "local":
    import os
    try:
        os.makedirs(settings.STORAGE_PATH, exist_ok=True)
        os.makedirs(f"{settings.STORAGE_PATH}/uploads", exist_ok=True)
        os.makedirs(f"{settings.STORAGE_PATH}/processed", exist_ok=True)
    except Exception as e:
        # In Cloud Run, /tmp is already writable, ignore errors
        pass