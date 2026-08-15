"""Point d'entrée unique Phase 1 : ingestion (C1) puis agrégation (C3).

Nécessite PostgreSQL démarré (`docker compose up -d`) pour l'étape
d'agrégation (l'ingestion, elle, n'écrit que dans DuckDB et n'a pas besoin
de PostgreSQL).

Usage : ./.venv/Scripts/python.exe scripts/ingest_and_aggregate.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

# Permet `python scripts/ingest_and_aggregate.py` sans PYTHONPATH explicite
# (le script est exécuté directement, pas comme module — sys.path ne contient
# pas la racine du repo par défaut). Bug réel rencontré en Phase 6, cf. INCIDENTS.md.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_pipeline.aggregation.weekly_regional import build_indicateur_hebdo, upsert_postgres  # noqa: E402
from data_pipeline.ingestion.run_all import run_all  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("### Étape 1/2 — Ingestion (C1) ###")
    resultats = run_all()
    n_ok = sum(1 for r in resultats if r.succes)
    logger.info("%d/%d source(s) en succès.", n_ok, len(resultats))
    for r in resultats:
        logger.info("  - %s : %s (%d lignes) %s", r.source, "OK" if r.succes else "ÉCHEC", r.lignes_ingerees, r.erreur or "")

    if n_ok == 0:
        # Sans aucune donnée fraîchement ingérée, l'agrégation ne ferait que
        # ré-agréger l'ancien état de DuckDB — préférable d'arrêter net.
        logger.error("Aucune source n'a réussi, agrégation annulée.")
        raise SystemExit(1)

    logger.info("### Étape 2/2 — Agrégation hebdo x régionale (C3) ###")
    df = build_indicateur_hebdo()
    logger.info("%d lignes (région x semaine) agrégées depuis DuckDB.", len(df))
    n = upsert_postgres(df)
    logger.info("%d lignes upsertées dans PostgreSQL (indicateur_hebdo).", n)


if __name__ == "__main__":
    main()
