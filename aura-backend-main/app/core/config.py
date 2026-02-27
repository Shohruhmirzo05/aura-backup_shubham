from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # App Settings
    PROJECT_NAME: str = "AURA API"
    ENVIRONMENT: str = "development"
    
    # Postgres Settings
    POSTGRES_USER: str = ""
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""
    
    # Apple Auth
    APPLE_CLIENT_ID: str = ""
    
    # AWS Configuration
    AWS_REGION: str = ""
    S3_BUCKET_NAME: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    
    # Database
    DATABASE_URL: str = "" 
    
    GOOGLE_API_KEY: str = ""
    
    SECRET_KEY: str = ""
    ALGORITHM: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    REFRESH_TOKEN_EXPIRE_DAYS: int
    
    # Rate Limiting & Abuse Protection
    RATE_LIMIT_JOBS_PER_HOUR: int = 10  # Max jobs per user per hour
    RATE_LIMIT_JOBS_PER_IP_HOUR: int = 20  # Max jobs per IP per hour
    DAILY_CREDIT_SPENDING_LIMIT: int = 100  # Max credits a user can spend per day
    RATE_LIMIT_WINDOW_MINUTES: int = 60  # Window size for rate limiting

    # Testing
    TEST_FORCE_RETRY: bool = False  # Force retry logic for testing

    # Default Assets
    DEFAULT_AUDIO_S3_KEY: str = "assets/default_music.mp3"  # Default background music

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()