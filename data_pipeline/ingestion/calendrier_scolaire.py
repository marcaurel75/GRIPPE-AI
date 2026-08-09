"""Ingestion calendrier scolaire (C1) — dates de vacances par académie.

Source : "Calendrier scolaire", data.education.gouv.fr (Licence Ouverte /
Etalab), API Opendatasoft Explore v2.1, sans clé requise. On filtre
`population="-"` pour ne garder que les périodes de vacances applicables à
tous les élèves (les entrées `Enseignants`/pré-rentrée sont hors périmètre).

L'académie est mise en correspondance avec sa région via
data_pipeline/reference/academies_regions.json (voir ce fichier pour la
source et les limites : DROM/TOM exclus, hors périmètre régional du
projet).
"""
from __future__ import annotations

import datetime as dt
import json
import logging

from data_pipeline import config
from data_pipeline.db import get_duckdb_connection
from data_pipeline.ingestion.base import IngestionResult, fetch_all_opendatasoft_records

logger = logging.getLogger(__name__)

RECORDS_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"


def _academies_regions() -> dict[str, str]:
    ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "academies_regions.json").read_text(encoding="utf-8"))
    return ref["academies"]


def ingest() -> IngestionResult:
    con = get_duckdb_connection()
    academies_regions = _academies_regions()
    try:
        rows = fetch_all_opendatasoft_records(RECORDS_URL, where='population="-"', order_by="start_date")
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        logger.exception("Échec ingestion calendrier scolaire")
        con.close()
        return IngestionResult(source="calendrier_scolaire", succes=False, erreur=str(exc))

    now = dt.datetime.now(dt.timezone.utc)
    records = []
    academies_hors_perimetre = set()
    for r in rows:
        academie = r.get("location")
        code_region = academies_regions.get(academie)
        if code_region is None:
            academies_hors_perimetre.add(academie)
            continue
        records.append(
            (
                academie,
                code_region,
                r.get("zones"),
                r.get("annee_scolaire"),
                r.get("description"),
                (r.get("start_date") or "")[:10] or None,
                (r.get("end_date") or "")[:10] or None,
                now,
            )
        )

    try:
        if records:
            con.execute("DELETE FROM raw_calendrier_scolaire")  # rafraîchissement complet, cf. sentinelles.py
            con.executemany(
                """
                INSERT INTO raw_calendrier_scolaire (
                    academie, region_code_insee, zone, annee_scolaire, description,
                    date_debut, date_fin, ingere_le
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                records,
            )
        if academies_hors_perimetre:
            logger.info(
                "Calendrier scolaire : %d académie(s) hors périmètre régional ignorée(s) (%s)",
                len(academies_hors_perimetre),
                ", ".join(sorted(a for a in academies_hors_perimetre if a)),
            )
        logger.info("Calendrier scolaire : %d lignes ingérées", len(records))
        return IngestionResult(source="calendrier_scolaire", succes=len(records) > 0, lignes_ingerees=len(records))
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        logger.exception("Échec écriture DuckDB calendrier scolaire")
        return IngestionResult(source="calendrier_scolaire", succes=False, lignes_ingerees=0, erreur=str(exc))
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(ingest())
