"""Modèle de prévision ÉpiScope, fichier unique : feature engineering,
métriques d'évaluation, registre de versions et entraînement (C9 support,
C12, C13).

Feature engineering — Point de vigilance anti-fuite (data leakage) : au
moment de la prévision (nous sommes en semaine S, on veut prévoir S+1), on
ne connaît PAS encore la météo ni l'incidence de S+1 — seules les valeurs de
S et avant sont utilisables comme features de dynamique récente / météo. En
revanche, le calendrier scolaire de S+1 EST déjà connu à l'avance (calendrier
publié plusieurs mois avant) : `part_academies_en_vacances` de la semaine
CIBLE peut donc légitimement être une feature, contrairement à l'incidence
ou la météo de cette même semaine.

Métriques — le MAPE (Mean Absolute Percentage Error) est indéfini quand la
valeur réelle vaut 0 (incidence nulle certaines semaines creuses). Ces lignes
sont exclues du calcul du MAPE (mais pas du RMSE/MAE) — leur nombre est
toujours rapporté pour rester transparent sur la couverture réelle de la
métrique.

Registre — chaque entraînement produit une version horodatée, versionnée sur
disque (artefact + métadonnées), indexée dans `registry.json`. Pas de
registre cloud (MLflow, etc.) pour ce projet à déploiement local — un
registre fichier suffit et reste inspectable/versionné comme le reste du
repo (les artefacts eux-mêmes sont gitignorés, seul le code qui les produit
est versionné par git).

Entraînement — split temporel STRICT (jamais aléatoire — cf.
docs/architecture.md §2), XGBoost, versionné dans le registre local
ci-dessus. Règle de promotion en production (gate de non-régression,
C12/C13) : une nouvelle version n'est promue que si (a) elle bat la base de
référence naïve (persistance) sur le jeu de test, et (b) elle ne dégrade pas
de plus de 5% le RMSE de test de la version actuellement en production (s'il
en existe une). Une version qui échoue à ces critères est tout de même
enregistrée (traçabilité) mais reste hors production.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
# subprocess : appel à `git rev-parse` pour tracer le commit source de chaque
# version entraînée (traçabilité, cf. metadata dans entrainer()).
import subprocess
from pathlib import Path

# joblib : sérialisation du modèle XGBoost entraîné sur disque.
import joblib
# numpy : calculs vectorisés pour les métriques (RMSE, MAE, MAPE).
import numpy as np
import pandas as pd
# XGBRegressor : implémentation scikit-learn-compatible de XGBoost, utilisée
# comme modèle de prévision.
from xgboost import XGBRegressor

from data_pipeline.aggregation.weekly_regional import build_indicateur_hebdo

logger = logging.getLogger(__name__)


# --- Registre local de modèles (C13) ---

# Dossier où chaque version entraînée écrit son artefact (model.joblib) et
# ses métadonnées (metadata.json).
ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
# Fichier JSON qui indexe toutes les versions connues + laquelle est en production.
REGISTRY_PATH = ARTIFACTS_DIR / "registry.json"


def _lire_registre() -> dict:
    # Registre absent (premier entraînement) : structure vide par défaut.
    if not REGISTRY_PATH.exists():
        return {"versions": [], "production": None}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _ecrire_registre(registre: dict) -> None:
    # S'assure que le dossier artifacts/ existe avant d'écrire dedans.
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registre, ensure_ascii=False, indent=2), encoding="utf-8")


def enregistrer_version(version: str, metadata: dict, promouvoir_en_production: bool) -> None:
    registre = _lire_registre()
    # Retire une éventuelle entrée existante pour cette version (ré-entraînement
    # avec le même identifiant), avant de rajouter la version à jour.
    registre["versions"] = [v for v in registre["versions"] if v["version"] != version]
    registre["versions"].append({"version": version, **metadata})
    # Garde les versions triées par identifiant (qui est un horodatage,
    # donc l'ordre alphabétique = l'ordre chronologique).
    registre["versions"].sort(key=lambda v: v["version"])
    if promouvoir_en_production:
        registre["production"] = version
    _ecrire_registre(registre)


def version_production() -> str | None:
    # Identifiant de la version actuellement en production, ou None si aucune
    # version n'a jamais passé le gate de non-régression.
    return _lire_registre().get("production")


def chemin_modele(version: str) -> Path:
    # Chemin du fichier .joblib contenant le modèle entraîné pour cette version.
    return ARTIFACTS_DIR / version / "model.joblib"


def metadata_version(version: str) -> dict | None:
    # Recherche linéaire de la version demandée dans le registre (petit
    # nombre de versions attendu, pas besoin d'index).
    for v in _lire_registre()["versions"]:
        if v["version"] == version:
            return v
    return None


def lister_versions() -> list[dict]:
    return _lire_registre()["versions"]


# --- Métriques d'évaluation (C12) ---


def rmse(y_true: pd.Series, y_pred: pd.Series) -> float:
    # Racine carrée de la moyenne des carrés des erreurs — pénalise
    # davantage les grosses erreurs que le MAE.
    return float(np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def mae(y_true: pd.Series, y_pred: pd.Series) -> float:
    # Moyenne des erreurs absolues — plus facile à interpréter (même unité
    # que la cible) que le RMSE.
    return float(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred))))


def mape(y_true: pd.Series, y_pred: pd.Series) -> tuple[float, int]:
    """Retourne (MAPE en %, nombre de lignes exclues car y_true == 0)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    # Masque des lignes exploitables (valeur réelle non nulle, sinon
    # l'erreur relative serait une division par zéro).
    mask = y_true != 0
    exclues = int((~mask).sum())
    if mask.sum() == 0:
        # Toutes les lignes sont à 0 : le MAPE n'est pas calculable.
        return float("nan"), exclues
    # Moyenne des |erreur| / |valeur réelle|, en pourcentage, sur les lignes exploitables.
    valeur = float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100)
    return valeur, exclues


