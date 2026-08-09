"""Ingestion Réseau Sentinelles (C1) — incidence hebdomadaire grippe/IRA/gastro par région.

Source : API publique Sentiweb (Inserm / Sorbonne Université), sans clé requise.
Documentation : https://www.sentiweb.fr/?page=api

Jeux de données utilisés (grain RDD = 13 régions métropolitaines, confirmé
en explorant l'API le 2026-08-07 : geo=RDD retourne exactement les mêmes
13 codes INSEE de région que data_pipeline/reference/regions.json) :
  - inc-3-RDD  : syndrome grippal
  - inc-25-RDD : infection respiratoire aiguë (IRA)
  - inc-6-RDD  : diarrhée aiguë (gastro-entérite)
"""
from __future__ import annotations

import datetime as dt
import logging

from data_pipeline.db import get_duckdb_connection
from data_pipeline.ingestion.base import IngestionResult, http_get

logger = logging.getLogger(__name__)

DATASET_URL = "https://www.sentiweb.fr/api/v1/datasets/rest/dataset"

# indicateur Sentiweb -> libellé interne (cf. www.sentiweb.fr/api/v1/datasets/rest/indicators)
INDICATEURS = {
    3: "grippe",
    25: "ira",
    6: "gastro",
}


def ingest(span: str = "all") -> IngestionResult:
    """span: 'all' (historique complet), 'short' (10 dernières semaines) ou 'last'."""
    con = get_duckdb_connection()
    total = 0
    try:
        # Ré-ingestion = rafraîchissement complet, pas un ajout : sans ce
        # DELETE, relancer ingest() duplique chaque ligne (bug réel détecté
        # en Phase "réexécution post-Docker", cf. INCIDENTS.md).
        con.execute("DELETE FROM raw_sentinelles")
        for code, libelle in INDICATEURS.items():
            dataset_id = f"inc-{code}-RDD"
            try:
                response = http_get(DATASET_URL, params={"id": dataset_id, "span": span})
                rows = response.json().get("data", [])
            except Exception:
                logger.exception("Sentinelles : échec du téléchargement de %s, indicateur ignoré", dataset_id)
                continue

            if not rows:
                logger.warning("Sentinelles : aucune donnée pour %s", dataset_id)
                continue

            now = dt.datetime.now(dt.timezone.utc)
            records = [
                (
                    code,
                    libelle,
                    r["week"],
                    str(r["geo_insee"]),
                    r["geo_name"],
                    r.get("inc"),
                    r.get("inc_low"),
                    r.get("inc_up"),
                    r.get("inc100"),
                    r.get("inc100_low"),
                    r.get("inc100_up"),
                    now,
                )
                for r in rows
            ]
            con.executemany(
                """
                INSERT INTO raw_sentinelles (
                    indicateur_code, indicateur_libelle, semaine, region_code_insee, region_nom,
                    incidence, incidence_bas, incidence_haut,
                    incidence_100k, incidence_100k_bas, incidence_100k_haut, ingere_le
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                records,
            )
            total += len(records)
            logger.info("Sentinelles %s (%s) : %d lignes ingérées", dataset_id, libelle, len(records))

        return IngestionResult(source="sentinelles", succes=total > 0, lignes_ingerees=total)
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        logger.exception("Échec ingestion Sentinelles")
        return IngestionResult(source="sentinelles", succes=False, lignes_ingerees=total, erreur=str(exc))
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(ingest())
