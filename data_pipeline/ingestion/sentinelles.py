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

# RawSentinelles : modèle ORM de la table DuckDB cible. duckdb_session() :
# ouvre une Session SQLAlchemy sur DuckDB (voir data_pipeline/database.py).
from data_pipeline.database import RawSentinelles, duckdb_session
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
    # Compteur cumulatif de lignes réellement insérées, toutes sources
    # confondues (renvoyé dans IngestionResult).
    total = 0
    try:
        # Une seule session/transaction pour tout l'appel : soit tout est
        # écrit (commit en fin de bloc), soit rien ne l'est (rollback
        # implicite si une exception remonte avant le commit).
        with duckdb_session() as session:
            # Ré-ingestion = rafraîchissement complet, pas un ajout : sans ce
            # DELETE, relancer ingest() duplique chaque ligne (bug réel détecté
            # en Phase "réexécution post-Docker", cf. INCIDENTS.md).
            session.query(RawSentinelles).delete()
            # Un appel API par indicateur (grippe, ira, gastro).
            for code, libelle in INDICATEURS.items():
                dataset_id = f"inc-{code}-RDD"
                try:
                    response = http_get(DATASET_URL, params={"id": dataset_id, "span": span})
                    rows = response.json().get("data", [])
                except Exception:
                    # Un indicateur qui échoue n'empêche pas les autres
                    # (tolérance aux pannes, cf. ingestion/base.py).
                    logger.exception("Sentinelles : échec du téléchargement de %s, indicateur ignoré", dataset_id)
                    continue

                if not rows:
                    logger.warning("Sentinelles : aucune donnée pour %s", dataset_id)
                    continue

                # Horodatage d'ingestion commun à toutes les lignes de cet appel.
                now = dt.datetime.now(dt.timezone.utc)
                # Transforme chaque enregistrement JSON de l'API en dict prêt
                # pour l'insertion ORM (clés = noms de colonnes du modèle).
                records = [
                    {
                        "indicateur_code": code,
                        "indicateur_libelle": libelle,
                        "semaine": r["week"],
                        "region_code_insee": str(r["geo_insee"]),
                        "region_nom": r["geo_name"],
                        "incidence": r.get("inc"),
                        "incidence_bas": r.get("inc_low"),
                        "incidence_haut": r.get("inc_up"),
                        "incidence_100k": r.get("inc100"),
                        "incidence_100k_bas": r.get("inc100_low"),
                        "incidence_100k_haut": r.get("inc100_up"),
                        "ingere_le": now,
                    }
                    for r in rows
                ]
                # Insertion en masse (une seule requête SQL pour tout `records`,
                # plus efficace que des `session.add()` un par un).
                session.bulk_insert_mappings(RawSentinelles, records)
                total += len(records)
                logger.info("Sentinelles %s (%s) : %d lignes ingérées", dataset_id, libelle, len(records))

            # Valide réellement en base tout ce qui a été fait ci-dessus
            # (le DELETE et tous les bulk_insert_mappings).
            session.commit()

        return IngestionResult(source="sentinelles", succes=total > 0, lignes_ingerees=total)
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        # Filet de sécurité ultime : toute erreur inattendue (réseau, DB...)
        # devient un IngestionResult en échec plutôt qu'un crash du process.
        logger.exception("Échec ingestion Sentinelles")
        return IngestionResult(source="sentinelles", succes=False, lignes_ingerees=total, erreur=str(exc))


if __name__ == "__main__":
    # Point d'entrée CLI : `python -m data_pipeline.ingestion.sentinelles`.
    logging.basicConfig(level=logging.INFO)
    print(ingest())
