"""C10 — API de l'agent (point d'intégration frontend x Brique 2) : auth,
indisponibilité du LLM, réponse de bout en bout avec un LLM factice."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.agent import main as main_module
from backend.agent.tests.fake_llm import FakeLLM
from data_pipeline import config


@pytest.fixture(autouse=True)
def reinitialiser_cache_llm():
    main_module._llm = None
    yield
    main_module._llm = None


@pytest.fixture(autouse=True)
def cle_api_de_test(monkeypatch):
    monkeypatch.setattr(config, "API_SECRET_KEY", "cle-de-test")
    yield


@pytest.fixture()
def client():
    return TestClient(main_module.app)


def test_chat_sans_cle_api_est_rejete(client, monkeypatch):
    monkeypatch.setattr(main_module, "construire_llm", lambda: FakeLLM())
    response = client.post("/agent/chat", json={"question": "test"})
    assert response.status_code == 422


def test_chat_sans_llm_configure_renvoie_503(client, monkeypatch):
    def _echec():
        raise RuntimeError("LLM_API_KEY manquant")

    monkeypatch.setattr(main_module, "construire_llm", _echec)
    response = client.post("/agent/chat", json={"question": "test"}, headers={"X-API-Key": "cle-de-test"})
    assert response.status_code == 503


def test_chat_reussi_avec_llm_factice(client, monkeypatch):
    classification = json.dumps(
        {"intention": "hors_perimetre", "region_code_insee": None, "clarification_necessaire": False, "message_clarification": None}
    )
    monkeypatch.setattr(main_module, "construire_llm", lambda: FakeLLM(reponses=[classification]))

    response = client.post("/agent/chat", json={"question": "Quelle est la capitale de la France ?"}, headers={"X-API-Key": "cle-de-test"})

    assert response.status_code == 200
    corps = response.json()
    assert corps["intention"] == "hors_perimetre"
    assert "périmètre" in corps["reponse"].lower()
    assert len(corps["routage_log"]) >= 1


def test_health_reflete_la_configuration_llm(client, monkeypatch):
    monkeypatch.setattr(main_module, "construire_llm", lambda: FakeLLM())
    assert client.get("/health").json()["llm_configure"] is True

    main_module._llm = None

    def _echec():
        raise RuntimeError("pas de clé")

    monkeypatch.setattr(main_module, "construire_llm", _echec)
    assert client.get("/health").json()["llm_configure"] is False
