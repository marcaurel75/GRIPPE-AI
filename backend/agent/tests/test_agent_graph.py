"""C8 — boucle agent/outils LangGraph (`chatbot` <-> `tools`,
`langgraph.prebuilt.ToolNode`/`tools_condition`) : le LLM (factice) décide
lui-même quels outils appeler, avec quels arguments, et quand répondre ;
ces tests vérifient la MÉCANIQUE de la boucle (exécution des outils, journal
de routage, résilience aux erreurs) — pas la qualité de compréhension d'un
vrai LLM, qui ne peut être testée qu'avec une clé API réelle (voir
backend/agent/agent.py, non couvert par ces tests).

`reponse_finale()`/`routage_log()` relisent l'historique de messages APRÈS
l'invocation du graphe (qui ne porte plus que `MessagesState` standard,
comme `chatbot_node`/`tool_node` eux-mêmes) — voir backend/agent/agent.py."""
from __future__ import annotations

from langchain_core.messages import HumanMessage

from backend.agent import tools as tools_module
from backend.agent.agent import build_agent, reponse_finale, routage_log
from backend.agent.tests.fake_llm import FakeLLM


def _etat_initial(question: str) -> dict:
    # État MessagesState de départ : un seul message humain, comme au tout
    # premier tour d'une conversation.
    return {"messages": [HumanMessage(question)]}


def test_question_hors_perimetre_ne_declenche_aucun_outil():
    """Le LLM lui-même choisit de ne rien appeler et de refuser — Python ne
    pré-classe rien et ne fournit aucun texte de refus tout fait."""
    llm = FakeLLM(reponses=["Cette question sort de mon périmètre : je ne réponds qu'aux questions sur la grippe."])
    resultat = build_agent(llm).invoke(_etat_initial("Quelle est la capitale de la France ?"))

    assert "périmètre" in reponse_finale(resultat["messages"]).lower()
    assert len(llm.appels) == 1  # un seul tour : le LLM a répondu directement
    assert [e["noeud"] for e in routage_log(resultat["messages"])] == ["chatbot"]


def test_le_llm_appelle_get_incidence_avec_la_region_de_son_choix(monkeypatch):
    appels = []

    def _get_incidence(region_code_insee, page_size=4):
        # Remplace l'appel HTTP réel de l'outil par une fonction qui note
        # juste ce qu'elle a reçu et renvoie une réponse factice.
        appels.append(region_code_insee)
        return {"resultats": [{"incidence_grippe_sentinelles": 42.0}]}

    # Patch la fonction sous-jacente de l'outil LangChain (`.func`), pas
    # l'outil décoré lui-même — c'est cette fonction que ToolNode exécute réellement.
    monkeypatch.setattr(tools_module.get_incidence, "func", _get_incidence)
    llm = FakeLLM(
        reponses=[
            [{"name": "get_incidence", "args": {"region_code_insee": "53"}}],
            "L'incidence observée en Bretagne est de 42 pour 100 000 habitants.",
        ]
    )

    resultat = build_agent(llm).invoke(_etat_initial("Incidence de la grippe en Bretagne ?"))

    # Vérifie que le LLM a bien choisi lui-même la bonne région (53 = Bretagne).
    assert appels == ["53"]
    assert "42" in reponse_finale(resultat["messages"])


def test_le_llm_peut_appeler_plusieurs_outils_dans_le_meme_tour(monkeypatch):
    """Un LLM à appel d'outils natif peut demander données ET conseils en un
    seul tour — impossible à exprimer proprement avec l'ancienne taxonomie
    d'intentions fixe (cf. historique dans docs/demo-agent-c8.md)."""
    appels_incidence, appels_conseil = [], []

    def _get_incidence(region_code_insee, page_size=4):
        appels_incidence.append(region_code_insee)
        return {"resultats": []}

    def _search_advice(requete, k=3):
        appels_conseil.append(requete)
        return "[Source 1 : vaccination — Qui (ameli.fr)]\n..."

    monkeypatch.setattr(tools_module.get_incidence, "func", _get_incidence)
    monkeypatch.setattr(tools_module.search_advice, "func", _search_advice)

    # Un seul élément de `reponses` contenant DEUX appels d'outils : simule
    # un LLM qui demande les deux outils en une seule fois.
    llm = FakeLLM(
        reponses=[
            [
                {"name": "get_incidence", "args": {"region_code_insee": "75"}},
                {"name": "search_advice", "args": {"requete": "vaccination grippe"}},
            ],
            "Voici les chiffres et les conseils de vaccination.",
        ]
    )
    resultat = build_agent(llm).invoke(_etat_initial("Incidence en Nouvelle-Aquitaine et conseils de vaccination ?"))

    assert appels_incidence == ["75"]
    assert appels_conseil == ["vaccination grippe"]
    assert reponse_finale(resultat["messages"]) == "Voici les chiffres et les conseils de vaccination."


