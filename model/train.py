"""Entraînement du modèle de prévision (C9 support, C13) : split temporel
STRICT (jamais aléatoire — cf. docs/architecture.md §2), XGBoost, versionné
dans le registre local (model/registry.py).

Règle de promotion en production (gate de non-régression, C12/C13) : une
nouvelle version n'est promue que si (a) elle bat la base de référence
naïve (persistance) sur le jeu de test, et (b) elle ne dégrade pas de plus
de 5% le RMSE de test de la version actuellement en production (s'il en
existe une). Une version qui échoue à ces critères est tout de même
enregistrée (traçabilité) mais reste hors production.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import subprocess

import joblib
import pandas as pd
from xgboost import XGBRegressor

from model import registry
from model.evaluate import calculer_metriques, predictions_baseline_persistance
from model.features import CIBLE, COLONNES_FEATURES, table_apprentissage_complete

logger = logging.getLogger(__name__)

TOLERANCE_NON_REGRESSION = 1.05  # la nouvelle version ne doit pas dépasser 105% du RMSE de la version en prod


def split_temporel(df: pd.DataFrame, proportion_test: float = 0.2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split STRICTEMENT temporel : les semaines les plus récentes vont au
    test, jamais un tirage aléatoire (cf. justification dans
    docs/architecture.md — un split aléatoire laisserait fuiter des semaines
    futures dans l'entraînement)."""
    semaines = df[["annee", "numero_semaine_iso"]].drop_duplicates().sort_values(["annee", "numero_semaine_iso"])
    n_test = max(1, round(len(semaines) * proportion_test))
    semaines_test = set(map(tuple, semaines.tail(n_test).values.tolist()))

    est_test = df.apply(lambda r: (r["annee"], r["numero_semaine_iso"]) in semaines_test, axis=1)
    return df[~est_test].reset_index(drop=True), df[est_test].reset_index(drop=True)


def _git_commit_actuel() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def entrainer(df: pd.DataFrame | None = None, proportion_test: float = 0.2) -> dict:
    df = df if df is not None else table_apprentissage_complete()
    if len(df) < 20:
        raise ValueError(f"Trop peu de lignes pour entraîner ({len(df)}) — voir data_pipeline/ingestion (backfill météo).")

    train, test = split_temporel(df, proportion_test)
    if train.empty or test.empty:
        raise ValueError("Split temporel vide (train ou test) — vérifier le volume de données disponible.")

    X_train, y_train = train[COLONNES_FEATURES], train[CIBLE]
    X_test, y_test = test[COLONNES_FEATURES], test[CIBLE]

    modele = XGBRegressor(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=-1,
    )
    modele.fit(X_train, y_train)

    metriques_train = calculer_metriques(y_train, modele.predict(X_train))
    metriques_test = calculer_metriques(y_test, modele.predict(X_test))
    metriques_baseline_test = calculer_metriques(y_test, predictions_baseline_persistance(test))

    version = "v" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    dossier = registry.ARTIFACTS_DIR / version
    dossier.mkdir(parents=True, exist_ok=True)
    joblib.dump(modele, dossier / "model.joblib")

    bat_la_baseline = metriques_test["rmse"] < metriques_baseline_test["rmse"]
    version_actuelle_prod = registry.version_production()
    rmse_prod = None
    if version_actuelle_prod:
        meta_prod = registry.metadata_version(version_actuelle_prod)
        rmse_prod = meta_prod["metriques_test"]["rmse"] if meta_prod else None
    ne_regresse_pas = rmse_prod is None or metriques_test["rmse"] <= rmse_prod * TOLERANCE_NON_REGRESSION
    promouvoir = bat_la_baseline and ne_regresse_pas

    metadata = {
        "version": version,
        "cree_le": dt.datetime.now(dt.timezone.utc).isoformat(),
        "git_commit": _git_commit_actuel(),
        "cible": CIBLE,
        "features": COLONNES_FEATURES,
        "n_train": len(train),
        "n_test": len(test),
        "periode_train": [train[["annee", "numero_semaine_iso"]].min().to_dict(), train[["annee", "numero_semaine_iso"]].max().to_dict()],
        "periode_test": [test[["annee", "numero_semaine_iso"]].min().to_dict(), test[["annee", "numero_semaine_iso"]].max().to_dict()],
        "metriques_train": metriques_train,
        "metriques_test": metriques_test,
        "metriques_baseline_persistance_test": metriques_baseline_test,
        "bat_la_baseline": bat_la_baseline,
        "ne_regresse_pas_vs_production": ne_regresse_pas,
        "promu_en_production": promouvoir,
    }
    (dossier / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    registry.enregistrer_version(version, metadata, promouvoir_en_production=promouvoir)

    logger.info("Version %s entraînée : test RMSE=%.2f MAPE=%.1f%% (baseline RMSE=%.2f) — promue=%s",
                version, metriques_test["rmse"], metriques_test["mape_pct"], metriques_baseline_test["rmse"], promouvoir)
    return metadata


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    meta = entrainer()
    print(json.dumps(meta, ensure_ascii=False, indent=2))
