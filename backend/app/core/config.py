from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "A-Z Project Assistant"
    environment: str = "development"
    database_url: str = "sqlite:///./az_assistant.db"
    jwt_secret_key: str = "dev-only-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080  # 7 days
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]

    # Email settings for MFA / Password Reset OTP (Resend HTTPS API or SMTP)
    resend_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@az-assistant.local"
    smtp_use_tls: bool = True
    otp_expire_minutes: int = 10

    # Optional GitHub Personal Access Token for higher API rate limits (5,000 req/hr)
    github_token: str = ""

    # Optional LLM provider keys for AI Guidance & Blueprint generation (free-tier failover supported)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Optional self-hosted/mirror Kroki base URL for diagram rendering failover
    kroki_mirror_url: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
