"""Runtime configuration from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load .env from project root (parent of backend/)
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str
    demo_mode: bool
    data_dir: Path
    cors_origins: list[str]


def get_settings() -> Settings:
    data_dir = Path(os.getenv("GRIDGATE_DATA_DIR", str(BACKEND_DIR / "data")))
    data_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        database_url=os.getenv("DATABASE_URL", f"sqlite:///{data_dir / 'gridgate.db'}"),
        demo_mode=os.getenv("GRIDGATE_DEMO_MODE", "true").lower() in ("1", "true", "yes"),
        data_dir=data_dir,
        cors_origins=[o.strip() for o in os.getenv(
            "GRIDGATE_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()],
    )
