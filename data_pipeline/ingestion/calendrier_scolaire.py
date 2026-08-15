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
from data_pipeline.database import RawCalendrierScolaire, duckdb_session
from data_pipeline.ingestion.base import IngestionResult, fetch_all_opendatasoft_records

logger = logging.getLogger(__name__)

RECORDS_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"


def _academies_regions() -> dict[str, str]:
    # Référentiel académie -> code région, versionné dans le repo.
    ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "academies_regions.json").read_text(encoding="utf-8"))
    return ref["academies"]


def ingest() -> IngestionResult:
    academies_regions = _academies_regions()
    try:
        # Ne garde que les périodes applicables à "toute la population"
        # (exclut les entrées spécifiques enseignants), triées par date de début.
        rows = fetch_all_opendatasoft_records(RECORDS_URL, where='population="-"', order_by="start_date")
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        # Échec du téléchargement : aucune ligne n'a encore été construite,
        # on retourne directement un résultat en échec.
        logger.exception("Échec ingestion calendrier scolaire")
        return IngestionResult(source="calendrier_scolaire", succes=False, erreur=str(exc))

    now = dt.datetime.now(dt.timezone.utc)
    records = []
    # Académies rencontrées dans la source mais absentes du référentiel
    # (DROM/TOM notamment) — journalisées mais pas insérées.
    academies_hors_perimetre = set()
    for r in rows:
        academie = r.get("location")
        code_region = academies_regions.get(academie)
        if code_region is None:
            academies_hors_perimetre.add(academie)
            continue
        records.append(
            {
                "academie": academie,
                "region_code_insee": code_region,
                "zone": r.get("zones"),
                "annee_scolaire": r.get("annee_scolaire"),
                "description": r.get("description"),
                # Les dates source sont des horodatages ISO complets : on ne
                # garde que la partie date (10 premiers caractères, AAAA-MM-JJ).
                "date_debut": (r.get("start_date") or "")[:10] or None,
                "date_fin": (r.get("end_date") or "")[:10] or None,
                "ingere_le": now,
            }
        )

    try:
        with duckdb_session() as session:
            if records:
                session.query(RawCalendrierScolaire).delete()  # rafraîchissement complet, cf. sentinelles.py
                session.bulk_insert_mappings(RawCalendrierScolaire, records)
            session.commit()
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(ingest())
