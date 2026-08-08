"""Connexions PostgreSQL (référentiel + agrégats servis par l'API) et DuckDB
(couche big data, données quasi brutes d'ingestion, séries longues)."""
from __future__ import annotations

import json
import logging

import duckdb
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from data_pipeline import config
from data_pipeline.models import Base, Region

logger = logging.getLogger(__name__)

_engine: Engine | None = None


def get_postgres_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(config.POSTGRES_URL, future=True)
    return _engine


def get_postgres_session() -> Session:
    return Session(get_postgres_engine())


def init_postgres_schema() -> None:
    """Crée les tables (si absentes) et amorce le référentiel des régions."""
    engine = get_postgres_engine()
    Base.metadata.create_all(engine)

    regions_ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "regions.json").read_text(encoding="utf-8"))
    with get_postgres_session() as session:
        existing = {r.code_insee for r in session.query(Region).all()}
        added = 0
        for r in regions_ref["regions"]:
            if r["code_insee"] not in existing:
                session.add(Region(code_insee=r["code_insee"], nom=r["nom"]))
                added += 1
        session.commit()
    logger.info("Référentiel régions : %d région(s) ajoutée(s)", added)


# --- DuckDB : couche big data, tables quasi brutes par source ---

_RAW_TABLES_DDL = {
    "raw_sentinelles": """
        CREATE TABLE IF NOT EXISTS raw_sentinelles (
            indicateur_code INTEGER,
            indicateur_libelle VARCHAR,
            semaine INTEGER,            -- format AAAASS (ex: 202502)
            region_code_insee VARCHAR,
            region_nom VARCHAR,
            incidence DOUBLE,
            incidence_bas DOUBLE,
            incidence_haut DOUBLE,
            incidence_100k DOUBLE,
            incidence_100k_bas DOUBLE,
            incidence_100k_haut DOUBLE,
            ingere_le TIMESTAMP
        )
    """,
    "raw_urgences_spf": """
        CREATE TABLE IF NOT EXISTS raw_urgences_spf (
            pathologie VARCHAR,          -- 'grippe' | 'ira' | 'gastro'
            semaine VARCHAR,             -- format ISO 'AAAA-Snn'
            date_complet DATE,
            region_code_insee VARCHAR,
            region_nom VARCHAR,
            tranche_age VARCHAR,
            taux_passages_urgences DOUBLE,
            taux_hospit_urgences DOUBLE,
            taux_actes_sos_medecins DOUBLE,
            ingere_le TIMESTAMP
        )
    """,
    "raw_meteo": """
        CREATE TABLE IF NOT EXISTS raw_meteo (
            departement_code VARCHAR,
            region_code_insee VARCHAR,
            num_poste VARCHAR,
            date DATE,
            temperature_moyenne DOUBLE,  -- TM, °C
            humidite_moyenne DOUBLE,     -- UM, %
            ingere_le TIMESTAMP
        )
    """,
    "raw_calendrier_scolaire": """
        CREATE TABLE IF NOT EXISTS raw_calendrier_scolaire (
            academie VARCHAR,
            region_code_insee VARCHAR,
            zone VARCHAR,
            annee_scolaire VARCHAR,
            description VARCHAR,
            date_debut DATE,
            date_fin DATE,
            ingere_le TIMESTAMP
        )
    """,
}


def get_duckdb_connection() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(config.DUCKDB_PATH)


def init_duckdb_schema() -> None:
    con = get_duckdb_connection()
    try:
        for name, ddl in _RAW_TABLES_DDL.items():
            con.execute(ddl)
            logger.info("Table DuckDB '%s' prête", name)
    finally:
        con.close()
