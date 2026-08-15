"""Entraînement rapide pour la CI (C13) : ingestion réelle mais à périmètre
réduit (quelques départements pour la météo, au lieu des 96), puis
entraînement. Utilisé par .github/workflows/model-ci.yml — la CI valide que
le pipeline train→eval fonctionne réellement de bout en bout à chaque
exécution planifiée/déclenchée, sans reproduire le backfill complet
(~1h30-2h, cf. INCIDENTS.md) à chaque run.

Le backfill complet (tous départements, historique météo long) reste un
run manuel : `python scripts/ingest_and_aggregate.py` (Phase 1) puis
`python -m model.model` avant une mise en production réelle du modèle.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

# Permet `python scripts/ci_train.py` sans PYTHONPATH explicite (utilisé tel
# quel par .github/workflows/model-ci.yml). Bug réel rencontré en Phase 6,
# qui aurait aussi cassé ce job CI — cf. INCIDENTS.md.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Imports après la manipulation de sys.path ci-dessus (nécessaire pour
# qu'ils soient résolvables), d'où le # noqa: E402 (import pas en tête de fichier).
from data_pipeline.database import init_duckdb_schema  # noqa: E402
from data_pipeline.ingestion import calendrier_scolaire, meteo_france, sentinelles, urgences_spf  # noqa: E402
from model.model import entrainer  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# Un département par région suffit pour que le pipeline dispose d'au moins
# quelques semaines complètes (incidence x météo x calendrier) par région.
DEPARTEMENTS_CI = ["75", "13", "69", "33", "59", "44", "67", "35", "21", "31", "76", "63", "2A"]


def main() -> int:
    # Prépare le schéma DuckDB avant toute ingestion.
    init_duckdb_schema()

    # Ingestion réelle des 4 sources, mais météo restreinte au périmètre CI
    # (sentinelles en span="short" aussi, pour rester rapide).
    resultats = [
        sentinelles.ingest(span="short"),
        urgences_spf.ingest(),
        calendrier_scolaire.ingest(),
        meteo_france.ingest(departements=DEPARTEMENTS_CI),
    ]
    for r in resultats:
        logger.info("%s : %s (%d lignes) %s", r.source, "OK" if r.succes else "ÉCHEC", r.lignes_ingerees, r.erreur or "")

    if not any(r.succes for r in resultats):
        logger.error("Toutes les sources ont échoué, entraînement annulé.")
        return 1

    try:
        metadata = entrainer()
    except ValueError as exc:
        # Pas assez de données pour entraîner (ex: périmètre CI trop
        # restreint) : échec propre plutôt qu'une exception non gérée.
        logger.error("Entraînement impossible : %s", exc)
        return 1

    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    logger.info("Entraînement CI terminé : version=%s promue=%s", metadata["version"], metadata["promu_en_production"])
    return 0


if __name__ == "__main__":
    # Code de sortie transmis au shell, exploité par la CI pour détecter un échec.
    sys.exit(main())
