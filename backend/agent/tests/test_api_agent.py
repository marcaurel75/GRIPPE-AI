"""C10 — API de l'agent (point d'intégration frontend x Brique 2) : auth,
indisponibilité du LLM, réponse de bout en bout avec un LLM factice.

Chaque test monkeypatch directement `main_module.get_agent`/`obtenir_llm`
avec un agent/LLM de test — pas besoin de réinitialiser de cache global
entre les tests, contrairement à l'ancienne version (backend/agent/agent.py
gère son propre cache process-wide, hors de portée de ces tests)."""
from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
import pytest
from fastapi.testclient import TestClient

from backend.agent import main as main_module
from backend.agent import tools as tools_module
from backend.agent.agent import build_agent
from backend.agent.tests.fake_llm import FakeLLM
from data_pipeline import config


@pytest.fixture(autouse=True)
def cle_api_de_test(monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_KEY", "cle-de-test")
    yield


@pytest.fixture()
def client():
    return TestClient(main_module.app)


def test_chat_sans_cle_api_est_rejete(client, monkeypatch):
    monkeypatch.setattr(main_module, "get_agent", lambda: build_agent(FakeLLM()))
    response = client.post("/agent/chat", json={"question": "test"})
    assert response.status_code == 422


def test_chat_sans_llm_configure_renvoie_503(client, monkeypatch):
    def _echec():
        # Simule l'échec de construction de l'agent (ex: clé API absente).
        raise RuntimeError("LLM_API_KEY manquant")

    monkeypatch.setattr(main_module, "get_agent", _echec)
    response = client.post("/agent/chat", json={"question": "test"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 503


def test_chat_reussi_avec_llm_factice_hors_perimetre(client, monkeypatch):
    llm = FakeLLM(reponses=["Cette question sort de mon périmètre."])
    monkeypatch.setattr(main_module, "get_agent", lambda: build_agent(llm))

    response = client.post("/agent/chat", json={"question": "Quelle est la capitale de la France ?"}, headers={"X-API-Key": "cle-de-test"})

    assert response.status_code == 200
    corps = response.json()
    assert corps["intention"] == "hors_perimetre_ou_clarification"
    assert corps["region_code_insee"] is None
    assert "périmètre" in corps["reponse"].lower()
    assert len(corps["routage_log"]) == 1
    assert corps["conversation_id"]  # généré automatiquement si absent de la requête


def test_chat_reussi_avec_appel_outil_derive_intention_et_region(client, monkeypatch):
    monkeypatch.setattr(tools_module.get_forecast, "func", lambda region_code_insee: {"incidence_grippe_prevue": 12.0})
    llm = FakeLLM(
        reponses=[
            [{"name": "get_forecast", "args": {"region_code_insee": "11"}}],
            "La prévision pour l'Île-de-France est de 12.",
        ]
    )
    monkeypatch.setattr(main_module, "get_agent", lambda: build_agent(llm))

    response = client.post("/agent/chat", json={"question": "Prévision en Île-de-France ?"}, headers={"X-API-Key": "cle-de-test"})

    assert response.status_code == 200
    corps = response.json()
    # Vérifie que l'intention et la région ont bien été DÉRIVÉES de l'appel
    # d'outil réellement fait par le LLM, pas devinées à l'avance.
    assert corps["intention"] == "prevision"
    assert corps["region_code_insee"] == "11"
    assert "12" in corps["reponse"]
    assert [e["noeud"] for e in corps["routage_log"]] == ["chatbot", "tools", "chatbot"]


def test_chat_reutilise_le_conversation_id_pour_garder_la_memoire(client, monkeypatch):
    """Deux appels avec le même conversation_id : le deuxième tour n'a pas
    besoin de redonner tout le contexte (mémoire via checkpointer)."""
    monkeypatch.setattr(tools_module.get_forecast, "func", lambda region_code_insee: {"incidence_grippe_prevue": 10.0})
    llm = FakeLLM(
        reponses=[
            "Pour quelle région souhaitez-vous la prévision ?",
            [{"name": "get_forecast", "args": {"region_code_insee": "53"}}],
            "La prévision pour la Bretagne est de 10.",
        ]
    )
    # Même graphe (donc même checkpointer) réutilisé pour les deux appels de
    # ce test — c'est ce que fait get_agent() en usage réel (cache
    # process-wide), simulé ici sans toucher au vrai SqliteSaver sur disque.
    graphe = build_agent(llm, checkpointer=MemorySaver())
    monkeypatch.setattr(main_module, "get_agent", lambda: graphe)

    premiere = client.post("/agent/chat", json={"question": "Quelle est la prévision ?"}, headers={"X-API-Key": "cle-de-test"}).json()
    assert "région" in premiere["reponse"].lower()

    # Réutilise le conversation_id renvoyé par le premier appel.
    deuxieme = client.post(
        "/agent/chat",
        json={"question": "Bretagne", "conversation_id": premiere["conversation_id"]},
        headers={"X-API-Key": "cle-de-test"},
    ).json()

    assert deuxieme["conversation_id"] == premiere["conversation_id"]
    assert "10" in deuxieme["reponse"]


def test_health_reflete_la_configuration_llm(client, monkeypatch):
    # LLM factice "réussi" -> health doit annoncer llm_configure=True.
    monkeypatch.setattr(main_module, "obtenir_llm", lambda: FakeLLM())
    assert client.get("/health").json()["llm_configure"] is True

    def _echec():
        raise RuntimeError("pas de clé")

    # LLM qui échoue à se construire -> health doit annoncer llm_configure=False.
    monkeypatch.setattr(main_module, "obtenir_llm", _echec)
    assert client.get("/health").json()["llm_configure"] is False