def test_region_invalide_renvoie_une_erreur_structurelle_au_llm():
    """La validation vit dans l'outil lui-même (pas dans un routeur Python en
    amont) : un code région hors liste lève une erreur que `ToolNode`
    convertit en `ToolMessage` d'erreur, que le LLM reçoit et peut exploiter
    pour reformuler sa réponse."""
    llm = FakeLLM(
        reponses=[
            [{"name": "get_incidence", "args": {"region_code_insee": "99"}}],
            "Je ne connais pas ce code région, pouvez-vous préciser ?",
        ]
    )
    resultat = build_agent(llm).invoke(_etat_initial("Incidence dans le 99 ?"))

    # L'avant-dernier message est le résultat de l'outil (erreur), le
    # dernier étant la réponse finale du LLM après avoir vu cette erreur.
    message_outil = resultat["messages"][-2]
    assert message_outil.status == "error"
    assert "inconnu" in message_outil.content.lower()
    erreurs = [e for e in routage_log(resultat["messages"]) if "echec" in e["decision"]]
    assert erreurs
    assert reponse_finale(resultat["messages"]) == "Je ne connais pas ce code région, pouvez-vous préciser ?"


def test_outil_en_echec_reseau_ne_fait_pas_planter_le_graphe(monkeypatch):
    def _get_incidence_cassee(region_code_insee, page_size=4):
        # Simule une panne réelle (API /data indisponible) côté outil.
        raise ConnectionError("API /data indisponible (simulé)")

    monkeypatch.setattr(tools_module.get_incidence, "func", _get_incidence_cassee)
    llm = FakeLLM(
        reponses=[
            [{"name": "get_incidence", "args": {"region_code_insee": "75"}}],
            "Je n'ai pas pu récupérer les données, le service semble indisponible.",
        ]
    )

    resultat = build_agent(llm).invoke(_etat_initial("Incidence en Nouvelle-Aquitaine ?"))

    # Le graphe termine normalement (pas d'exception qui remonte jusqu'ici)
    # et l'échec est bien journalisé.
    erreurs = [e for e in routage_log(resultat["messages"]) if "echec" in e["decision"]]
    assert erreurs, "l'échec de l'outil doit être journalisé"
    assert "indisponible" in reponse_finale(resultat["messages"]).lower()


def test_journal_de_routage_trace_chaque_tour(monkeypatch):
    monkeypatch.setattr(tools_module.get_incidence, "func", lambda region_code_insee, page_size=4: {"resultats": []})
    llm = FakeLLM(reponses=[[{"name": "get_incidence", "args": {"region_code_insee": "75"}}], "Réponse."])

    resultat = build_agent(llm).invoke(_etat_initial("Incidence en Nouvelle-Aquitaine ?"))

    # Le cycle attendu : LLM décide d'appeler un outil, l'outil s'exécute,
    # le LLM reformule sa réponse finale.
    noeuds_traverses = [etape["noeud"] for etape in routage_log(resultat["messages"])]
    assert noeuds_traverses == ["chatbot", "tools", "chatbot"]


def test_memoire_multi_tours_avec_checkpointer(monkeypatch):
    """Avec un checkpointer et un thread_id stable, l'agent garde le
    contexte d'un tour à l'autre — utile pour la boucle de clarification
    (l'utilisateur répond juste la région, sans redonner tout le contexte).
    `routage_log()` ne décrit que CE tour (pas le premier), grâce à
    `_messages_du_tour_courant`."""
    from langgraph.checkpoint.memory import MemorySaver

    monkeypatch.setattr(tools_module.get_forecast, "func", lambda region_code_insee: {"incidence_grippe_prevue": 10.0})
    # Trois réponses successives : d'abord une clarification (pas d'outil),
    # puis un appel d'outil (une fois la région précisée), puis la réponse finale.
    llm = FakeLLM(
        reponses=[
            "Pour quelle région souhaitez-vous la prévision ?",
            [{"name": "get_forecast", "args": {"region_code_insee": "53"}}],
            "La prévision pour la Bretagne est de 10.",
        ]
    )
    # MemorySaver : checkpointer en mémoire (équivalent de test au vrai
    # SqliteSaver utilisé en production).
    graphe = build_agent(llm, checkpointer=MemorySaver())
    configuration = {"configurable": {"thread_id": "conversation-test"}}

    premier_tour = graphe.invoke({"messages": [HumanMessage("Quelle est la prévision ?")]}, config=configuration)
    assert "région" in reponse_finale(premier_tour["messages"]).lower()

    # Deuxième appel, même thread_id : le graphe reprend l'historique
    # persisté par le checkpointer.
    deuxieme_tour = graphe.invoke({"messages": [HumanMessage("Bretagne")]}, config=configuration)

    # Le deuxième appel LLM a bien reçu tout l'historique (question initiale
    # + clarification + réponse "Bretagne"), pas juste le dernier message.
    assert len(llm.appels[1]) >= 3
    assert "10" in reponse_finale(deuxieme_tour["messages"])
    # Le journal de ce tour ne parle que du deuxième échange (get_forecast),
    # pas du premier (clarification) déjà terminé.
    assert [e["noeud"] for e in routage_log(deuxieme_tour["messages"])] == ["chatbot", "tools", "chatbot"]