def predictions_baseline_persistance(df: pd.DataFrame) -> pd.Series:
    """Base de référence naïve : prévoir S+1 = valeur observée en S. Un
    modèle entraîné qui ne bat pas cette base de référence n'apporte aucune
    valeur ajoutée (cf. test de non-régression, model/tests/test_train_thresholds.py)."""
    # La "prévision" naïve est simplement la valeur de la semaine courante.
    return df["incidence_grippe_S"]


def calculer_metriques(y_true: pd.Series, y_pred: pd.Series) -> dict:
    # Calcule les 3 métriques d'un coup et les rassemble dans un seul dict,
    # prêt à être sérialisé dans les métadonnées d'une version.
    valeur_mape, exclues_mape = mape(y_true, y_pred)
    return {
        "rmse": rmse(y_true, y_pred),
        "mae": mae(y_true, y_pred),
        "mape_pct": valeur_mape,
        "mape_lignes_exclues_cible_nulle": exclues_mape,
        "n": len(y_true),
    }


# --- Feature engineering (Phase 2) ---

# Nom de la colonne cible : l'incidence grippe de la semaine SUIVANTE (S+1),
# celle que le modèle doit apprendre à prévoir.
CIBLE = "incidence_grippe_S_plus_1"

# Liste des colonnes utilisées comme entrées du modèle (dans cet ordre à
# l'entraînement comme à l'inférence).
COLONNES_FEATURES = [
    "incidence_grippe_S",
    "incidence_grippe_S_moins_1",
    "incidence_grippe_S_moins_2",
    "incidence_grippe_S_moins_3",
    "incidence_grippe_moyenne_mobile_4",
    "incidence_ira_S",
    "incidence_gastro_S",
    "temperature_moyenne_S",
    "humidite_moyenne_S",
    "part_academies_en_vacances_S_plus_1",
    "numero_semaine_iso_S_plus_1",
]

# Colonnes qui identifient une ligne de façon unique (région + semaine).
COLONNES_CLE = ["region_code_insee", "annee", "numero_semaine_iso"]


