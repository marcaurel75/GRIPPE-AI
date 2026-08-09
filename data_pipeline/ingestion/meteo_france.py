"""Ingestion Météo-France — données climatologiques quotidiennes de base (C1).

Source : "Données climatologiques de base - quotidiennes", publiées par
Météo-France sur data.gouv.fr (Licence Ouverte / Etalab), sans clé requise.
https://www.data.gouv.fr/fr/datasets/donnees-climatologiques-de-base-quotidiennes/

Un fichier CSV compressé par département et par période et par groupe de
paramètres :
  - "RR-T-Vent" contient la température (on utilise TM, température
    moyenne quotidienne, °C) ;
  - "autres-parametres" contient l'humidité (UM, humidité relative moyenne
    quotidienne, %), entre autres.

Les deux fichiers sont jointés sur (NUM_POSTE, AAAAMMJJ). Le département
20 (Corse, ancien découpage) sert de source unique pour les départements
2A/2B (la Corse a été scindée après la définition de ce jeu de données
météo, qui a conservé l'ancien code).

Par défaut, seule la période la plus récente ("latest-2025-2026") est
ingérée pour rester dans un temps d'exécution raisonnable. Le paramètre
`periodes` permet d'étendre à l'historique complet
(["avant-1949", "previous-1950-2024", "latest-2025-2026"]) pour constituer
le corpus d'entraînement du modèle en Phase 2.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import logging

import pandas as pd

from data_pipeline import config
from data_pipeline.db import get_duckdb_connection
from data_pipeline.ingestion.base import IngestionResult, http_get

logger = logging.getLogger(__name__)

BASE_URL = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT"

# Le fichier météo pour la Corse utilise l'ancien code département "20"
# (avant scission en 2A/2B) — cf. inventaire des ressources du jeu de
# données data.gouv, vérifié le 2026-08-07.
CODE_FICHIER_OVERRIDE = {"2A": "20", "2B": "20"}


def _departements_regions() -> list[dict]:
    ref = json.loads((config.REPO_ROOT / "data_pipeline" / "reference" / "departements_regions.json").read_text(encoding="utf-8"))
    return ref["departements"]


def _download_csv(dept_code_fichier: str, periode: str, groupe: str) -> pd.DataFrame | None:
    url = f"{BASE_URL}/Q_{dept_code_fichier}_{periode}_{groupe}.csv.gz"
    try:
        response = http_get(url, accept="application/gzip")
        with gzip.GzipFile(fileobj=io.BytesIO(response.content)) as gz:
            return pd.read_csv(gz, sep=";", low_memory=False)
    except Exception:
        logger.warning("Météo-France : échec du téléchargement de %s", url)
        return None


def ingest(periodes: list[str] | None = None, departements: list[str] | None = None) -> IngestionResult:
    """`departements` : sous-ensemble optionnel de codes INSEE à ingérer
    (ex : ["75", "13"]). Sert à limiter le volume pour une exécution rapide
    (CI, cf. .github/workflows/model-ci.yml) ; par défaut, les 96
    départements métropolitains sont traités."""
    periodes = periodes or ["latest-2025-2026"]
    con = get_duckdb_connection()
    total = 0
    departements_traites = 0
    departements_en_echec: list[str] = []
    try:
        deps = _departements_regions()
        if departements:
            deps = [d for d in deps if d["code_insee"] in set(departements)]

        # Rafraîchissement complet, mais borné aux départements réellement
        # traités par cet appel (cf. sentinelles.py pour le principe général) :
        # un DELETE non borné effacerait les autres départements déjà ingérés
        # lors d'un appel précédent avec un périmètre différent (ex : CI en
        # sous-ensemble après un backfill complet).
        codes_a_purger = [d["code_insee"] for d in deps]
        if codes_a_purger:
            placeholders = ",".join(["?"] * len(codes_a_purger))
            con.execute(f"DELETE FROM raw_meteo WHERE departement_code IN ({placeholders})", codes_a_purger)

        # dédoublonne les codes de fichier à télécharger (2A/2B -> un seul fichier "20")
        codes_fichier_par_region: dict[str, list[dict]] = {}
        for d in deps:
            code_fichier = CODE_FICHIER_OVERRIDE.get(d["code_insee"], d["code_insee"])
            codes_fichier_par_region.setdefault(code_fichier, []).append(d)

        now = dt.datetime.now(dt.timezone.utc)
        for code_fichier, deps_associes in codes_fichier_par_region.items():
            for periode in periodes:
                df_temp = _download_csv(code_fichier, periode, "RR-T-Vent")
                df_hum = _download_csv(code_fichier, periode, "autres-parametres")
                if df_temp is None:
                    departements_en_echec.append(f"{code_fichier}/{periode}")
                    continue

                df_temp = df_temp[["NUM_POSTE", "AAAAMMJJ", "TM"]]
                if df_hum is not None and "UM" in df_hum.columns:
                    df = df_temp.merge(df_hum[["NUM_POSTE", "AAAAMMJJ", "UM"]], on=["NUM_POSTE", "AAAAMMJJ"], how="left")
                else:
                    df = df_temp.copy()
                    df["UM"] = None

                df["AAAAMMJJ"] = pd.to_datetime(df["AAAAMMJJ"], format="%Y%m%d", errors="coerce").dt.date
                df = df.dropna(subset=["AAAAMMJJ"])

                for dept in deps_associes:
                    records = [
                        (
                            dept["code_insee"],
                            dept["code_region"],
                            str(row.NUM_POSTE),
                            row.AAAAMMJJ,
                            None if pd.isna(row.TM) else float(row.TM),
                            None if pd.isna(row.UM) else float(row.UM),
                            now,
                        )
                        for row in df.itertuples(index=False)
                    ]
                    con.executemany(
                        """
                        INSERT INTO raw_meteo (
                            departement_code, region_code_insee, num_poste, date,
                            temperature_moyenne, humidite_moyenne, ingere_le
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        records,
                    )
                    total += len(records)
                departements_traites += len(deps_associes)
                logger.info("Météo-France : %s (%s) -> %d station-jours", code_fichier, periode, len(df))

        succes = total > 0
        erreur = f"{len(departements_en_echec)} fichier(s) département en échec : {departements_en_echec}" if departements_en_echec else None
        return IngestionResult(source="meteo_france", succes=succes, lignes_ingerees=total, erreur=erreur)
    except Exception as exc:  # noqa: BLE001 - tolérance aux pannes voulue (C1)
        logger.exception("Échec ingestion Météo-France")
        return IngestionResult(source="meteo_france", succes=False, lignes_ingerees=total, erreur=str(exc))
    finally:
        con.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(ingest())
