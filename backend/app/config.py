from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _to_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    db_driver: str
    db_server: str
    db_database: str
    db_trusted_connection: bool
    db_username: str | None
    db_password: str | None
    db_encrypt: bool
    db_trust_server_certificate: bool
    openai_api_key: str | None
    openai_model: str
    tesseract_cmd: str | None
    api_cors_origins: list[str]

    def build_connection_string(self, database: str | None = None) -> str:
        db_name = database or self.db_database
        parts: list[str] = [
            f"DRIVER={{{self.db_driver}}}",
            f"SERVER={self.db_server}",
            f"DATABASE={db_name}",
            f"Encrypt={'yes' if self.db_encrypt else 'no'}",
            f"TrustServerCertificate={'yes' if self.db_trust_server_certificate else 'no'}",
        ]

        if self.db_trusted_connection:
            parts.append("Trusted_Connection=yes")
        else:
            if not self.db_username or not self.db_password:
                raise ValueError(
                    "DB_USERNAME and DB_PASSWORD must be set when DB_TRUSTED_CONNECTION is false."
                )
            parts.append(f"UID={self.db_username}")
            parts.append(f"PWD={self.db_password}")

        return ";".join(parts) + ";"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(dotenv_path=dotenv_path, override=True)

    return Settings(
        db_driver=os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server"),
        db_server=os.getenv("DB_SERVER", r"localhost\SQLEXPRESS"),
        db_database=os.getenv("DB_DATABASE", "notesapp_db"),
        db_trusted_connection=_to_bool(os.getenv("DB_TRUSTED_CONNECTION"), True),
        db_username=os.getenv("DB_USERNAME") or None,
        db_password=os.getenv("DB_PASSWORD") or None,
        db_encrypt=_to_bool(os.getenv("DB_ENCRYPT"), False),
        db_trust_server_certificate=_to_bool(
            os.getenv("DB_TRUST_SERVER_CERTIFICATE"), True
        ),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        tesseract_cmd=os.getenv("TESSERACT_CMD") or None,
        api_cors_origins=_split_csv(
            os.getenv("API_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        ),
    )
