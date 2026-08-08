"""C12 — split temporel strict, seuils de performance (MAPE/RMSE vs base de
référence) et gate de non-régression du registre (C13)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from model import registry, train
from model.features import CIBLE, COLONNES_FEATURES, COLONNES_CLE


def _table_synthetique(n: int, apprenable: bool, graine: int = 0) -> pd.DataFrame:
    """Table synthétique respectant le schéma attendu par `entrainer()`.

    Le signal sous-jacent est une sinusoïde bruitée : `incidence_S` (valeur
    courante, utilisée aussi par la base de référence "persistance") est en
    retard de phase d'un pas sur la cible réelle `cible` — la persistance a
    donc une erreur structurelle non nulle.

    `apprenable=True` : une feature (`temperature_moyenne_S`, réutilisée ici
    comme porteuse du signal) contient la vraie phase de la semaine cible —
    un modèle qui l'exploite doit nettement battre la persistance, à l'image
    du calendrier scolaire réel (connu à l'avance) dans le vrai pipeline.
    `apprenable=False` : toutes les features sont du bruit indépendant de la
    cible, le modèle ne peut donc pas faire mieux qu'une constante."""
    rng = np.random.default_rng(graine)
    t = np.arange(n)
    incidence_s = 50 + 20 * np.sin(t / 5) + rng.normal(0, 1, n)
    phase_cible = 50 + 20 * np.sin((t + 1) / 5)  # composante déterministe de la cible, connue à l'avance
    cible = phase_cible + rng.normal(0, 1, n)

    df = pd.DataFrame({c: 0.0 for c in COLONNES_FEATURES}, index=range(n))
    df["incidence_grippe_S"] = incidence_s
    df["temperature_moyenne_S"] = phase_cible if apprenable else rng.normal(0, 1, n)
    df["numero_semaine_iso_S_plus_1"] = (t + 1) % 52 + 1
    df["region_code_insee"] = "75"
    df["annee"] = 2024
    df["numero_semaine_iso"] = np.arange(1, n + 1)
    df[CIBLE] = cible

    if not apprenable:
        for c in COLONNES_FEATURES:
            df[c] = rng.normal(0, 1, n)

    return df.reset_index(drop=True)


def test_split_temporel_est_strictement_chronologique():
    df = _table_synthetique(50, apprenable=True)
    train_set, test_set = train.split_temporel(df, proportion_test=0.2)

    assert train_set["numero_semaine_iso"].max() < test_set["numero_semaine_iso"].min()
    assert len(train_set) + len(test_set) == len(df)


def test_split_temporel_nest_pas_un_tirage_aleatoire():
    """Deux appels successifs doivent produire EXACTEMENT le même split
    (contrairement à un train_test_split aléatoire sans graine fixe)."""
    df = _table_synthetique(50, apprenable=True)
    train1, test1 = train.split_temporel(df, proportion_test=0.3)
    train2, test2 = train.split_temporel(df, proportion_test=0.3)

    assert train1["numero_semaine_iso"].tolist() == train2["numero_semaine_iso"].tolist()
    assert test1["numero_semaine_iso"].tolist() == test2["numero_semaine_iso"].tolist()


@pytest.fixture()
def registre_temporaire(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(registry, "REGISTRY_PATH", tmp_path / "registry.json")
    yield


def test_modele_apprenable_bat_la_baseline_et_est_promu(registre_temporaire):
    df = _table_synthetique(200, apprenable=True)
    metadata = train.entrainer(df, proportion_test=0.2)

    assert metadata["bat_la_baseline"] is True
    assert metadata["promu_en_production"] is True
    assert registry.version_production() == metadata["version"]


def test_gate_refuse_une_version_qui_regresse(registre_temporaire):
    bonne = _table_synthetique(200, apprenable=True, graine=1)
    meta_bonne = train.entrainer(bonne, proportion_test=0.2)
    assert meta_bonne["promu_en_production"] is True
    version_en_prod = registry.version_production()

    mauvaise = _table_synthetique(200, apprenable=False, graine=2)
    meta_mauvaise = train.entrainer(mauvaise, proportion_test=0.2)

    assert meta_mauvaise["promu_en_production"] is False
    # la production reste sur la bonne version, la mauvaise est enregistrée mais pas déployée
    assert registry.version_production() == version_en_prod
    assert meta_mauvaise["version"] in [v["version"] for v in registry.lister_versions()]


def test_entrainement_leve_une_erreur_si_pas_assez_de_donnees(registre_temporaire):
    df = _table_synthetique(5, apprenable=True)
    with pytest.raises(ValueError):
        train.entrainer(df)
