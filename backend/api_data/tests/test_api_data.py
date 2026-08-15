"""C5 — API du jeu de données : authentification par clé API et pagination."""
from __future__ import annotations


def test_health_ne_necessite_pas_dauthentification(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"statut": "ok"}


def test_indicateurs_sans_cle_api_est_rejete(client, jeu_de_donnees):
    response = client.get("/data/indicateurs")
    assert response.status_code == 422  # en-tête X-API-Key requis, absent ici


def test_indicateurs_avec_mauvaise_cle_api_est_rejete(client, jeu_de_donnees):
    response = client.get("/data/indicateurs", headers={"X-API-Key": "mauvaise-cle"})
    assert response.status_code == 401


def test_indicateurs_avec_bonne_cle_api_est_accepte(client, jeu_de_donnees):
    response = client.get("/data/indicateurs", headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 200


def test_pagination_decoupe_correctement_les_resultats(client, jeu_de_donnees):
    headers = {"X-API-Key": "cle-de-test"}

    # Page 1 de taille 2 sur 3 résultats -> 2 résultats, total=3.
    page1 = client.get("/data/indicateurs", params={"page": 1, "page_size": 2}, headers=headers).json()
    assert page1["total"] == 3
    assert len(page1["resultats"]) == 2
    assert page1["page"] == 1

    # Page 2 -> le résultat restant (1 sur 3).
    page2 = client.get("/data/indicateurs", params={"page": 2, "page_size": 2}, headers=headers).json()
    assert len(page2["resultats"]) == 1

    # Les deux pages ne doivent jamais se recouvrir.
    semaines_page1 = {r["numero_semaine_iso"] for r in page1["resultats"]}
    semaines_page2 = {r["numero_semaine_iso"] for r in page2["resultats"]}
    assert semaines_page1.isdisjoint(semaines_page2)


def test_filtre_par_region(client, jeu_de_donnees):
    headers = {"X-API-Key": "cle-de-test"}
    response = client.get("/data/indicateurs", params={"region": "75"}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert all(r["region_code_insee"] == "75" for r in body["resultats"])

    # Une région absente du jeu de test doit renvoyer zéro résultat, pas une erreur.
    response_absente = client.get("/data/indicateurs", params={"region": "99"}, headers=headers)
    assert response_absente.json()["total"] == 0


def test_regions_retourne_le_referentiel(client, jeu_de_donnees):
    response = client.get("/data/regions", headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 200
    assert response.json() == [{"code_insee": "75", "nom": "Nouvelle-Aquitaine"}]
