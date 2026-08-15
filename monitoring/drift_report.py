"""Monitoring du modèle (C11) : rapport de dérive de données (data drift) et
suivi RMSE/MAPE via Evidently, comparant une période de référence (ex :
fenêtre d'entraînement) à une période courante (ex : fenêtre de test, ou un
scénario opérationnel — voir monitoring/scenario_derive_episode_atypique.py,
Phase 5, pour un épisode d'épidémie précoce).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
# Evidently : bibliothèque de monitoring ML — DataDriftPreset détecte les
# écarts statistiques entre deux jeux de données, RegressionPreset évalue la
# performance d'un modèle de régression.
from evidently.metric_preset import DataDriftPreset, RegressionPreset
from evidently.report import Report

from model.model import CIBLE, COLONNES_FEATURES, calculer_metriques

logger = logging.getLogger(__name__)

# Dossier où sont écrits les rapports générés (HTML + résumé JSON).
RAPPORTS_DIR = Path(__file__).resolve().parent / "rapports"


def _preparer_pour_evidently(df: pd.DataFrame, modele) -> pd.DataFrame:
    # Evidently attend un DataFrame avec les features, une colonne "target"
    # (valeur réelle) et une colonne "prediction" (valeur prédite par le modèle).
    donnees = df[COLONNES_FEATURES].copy()
    donnees["target"] = df[CIBLE]
    donnees["prediction"] = modele.predict(df[COLONNES_FEATURES])
    return donnees


def generer_rapport(reference: pd.DataFrame, courant: pd.DataFrame, modele, nom_rapport: str) -> dict:
    """Génère un rapport HTML Evidently (drift + performance de régression)
    et un résumé JSON exploitable (alerting, tableau de bord)."""
    ref_prepare = _preparer_pour_evidently(reference, modele)
    cur_prepare = _preparer_pour_evidently(courant, modele)

    # Construit et exécute le rapport Evidently (comparaison référence vs courant).
    rapport = Report(metrics=[DataDriftPreset(), RegressionPreset()])
    rapport.run(reference_data=ref_prepare, current_data=cur_prepare)

    RAPPORTS_DIR.mkdir(parents=True, exist_ok=True)
    chemin_html = RAPPORTS_DIR / f"{nom_rapport}.html"
    # Rapport HTML complet et interactif, consultable dans un navigateur.
    rapport.save_html(str(chemin_html))

    resultat = rapport.as_dict()
    # Recalcule aussi nos propres métriques (cohérence avec model/model.py,
    # utilisées ailleurs dans le projet).
    metriques = calculer_metriques(cur_prepare["target"], cur_prepare["prediction"])

    # Résumé JSON compact, plus facile à exploiter par une alerte/dashboard
    # que le JSON complet (très verbeux) d'Evidently.
    resume = {
        "nom_rapport": nom_rapport,
        "chemin_html": str(chemin_html),
        "n_reference": len(reference),
        "n_courant": len(courant),
        "rmse_courant": metriques["rmse"],
        "mae_courant": metriques["mae"],
        "mape_pct_courant": metriques["mape_pct"],
    }
    # Extrait la métrique de dérive globale du rapport Evidently (structure
    # imbriquée par défaut) pour l'exposer directement dans le résumé.
    for metric in resultat.get("metrics", []):
        if metric.get("metric") == "DatasetDriftMetric":
            r = metric["result"]
            resume["part_features_en_derive"] = r.get("drift_share")
            resume["nb_features_en_derive"] = r.get("number_of_drifted_columns")
            resume["dataset_drift_detecte"] = r.get("dataset_drift")

    (RAPPORTS_DIR / f"{nom_rapport}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Rapport de monitoring '%s' généré : %s", nom_rapport, resume)
    return resume


if __name__ == "__main__":
    import joblib

    from model import model as registry
    from model.model import split_temporel, table_apprentissage_complete

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Utilise la version en production, ou à défaut la dernière version
    # entraînée (utile en dev avant qu'une version ait passé le gate).
    version = registry.version_production() or (registry.lister_versions()[-1]["version"] if registry.lister_versions() else None)
    if version is None:
        raise SystemExit("Aucune version de modèle entraînée — lancer `python -m model.model` d'abord.")

    modele = joblib.load(registry.chemin_modele(version))
    table = table_apprentissage_complete()
    # Réutilise le même split temporel que l'entraînement : référence = train, courant = test.
    reference, courant = split_temporel(table, proportion_test=0.2)
    resume = generer_rapport(reference, courant, modele, nom_rapport=f"reference_vs_test_{version}")
    print(json.dumps(resume, ensure_ascii=False, indent=2))