def build_feature_table(indicateur_hebdo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une ligne par (région, semaine S) avec la cible S+1 et les features
    dérivées. Contient des NaN (semaines sans historique suffisant, ou en
    fin de série sans semaine suivante) — voir `table_apprentissage_complete`
    pour la version filtrée utilisée à l'entraînement."""
    # Réutilise l'agrégat fourni si présent (ex: un sous-ensemble pour
    # l'inférence), sinon recalcule l'agrégat complet depuis DuckDB.
    df = indicateur_hebdo if indicateur_hebdo is not None else build_indicateur_hebdo()
    if df.empty:
        return pd.DataFrame(columns=[*COLONNES_CLE, CIBLE, *COLONNES_FEATURES])

    # Tri chronologique indispensable avant de calculer des décalages (shift).
    df = df.sort_values([*COLONNES_CLE]).reset_index(drop=True)

    # Les décalages temporels (shift) doivent être calculés région par
    # région : la semaine précédente d'une région ne doit jamais être une
    # ligne d'une autre région.
    groupes = []
    for _, g in df.groupby("region_code_insee", sort=False):
        g = g.reset_index(drop=True).copy()
        # Valeur de la semaine courante (S).
        g["incidence_grippe_S"] = g["incidence_grippe_sentinelles"]
        # Valeurs des 1, 2, 3 semaines précédentes (dynamique récente).
        g["incidence_grippe_S_moins_1"] = g["incidence_grippe_sentinelles"].shift(1)
        g["incidence_grippe_S_moins_2"] = g["incidence_grippe_sentinelles"].shift(2)
        g["incidence_grippe_S_moins_3"] = g["incidence_grippe_sentinelles"].shift(3)
        # Moyenne mobile sur les 4 dernières semaines (lisse le bruit).
        g["incidence_grippe_moyenne_mobile_4"] = g["incidence_grippe_sentinelles"].rolling(4).mean()
        g["incidence_ira_S"] = g["incidence_ira_sentinelles"]
        g["incidence_gastro_S"] = g["incidence_gastro_sentinelles"]
        g["temperature_moyenne_S"] = g["temperature_moyenne"]
        g["humidite_moyenne_S"] = g["humidite_moyenne"]

        # Cible : incidence de la semaine SUIVANTE (shift(-1), décalage vers
        # le futur) — c'est ce que le modèle doit apprendre à prévoir.
        g[CIBLE] = g["incidence_grippe_sentinelles"].shift(-1)
        # Calendrier scolaire de la semaine CIBLE : légitime car connu à
        # l'avance (voir docstring du module).
        g["part_academies_en_vacances_S_plus_1"] = g["part_academies_en_vacances"].shift(-1)
        g["numero_semaine_iso_S_plus_1"] = g["numero_semaine_iso"].shift(-1)

        groupes.append(g[[*COLONNES_CLE, CIBLE, *COLONNES_FEATURES]])

    # Recolle tous les groupes région par région en une seule table.
    return pd.concat(groupes, ignore_index=True)


def table_apprentissage_complete(indicateur_hebdo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Table sans valeur manquante sur la cible ni les features — c'est celle
    utilisée pour l'entraînement (voir model/tests/test_data_quality.py)."""
    table = build_feature_table(indicateur_hebdo)
    # Retire toute ligne où la cible ou une feature est manquante (début/fin
    # de série, historique insuffisant pour les lags).
    table = table.dropna(subset=[CIBLE, *COLONNES_FEATURES]).reset_index(drop=True)
    if not table.empty:
        # Après le dropna, plus de NaN possible sur cette colonne : on peut
        # revenir à un entier propre (float pendant les calculs de shift à
        # cause des NaN intermédiaires).
        table["numero_semaine_iso_S_plus_1"] = table["numero_semaine_iso_S_plus_1"].astype(int)
    return table


def semaine_suivante(annee: int, numero_semaine_iso: int) -> tuple[int, int]:
    # Premier jour (lundi) de la semaine donnée, + 7 jours = premier jour de
    # la semaine suivante, dont on relit l'année/numéro ISO (gère les
    # changements d'année correctement).
    debut = dt.date.fromisocalendar(annee, numero_semaine_iso, 1)
    suivante = debut + dt.timedelta(weeks=1)
    iso = suivante.isocalendar()
    return iso.year, iso.week


def construire_vecteur_inference(historique_region: pd.DataFrame, part_academies_en_vacances_cible: float | None) -> pd.Series:
    """À partir de l'historique récent (>= 4 semaines, ordre chronologique
    croissant) d'UNE région, construit le vecteur de features pour prévoir
    la semaine suivant la dernière semaine disponible (utilisé par
    backend/api_predict, C9).

    `part_academies_en_vacances_cible` doit être fourni séparément (calendrier
    de la semaine cible, connu à l'avance — voir
    data_pipeline.aggregation.weekly_regional.calendrier_part_academies_en_vacances),
    car `indicateur_hebdo` ne contient pas encore de ligne pour une semaine
    future : c'est la seule feature de ce vecteur qui n'est pas dérivée
    directement de l'historique.
    """
    # 4 semaines minimum requises pour calculer la moyenne mobile sur 4 semaines.
    if len(historique_region) < 4:
        raise ValueError(f"Historique insuffisant pour construire les features (4 semaines minimum, {len(historique_region)} fournie(s)).")

    # Réutilise exactement la même logique de calcul de features que
    # l'entraînement (cohérence garantie entre train et inférence).
    table = build_feature_table(historique_region)
    # Dernière ligne = la semaine la plus récente disponible (= S).
    derniere = table.iloc[-1].copy()
    annee_cible, semaine_cible = semaine_suivante(int(derniere["annee"]), int(derniere["numero_semaine_iso"]))
    # Complète les deux informations qui concernent la semaine CIBLE (S+1),
    # non calculables depuis l'historique seul.
    derniere["numero_semaine_iso_S_plus_1"] = semaine_cible
    derniere["part_academies_en_vacances_S_plus_1"] = part_academies_en_vacances_cible
    derniere["annee_cible"] = annee_cible
    derniere["numero_semaine_iso_cible"] = semaine_cible
    return derniere


# --- Entraînement (C9 support, C13) ---

TOLERANCE_NON_REGRESSION = 1.05  # la nouvelle version ne doit pas dépasser 105% du RMSE de la version en prod


def split_temporel(df: pd.DataFrame, proportion_test: float = 0.2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split STRICTEMENT temporel : les semaines les plus récentes vont au
    test, jamais un tirage aléatoire (cf. justification dans
    docs/architecture.md — un split aléatoire laisserait fuiter des semaines
    futures dans l'entraînement)."""
    # Liste des semaines uniques, triées chronologiquement.
    semaines = df[["annee", "numero_semaine_iso"]].drop_duplicates().sort_values(["annee", "numero_semaine_iso"])
    # Nombre de semaines à réserver au test (au moins 1).
    n_test = max(1, round(len(semaines) * proportion_test))
    # Les N dernières semaines (les plus récentes) forment l'ensemble de test.
    semaines_test = set(map(tuple, semaines.tail(n_test).values.tolist()))

    # Marque chaque ligne du DataFrame complet comme test ou non, selon sa semaine.
    est_test = df.apply(lambda r: (r["annee"], r["numero_semaine_iso"]) in semaines_test, axis=1)
    return df[~est_test].reset_index(drop=True), df[est_test].reset_index(drop=True)


def _git_commit_actuel() -> str | None:
    try:
        # Hash court du commit git courant, pour tracer avec quelle version
        # du code cette version du modèle a été produite.
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        # Pas de repo git disponible (ex: dans un conteneur sans .git) :
        # l'information est simplement absente, pas bloquant.
        return None


def entrainer(df: pd.DataFrame | None = None, proportion_test: float = 0.2) -> dict:
    # Recalcule la table d'apprentissage si aucune n'est fournie (permet de
    # passer des données synthétiques dans les tests).
    df = df if df is not None else table_apprentissage_complete()
    if len(df) < 20:
        raise ValueError(f"Trop peu de lignes pour entraîner ({len(df)}) — voir data_pipeline/ingestion (backfill météo).")

    train, test = split_temporel(df, proportion_test)
    if train.empty or test.empty:
        raise ValueError("Split temporel vide (train ou test) — vérifier le volume de données disponible.")

    # Sépare features (X) et cible (y) pour les deux ensembles.
    X_train, y_train = train[COLONNES_FEATURES], train[CIBLE]
    X_test, y_test = test[COLONNES_FEATURES], test[CIBLE]

    # Modèle de gradient boosting sur arbres, hyperparamètres fixés
    # (random_state=42 pour la reproductibilité).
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

    # Métriques sur train (vérifie que le modèle a bien appris), sur test
    # (performance réelle attendue), et sur la baseline naïve (référence).
    metriques_train = calculer_metriques(y_train, modele.predict(X_train))
    metriques_test = calculer_metriques(y_test, modele.predict(X_test))
    metriques_baseline_test = calculer_metriques(y_test, predictions_baseline_persistance(test))

    # Identifiant de version = horodatage UTC (croissant, lisible, unique).
    version = "v" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    dossier = ARTIFACTS_DIR / version
    dossier.mkdir(parents=True, exist_ok=True)
    # Sauvegarde le modèle entraîné sur disque (artefact réutilisable pour l'inférence).
    joblib.dump(modele, dossier / "model.joblib")

    # Gate de non-régression (C12/C13) : deux conditions à remplir pour être
    # promu en production.
    bat_la_baseline = metriques_test["rmse"] < metriques_baseline_test["rmse"]
    version_actuelle_prod = version_production()
    rmse_prod = None
    if version_actuelle_prod:
        meta_prod = metadata_version(version_actuelle_prod)
        rmse_prod = meta_prod["metriques_test"]["rmse"] if meta_prod else None
    # Aucune version en prod encore = condition automatiquement remplie ;
    # sinon, le RMSE de test ne doit pas dépasser 105% de celui en prod.
    ne_regresse_pas = rmse_prod is None or metriques_test["rmse"] <= rmse_prod * TOLERANCE_NON_REGRESSION
    promouvoir = bat_la_baseline and ne_regresse_pas

    # Métadonnées complètes de cette version, écrites à côté de l'artefact
    # ET indexées dans le registre — traçabilité totale (code, données,
    # métriques, décision de promotion).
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
    enregistrer_version(version, metadata, promouvoir_en_production=promouvoir)

    logger.info("Version %s entraînée : test RMSE=%.2f MAPE=%.1f%% (baseline RMSE=%.2f) — promue=%s",
                version, metriques_test["rmse"], metriques_test["mape_pct"], metriques_baseline_test["rmse"], promouvoir)
    return metadata


if __name__ == "__main__":
    # Point d'entrée CLI : `python -m model.model` entraîne une nouvelle version.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    meta = entrainer()
    print(json.dumps(meta, ensure_ascii=False, indent=2))
