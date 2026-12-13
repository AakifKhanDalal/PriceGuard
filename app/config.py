from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PriceGuard"
    APP_ENV: str = "development"
    DATABASE_URL: str = "sqlite:///./priceguard_local.db"
    CURRENCY_SYMBOL: str = "₹"
    DEFAULT_GRACE_PERCENT: float = 0.0
    PRICE_STALE_HOURS: int = 48
    REQUEST_TIMEOUT_SECONDS: int = 10
    MAX_SCRAPE_WORKERS: int = 4
    USER_AGENT: str = "PriceGuardComplianceBot/1.0 (+https://example.com/compliance-policy)"

    SMTP_ENABLED: bool = False
    SMTP_HOST: str = "smtp.example.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    ALERT_RECIPIENT_EMAIL: str = "compliance@example.com"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()