"""Chargement de la configuration depuis les variables d'environnement (.env)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Racine du repo (deux niveaux au-dessus de ce fichier) : sert de point de
# référence pour localiser .env et les fichiers de données/référentiels sans
# dépendre du répertoire de travail courant.
REPO_ROOT = Path(__file__).resolve().parent.parent
# Charge les variables définies dans .env dans l'environnement du process
# (os.environ) — n'écrase pas une variable déjà présente (ex : définie par
# Docker Compose via `environment:`).
load_dotenv(REPO_ROOT / ".env")


def _env(name: str, default: str | None = None, required: bool = False) -> str:
    # Lit la variable d'environnement `name`, ou `default` si absente.
    value = os.getenv(name, default)
    # Si la variable est marquée obligatoire et qu'aucune valeur (ni env ni
    # défaut) n'est disponible, on arrête tout de suite avec un message
    # explicite plutôt que de laisser une erreur cryptique plus loin.
    if required and not value:
        raise RuntimeError(
            f"Variable d'environnement manquante : {name}. "
            f"Copier .env.example en .env et la renseigner."
        )
    return value


# Identifiants de connexion PostgreSQL, chacun avec une valeur par défaut
# adaptée au développement local (surchargée en production via .env/Docker).
POSTGRES_USER = _env("POSTGRES_USER", "episcope")
POSTGRES_PASSWORD = _env("POSTGRES_PASSWORD", "changeme")
POSTGRES_DB = _env("POSTGRES_DB", "episcope")
POSTGRES_HOST = _env("POSTGRES_HOST", "localhost")
POSTGRES_PORT = _env("POSTGRES_PORT", "5432")

# URL de connexion SQLAlchemy complète, assemblée à partir des variables
# ci-dessus (dialecte postgresql + driver psycopg2).
POSTGRES_URL = (
    f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

# Chemin du fichier DuckDB local (couche big data) — par défaut à côté de ce
# module, dans data_pipeline/.
DUCKDB_PATH = _env("DUCKDB_PATH", str(REPO_ROOT / "data_pipeline" / "episcope.duckdb"))

# Clé API statique attendue dans l'en-tête X-API-Key par les 3 services FastAPI.
API_SECRET_KEY = _env("API_SECRET_KEY", "changeme")
