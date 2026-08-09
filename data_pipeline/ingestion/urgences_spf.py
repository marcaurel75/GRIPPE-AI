"""Ingestion Santé Publique France — ODISSÉ (successeur de Géodes), réseaux
OSCOUR (urgences hospitalières) et SOS Médecins (C1).

Le portail Géodes redirige désormais vers https://odisse.santepubliquefrance.fr
(vérifié le 2026-08-07), qui expose une API Opendatasoft Explore v2.1 sans
clé requise. Un jeu de données existe par pathologie et par maille
géographique ; on utilise ici la maille région pour grippe/IRA/gastro,
filtrée sur la tranche d'âge globale pour rester au même grain que
l'incidence Sentinelles.
"""
from __future__ import annotations

import datetime as dt
import logging

from data_pipeline.db import get_duckdb_connection
from data_pipeline.ingestion.base import IngestionResult, fetch_all_opendatasoft_records

logger = logging.getLogger(__name__)

BASE_URL = "https://odisse.santepubliquefrance.fr/api/explore/v2.1/catalog/datasets"

# pathologie -> dataset_id (maille région), vérifiés le 2026-08-07
DATASETS = {
    "grippe": "grippe-passages-urgences-et-actes-sos-medecin_reg",
    "ira": "infections-respiratoires-aigues-ira-passages-aux-urgences-et-actes-sos-medecins-region",
    "gastro": "gastro-enterite-aigue-passages-aux-urgences-et-actes-sos-medecins-region",
}

AGE_TOUS = "Tous âges"


def ingest() -> IngestionResult:
    con = get_duckdb_connection()
    total = 0
    try:
        con.execute("DELETE FROM raw_urgences_spf")  # rafraîchissement complet, cf. sentinelles.py
        for pathologie, dataset_id in DATASETS.items():
            try:
                records_url = f"{BASE_URL}/{dataset_id}/records"
                rows = fetch_all_opendatasoft_records(
                    records_url,
                    where=f'sursaud_cl_age_gene="{AGE_TOUS}"',
                    order_by="date_complet",
                )
            except Exception:
                logger.exception("SPF ODISSÉ : échec du téléchargement de %s, pathologie ignorée", dataset_id)
                continue

            if not rows:
                logger.warning("SPF ODISSÉ : aucune donnée pour %s", dataset_id)
                continue

            now = dt.datetime.now(dt.timezone.utc)
            records = [
                (
                    pathologie,
                    r.get("semaine"),
                    r.get("date_complet"),
                    r.get("region"),
                    r.get("reglib"),
                    r.get("sursaud_cl_age_gene"),
                    r.get(f"taux_passages_{pathologie}_sau"),
                    r.get(f"taux_hospit_{pathologie}_sau"),
                    r.get(f"taux_actes_{pathologie}_sos"),
                    now,
                )
                for r in rows
            ]
            con.executemany(
                """
                INSERT INTO raw_urgences_spf (
                    pathologie, semaine, date_complet, region_code_insee, region_nom, tranche_age,
                    taux_passages_urgences, taux_hospit_urgences, taux_actes_sos_medecins, ingere_le
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                records,
            )
            total += len(records)
            logger.info("SPF ODISSÉ %s (%s) : %d lignes ingérées", dataset_id, pathologie, len(records))

        return IngestionResult(source="urgences_spf", succes=total > 0, lignes_ingerees=total)
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        logger.exception("Échec ingestion SPF ODISSÉ")
        return IngestionResult(source="urgences_spf", succes=False, lignes_ingerees=total, erreur=str(exc))
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(ingest())
