"""Scénario de dérive (C11, Phase 5) : épidémie précoce et atypique.

Simule un épisode où l'incidence grippale atteint un niveau de pic hivernal
plusieurs semaines plus tôt que d'habitude (dès la semaine 40, mi-octobre,
au lieu de janvier). Construction : on reprend des lignes RÉELLES de pic
hivernal (décile haut de la cible) et on ne modifie QUE leur étiquette
temporelle (semaine ISO) pour simuler ce décalage calendaire — les valeurs
d'incidence/météo restent celles réellement observées, seule leur position
dans l'année change. C'est un scénario de test explicite et documenté pour
exercer le monitoring, pas une donnée réelle observée présentée comme telle.

Objectif : vérifier que le monitoring (Evidently, C11) détecte la dérive
(le calendrier scolaire ne place pas de vacances de Noël en octobre, la
saisonnalité météo diffère) et que le modèle — qui n'a jamais appris ce cas
de figure — dégrade visiblement ses performances sur ce scénario.
"""
from __future__ import annotations

import json
import logging

import joblib
import pandas as pd

from model import model as registry
from model.model import CIBLE, table_apprentissage_complete
from monitoring.drift_report import generer_rapport

logger = logging.getLogger(__name__)

SEMAINE_OCTOBRE_PRECOCE = 40  # mi-octobre, ~2 mois avant le pic hivernal habituel


def construire_scenario_epidemie_precoce(df: pd.DataFrame, quantile_pic: float = 0.9) -> pd.DataFrame:
    """Sélectionne les lignes de pic hivernal réel (cible dans le décile
    haut) et décale leur position calendaire à l'automne."""
    # Seuil du décile haut de la cible (les 10% de valeurs les plus fortes = pics hivernaux réels).
    seuil = df[CIBLE].quantile(quantile_pic)
    pic = df[df[CIBLE] >= seuil].copy()
    if pic.empty:
        raise ValueError("Aucune ligne de pic hivernal trouvée pour construire le scénario.")

    # Déplace artificiellement ces lignes de pic vers la semaine 40
    # (octobre) — seule l'étiquette temporelle change, pas les valeurs
    # d'incidence/météo elles-mêmes.
    pic["numero_semaine_iso"] = SEMAINE_OCTOBRE_PRECOCE
    pic["numero_semaine_iso_S_plus_1"] = SEMAINE_OCTOBRE_PRECOCE + 1
    # En octobre, les vacances de la Toussaint ne couvrent qu'une partie de
    # l'automne : on force une valeur basse, réaliste hors période de
    # vacances, plutôt que de conserver la valeur d'hiver d'origine.
    pic["part_academies_en_vacances_S_plus_1"] = 0.0
    return pic


def executer(version: str | None = None) -> dict:
    # Version explicite si fournie, sinon celle en production, sinon la
    # dernière entraînée.
    version = version or registry.version_production()
    if version is None and registry.lister_versions():
        version = registry.lister_versions()[-1]["version"]
    if version is None:
        raise SystemExit("Aucune version de modèle entraînée — lancer `python -m model.model` d'abord.")

    modele = joblib.load(registry.chemin_modele(version))
    # Référence = toutes les données réelles ; courant = le scénario simulé
    # construit à partir d'un sous-ensemble de ces mêmes données.
    reference = table_apprentissage_complete()
    courant = construire_scenario_epidemie_precoce(reference)

    resume = generer_rapport(reference, courant, modele, nom_rapport=f"episode_atypique_{version}")
    resume["scenario"] = "epidemie_precoce_octobre"
    resume["n_lignes_scenario"] = len(courant)
    return resume


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    resultat = executer()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
