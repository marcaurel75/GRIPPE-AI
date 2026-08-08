"""Chargement de la configuration depuis les variables d'environnement (.env)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")


def _env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise RuntimeError(
            f"Variable d'environnement manquante : {name}. "
            f"Copier .env.example en .env et la renseigner."
        )
    return value


POSTGRES_USER = _env("POSTGRES_USER", "episcope")
POSTGRES_PASSWORD = _env("POSTGRES_PASSWORD", "changeme")
POSTGRES_DB = _env("POSTGRES_DB", "episcope")
POSTGRES_HOST = _env("POSTGRES_HOST", "localhost")
POSTGRES_PORT = _env("POSTGRES_PORT", "5432")

POSTGRES_URL = (
    f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

DUCKDB_PATH = _env("DUCKDB_PATH", str(REPO_ROOT / "data_pipeline" / "episcope.duckdb"))

API_SECRET_KEY = _env("API_SECRET_KEY", "changeme")
