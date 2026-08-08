"""Exécute une requête .sql de ce dossier (C2) et affiche le résultat.

Usage : python -m data_pipeline.queries.run_query postgres/top_regions_derniere_semaine.sql
        python -m data_pipeline.queries.run_query duckdb/pic_epidemique_par_saison.sql
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from data_pipeline.db import get_duckdb_connection, get_postgres_engine

QUERIES_DIR = Path(__file__).resolve().parent


def run(relative_path: str) -> pd.DataFrame:
    sql_path = QUERIES_DIR / relative_path
    sql = sql_path.read_text(encoding="utf-8")
    moteur = relative_path.split("/")[0]

    if moteur == "postgres":
        with get_postgres_engine().connect() as conn:
            return pd.read_sql(sql, conn)
    elif moteur == "duckdb":
        con = get_duckdb_connection()
        try:
            return con.execute(sql).fetchdf()
        finally:
            con.close()
    else:
        raise ValueError(f"Dossier de requête inconnu : {moteur} (attendu 'postgres' ou 'duckdb')")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    df = run(sys.argv[1])
    with pd.option_context("display.max_rows", 30, "display.width", 160):
        print(df)
