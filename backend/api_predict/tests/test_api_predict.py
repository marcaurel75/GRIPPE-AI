"""C9 — API /predict : auth, garde-fous (région inconnue, historique
insuffisant, pas de modèle en production), et prévision réussie."""
from __future__ import annotations

from sqlalchemy import select

from data_pipeline.database import Prevision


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


def test_predict_ignore_la_semaine_la_plus_recente_si_incomplete(client, region_avec_semaine_incomplete_en_fin, modele_en_production):
    """Régression : le Réseau Sentinelles publie avec un délai, donc la
    toute dernière semaine ISO connue peut n'avoir que météo/urgences
    (pas encore l'incidence). La prévision doit cibler S+1 par rapport à
    la dernière semaine COMPLÈTE, pas la semaine incomplète (cf. INCIDENTS.md)."""
    response = client.post("/predict", json={"region_code_insee": "76"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 200

    corps = response.json()
    # dernière semaine complète = 2026-S05 (index 3) -> cible = 2026-S06,
    # pas 2026-S07 (qui suivrait la semaine incomplète 2026-S06)
    assert (corps["annee_cible"], corps["numero_semaine_iso_cible"]) == (2026, 6)


def test_predict_reussi(client, session_factory, region_avec_historique, modele_en_production):
    response = client.post("/predict", json={"region_code_insee": "75"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 200

    corps = response.json()
    assert corps["region_code_insee"] == "75"
    assert corps["version_modele"] == modele_en_production
    # La prédiction doit toujours se situer dans son propre intervalle de confiance.
    assert corps["intervalle_confiance_bas"] <= corps["incidence_grippe_prevue"] <= corps["intervalle_confiance_haut"]
    # la semaine cible doit suivre immédiatement la dernière semaine connue (2026-S05)
    assert (corps["annee_cible"], corps["numero_semaine_iso_cible"]) == (2026, 6)

    # Vérifie aussi l'effet de bord attendu : la prévision est bien
    # persistée en base, pas seulement renvoyée dans la réponse HTTP.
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
