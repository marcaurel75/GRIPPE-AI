"""Orchestrateur d'ingestion (C1) : exécute les 4 sources indépendamment.

Une source qui échoue est journalisée et n'empêche pas les autres de
s'exécuter (cf. data_pipeline/ingestion/base.py). Le code de sortie du
process reflète l'échec total (aucune source en succès) pour permettre une
supervision simple en CI/cron, sans jamais interrompre l'exécution en cours
de route.
"""
from __future__ import annotations

import logging
import sys

from data_pipeline.database import init_duckdb_schema, init_postgres_schema
from data_pipeline.ingestion import calendrier_scolaire, meteo_france, sentinelles, urgences_spf
from data_pipeline.ingestion.base import IngestionResult

logger = logging.getLogger(__name__)

# Liste ordonnée (nom, fonction ingest) des 4 sources à exécuter — une seule
# liste à modifier pour ajouter/retirer une source de l'orchestration.
SOURCES = [
    ("sentinelles", sentinelles.ingest),
    ("urgences_spf", urgences_spf.ingest),
    ("meteo_france", meteo_france.ingest),
    ("calendrier_scolaire", calendrier_scolaire.ingest),
]


def run_all() -> list[IngestionResult]:
    # Prépare les deux schémas (DuckDB pour les tables brutes, PostgreSQL
    # pour le référentiel régions) avant toute ingestion.
    init_duckdb_schema()
    init_postgres_schema()

    results: list[IngestionResult] = []
    for name, ingest_fn in SOURCES:
        logger.info("=== Ingestion : %s ===", name)
        try:
            result = ingest_fn()
        except Exception as exc:  # noqa: BLE001 - garde-fou ultime, ne doit normalement jamais se déclencher
            # Chaque ingest() est censé capturer ses propres erreurs (voir
            # ingestion/base.py) ; ce filet de sécurité couvre le cas
            # (anormal) où une exception s'échapperait quand même.
            logger.exception("Source '%s' : erreur non interceptée par le script d'ingestion", name)
            result = IngestionResult(source=name, succes=False, erreur=str(exc))
        results.append(result)
        statut = "OK" if result.succes else "ÉCHEC"
        logger.info("=== %s : %s (%d lignes) %s ===", name, statut, result.lignes_ingerees, result.erreur or "")

    return results


if __name__ == "__main__":
    # Point d'entrée CLI : `python -m data_pipeline.ingestion.run_all`.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    outcomes = run_all()
    n_ok = sum(1 for o in outcomes if o.succes)
    print(f"\n{n_ok}/{len(outcomes)} source(s) en succès.")
    for o in outcomes:
        print(f"  - {o.source}: {'OK' if o.succes else 'ÉCHEC'} ({o.lignes_ingerees} lignes) {o.erreur or ''}")
    # Code de sortie 0 si au moins une source a réussi, 1 sinon — utilisable
    # tel quel par un cron/CI pour détecter un échec total.
    sys.exit(0 if n_ok > 0 else 1)
