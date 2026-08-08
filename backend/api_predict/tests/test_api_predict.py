"""C9 — API /predict : auth, garde-fous (région inconnue, historique
insuffisant, pas de modèle en production), et prévision réussie."""
from __future__ import annotations

from sqlalchemy import select

from data_pipeline.models import Prevision


def test_predict_sans_cle_api_est_rejete(client, region_avec_historique, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "75"})
    assert response.status_code == 422


def test_predict_mauvaise_cle_api_est_rejete(client, region_avec_historique, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "mauvaise-cle"})
    assert response.status_code == 401


def test_predict_sans_modele_en_production(client, region_avec_historique, registre_temporaire):
    """Registre temporaire vide (isolé du vrai registre local, qui peut déjà
    contenir un modèle promu sur ce poste de développement)."""
    response = client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 503


def test_predict_region_inconnue(client, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "00"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 404


def test_predict_historique_insuffisant(client, region_avec_historique_insuffisant, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "93"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 422


def test_predict_reussi(client, session_factory, region_avec_historique, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 200

    corps = response.json()
    assert corps["region_code_insee"] == "75"
    assert corps["version_modele"] == modele_en_production
    assert corps["intervalle_confiance_bas"] <= corps["incidence_grippe_prevue"] <= corps["intervalle_confiance_haut"]
    # la semaine cible doit suivre immédiatement la dernière semaine connue (2026-S05)
    assert (corps["annee_cible"], corps["numero_semaine_iso_cible"]) == (2026, 6)

    with session_factory() as session:
        previsions = session.scalars(select(Prevision)).all()
        assert len(previsions) == 1
        assert previsions[0].version_modele == modele_en_production


def test_predict_est_idempotent_en_base(client, session_factory, region_avec_historique, modele_en_production):
    """Deux appels successifs ne doivent pas dupliquer la ligne Prevision
    (contrainte d'unicité région+semaine+version, mise à jour et non insérée)."""
    client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "cle-de-test"})
    client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "cle-de-test"})

    with session_factory() as session:
        previsions = session.scalars(select(Prevision)).all()
        assert len(previsions) == 1
