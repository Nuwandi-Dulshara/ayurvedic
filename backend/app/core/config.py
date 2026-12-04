from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AYUR_", env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./ayurgenix.sqlite3"
    storage: Path = Path("private_storage")
    frontend_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    secure_cookies: bool = False
    max_file_bytes: int = 4 * 1024 * 1024
    max_request_bytes: int = 32 * 1024 * 1024
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    frontend_url: str = "http://localhost:5173"
    upload_scanner: str = ""


settings = Settings()
