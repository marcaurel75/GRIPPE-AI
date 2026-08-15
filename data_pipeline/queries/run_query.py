"""Exécute une requête .sql de ce dossier (C2) et affiche le résultat.

Usage : python -m data_pipeline.queries.run_query postgres/top_regions_derniere_semaine.sql
        python -m data_pipeline.queries.run_query duckdb/pic_epidemique_par_saison.sql
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from data_pipeline.database import duckdb_connection, get_postgres_engine

# Dossier contenant ce script, donc aussi les sous-dossiers postgres/ et duckdb/.
QUERIES_DIR = Path(__file__).resolve().parent


def run(relative_path: str) -> pd.DataFrame:
    # Lit le contenu du fichier .sql demandé (ex: "duckdb/pic_epidemique_par_saison.sql").
    sql_path = QUERIES_DIR / relative_path
    sql = sql_path.read_text(encoding="utf-8")
    # Le premier segment du chemin (avant le "/") indique quel moteur utiliser.
    moteur = relative_path.split("/")[0]

    if moteur == "postgres":
        # Connexion SQLAlchemy classique vers PostgreSQL, requête exécutée
        # via pandas puis résultat rendu sous forme de DataFrame.
        with get_postgres_engine().connect() as conn:
            return pd.read_sql(text(sql), conn)
    elif moteur == "duckdb":
        # Même principe côté DuckDB, via la connexion SQLAlchemy dédiée.
        with duckdb_connection() as conn:
            return pd.read_sql(text(sql), conn)
    else:
        # Dossier ni "postgres" ni "duckdb" : erreur explicite plutôt que
        # d'essayer d'exécuter la requête sur le mauvais moteur.
        raise ValueError(f"Dossier de requête inconnu : {moteur} (attendu 'postgres' ou 'duckdb')")


if __name__ == "__main__":
    # Le script attend exactement un argument : le chemin relatif du fichier .sql.
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    df = run(sys.argv[1])
    # Affiche jusqu'à 30 lignes sans tronquer les colonnes trop larges (plus
    # lisible dans un terminal que les réglages par défaut de pandas).
    with pd.option_context("display.max_rows", 30, "display.width", 160):
        print(df)
