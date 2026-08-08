"""C8 — routage de l'agent LangGraph : classification, clarification,
appel des outils, garde-fou hors périmètre, journal de routage.

Utilise un LLM factice (fake_llm.py) : ces tests vérifient la MÉCANIQUE du
graphe (routage, appels d'outils, structure de l'état), pas la qualité de
compréhension d'un vrai LLM — qui ne peut être testée qu'avec une clé API
réelle (voir backend/agent/agent.py, non couvert par ces tests)."""
from __future__ import annotations

import json

import pytest

from backend.agent import graph as graph_module
from backend.agent.graph import construire_graphe
from backend.agent.tests.fake_llm import FakeLLM


def _classification(intention, region=None, clarification=False, message=None):
    return json.dumps(
        {
            "intention": intention,
            "region_code_insee": region,
            "clarification_necessaire": clarification,
            "message_clarification": message,
        }
    )


def test_hors_perimetre_ne_cherche_ni_donnees_ni_conseil(monkeypatch):
    appels_incidence = []
    monkeypatch.setattr(graph_module, "get_incidence", lambda region: appels_incidence.append(region))
    llm = FakeLLM(reponses=[_classification("hors_perimetre")])
    resultat = construire_graphe(llm).invoke({"question": "Quelle est la capitale de la France ?", "routage_log": []})

    assert resultat["intention"] == "hors_perimetre"
    assert "périmètre" in resultat["reponse"].lower()
    assert appels_incidence == []
    # generate_answer ne doit PAS appeler le LLM pour le refus hors périmètre
    assert len(llm.appels) == 1  # seul classify_intent a consommé le LLM


def test_demande_de_donnees_sans_region_declenche_une_clarification():
    llm = FakeLLM(reponses=[_classification("donnees", region=None)])
    resultat = construire_graphe(llm).invoke({"question": "Quelle est l'incidence de la grippe ?", "routage_log": []})

    assert resultat["clarification_necessaire"] is True
    assert resultat["reponse"] == resultat["message_clarification"]
    assert resultat.get("donnees_incidence") is None


def test_demande_de_donnees_avec_region_appelle_get_incidence(monkeypatch):
    appels = []

    def _get_incidence(region):
        appels.append(region)
        return {"resultats": [{"incidence_grippe_sentinelles": 42.0}]}

    monkeypatch.setattr(graph_module, "get_incidence", _get_incidence)
    llm = FakeLLM(reponses=[_classification("donnees", region="53"), "Voici les chiffres pour la Bretagne."])

    resultat = construire_graphe(llm).invoke({"question": "Incidence de la grippe en Bretagne ?", "routage_log": []})

    assert appels == ["53"]
    assert resultat["donnees_incidence"] is not None
    assert resultat["reponse"] == "Voici les chiffres pour la Bretagne."


def test_demande_de_prevision_appelle_get_forecast_pas_get_incidence(monkeypatch):
    appels_forecast, appels_incidence = [], []
    monkeypatch.setattr(graph_module, "get_forecast", lambda region: appels_forecast.append(region) or {"incidence_grippe_prevue": 10.0})
    monkeypatch.setattr(graph_module, "get_incidence", lambda region: appels_incidence.append(region))

    llm = FakeLLM(reponses=[_classification("prevision", region="11"), "Voici la prévision."])
    construire_graphe(llm).invoke({"question": "Quelle prévision pour l'Île-de-France ?", "routage_log": []})

    assert appels_forecast == ["11"]
    assert appels_incidence == []


def test_demande_de_conseil_appelle_le_rag_reel(monkeypatch):
    """Le corpus RAG (fiches SPF/Ameli réelles) est utilisé tel quel — pas de
    mock : c'est une donnée statique du repo, aucun appel réseau."""
    llm = FakeLLM(reponses=[_classification("conseil"), "Voici des conseils."])
    resultat = construire_graphe(llm).invoke({"question": "Comment se faire vacciner contre la grippe ?", "routage_log": []})

    assert resultat["sections_conseil"], "le RAG doit retourner au moins une section pertinente"
    assert any("vaccin" in s["texte"].lower() for s in resultat["sections_conseil"])


def test_reponse_json_invalide_du_llm_replie_sur_hors_perimetre():
    llm = FakeLLM(reponses=["ceci n'est pas du JSON"])
    resultat = construire_graphe(llm).invoke({"question": "???", "routage_log": []})
    assert resultat["intention"] == "hors_perimetre"


def test_reponse_json_entouree_de_balises_markdown_est_quand_meme_parsee():
    """Régression : Claude entoure parfois sa réponse de balises ```json — un
    vrai bug rencontré lors du premier appel réel à l'API (cf. INCIDENTS.md)."""
    reponse_avec_balises = '```json\n{"intention": "conseil", "region_code_insee": null, "clarification_necessaire": false, "message_clarification": null}\n```'
    llm = FakeLLM(reponses=[reponse_avec_balises, "Voici des conseils."])
    resultat = construire_graphe(llm).invoke({"question": "Comment se faire vacciner ?", "routage_log": []})
    assert resultat["intention"] == "conseil"


def test_region_hors_perimetre_geographique_est_ignoree():
    """Un code région halluciné/hors liste (ex: DROM non couvert par le
    projet, ou valeur farfelue) ne doit pas être utilisé tel quel — traité
    comme une région absente (clarification)."""
    llm = FakeLLM(reponses=[_classification("donnees", region="99")])
    resultat = construire_graphe(llm).invoke({"question": "Incidence dans le 99 ?", "routage_log": []})
    assert resultat["region_code_insee"] is None
    assert resultat["clarification_necessaire"] is True


def test_journal_de_routage_trace_chaque_etape(monkeypatch):
    monkeypatch.setattr(graph_module, "get_incidence", lambda region: {"resultats": []})
    llm = FakeLLM(reponses=[_classification("donnees", region="75"), "Réponse."])

    resultat = construire_graphe(llm).invoke({"question": "Incidence en Nouvelle-Aquitaine ?", "routage_log": []})

    noeuds_traverses = [etape["noeud"] for etape in resultat["routage_log"]]
    assert noeuds_traverses == ["classify_intent", "fetch_data", "retrieve_advice", "generate_answer"]


def test_outil_en_echec_ne_fait_pas_planter_le_graphe(monkeypatch):
    def _get_incidence_cassee(region):
        raise ConnectionError("API /data indisponible (simulé)")

    monkeypatch.setattr(graph_module, "get_incidence", _get_incidence_cassee)
    llm = FakeLLM(reponses=[_classification("donnees", region="75"), "Je n'ai pas pu récupérer les données."])

    resultat = construire_graphe(llm).invoke({"question": "Incidence en Nouvelle-Aquitaine ?", "routage_log": []})

    assert resultat["donnees_incidence"] is None
    erreurs = [e for e in resultat["routage_log"] if "echec" in e["decision"]]
    assert erreurs, "l'échec de l'outil doit être journalisé"
