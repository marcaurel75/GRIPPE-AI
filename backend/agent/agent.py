"""Agent ÉpiScope (C8) — agent à appel d'outils natif, fichier unique.

`build_agent(llm, checkpointer=...)` construit un seul cycle LangGraph :
nœud `chatbot` (le LLM, outils liés via tool-calling natif) <-> nœud
`tools` (`langgraph.prebuilt.ToolNode`, exécute les appels demandés). Le LLM
décide LUI-MÊME, à chaque tour, s'il doit appeler un outil (et lequel, avec
quels arguments) ou répondre directement — il n'y a pas de classification
d'intention ni de routage écrits en Python pour décider à sa place. L'état
du graphe est `MessagesState` standard, sans champ supplémentaire : `chatbot`
et `tools` ne font rien d'autre que ce que fait un agent à appel d'outils
LangGraph classique. `reponse_finale()`/`routage_log()` ci-dessous relisent
l'historique de messages APRÈS coup pour en tirer le texte de réponse et le
journal de traçabilité (C8) attendus par l'API (backend/agent/main.py) —
l'agent a déjà agi avant que ces fonctions ne soient appelées, elles ne font
qu'observer ce qui s'est passé.

`llm`/`checkpointer` restent des paramètres de `build_agent` (plutôt que
construits à l'intérieur) : c'est ce qui permet de tester toute la
mécanique de la boucle avec un LLM factice et sans toucher au vrai fichier
SQLite (voir backend/agent/tests/), indépendamment de la disponibilité
d'une clé API réelle. Le checkpointer (`SqliteSaver` en usage réel, cf.
`get_agent` ci-dessous) est optionnel : sans lui, chaque appel à `invoke()`
est indépendant ; avec lui et un `thread_id` stable, l'agent garde la
mémoire d'une conversation multi-tours — utile en particulier pour la
boucle de clarification (l'utilisateur répond juste « Bretagne » au tour
suivant, sans redonner tout le contexte).

`get_agent()` met en cache (`_AGENT_CACHE`, une fois par process) l'agent
réellement compilé — utilisé aussi bien par le CLI ci-dessous que par l'API
(backend/agent/main.py), pour n'avoir qu'un seul endroit qui décide comment
construire l'agent réel. Nécessite LLM_API_KEY dans .env (voir
backend/agent/config.py et docs/choix-llm.md, C7).
"""
from __future__ import annotations

# sqlite3 : connexion brute utilisée pour ouvrir le fichier de checkpoints
# (SqliteSaver a besoin d'une connexion déjà ouverte, pas juste d'un chemin).
import sqlite3
# uuid : génère un identifiant de conversation par défaut si l'appelant n'en fournit pas.
import uuid
from pathlib import Path

# Types de messages LangChain : message humain, message IA (réponse du LLM,
# éventuellement avec des appels d'outils), message système (prompt), message
# outil (résultat d'un appel d'outil renvoyé au LLM).
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
# SqliteSaver : persiste l'état de la conversation (les messages) dans un
# fichier SQLite, pour que la mémoire survive à un redémarrage du conteneur.
from langgraph.checkpoint.sqlite import SqliteSaver
# START : nœud d'entrée du graphe. MessagesState : état standard LangGraph
# (une simple liste de messages). StateGraph : construit le graphe d'états.
from langgraph.graph import START, MessagesState, StateGraph
# ToolNode : nœud prêt à l'emploi qui exécute les outils demandés par le LLM.
# tools_condition : décide, après le nœud chatbot, s'il faut aller vers
# "tools" (le LLM a demandé un appel d'outil) ou terminer (réponse directe).
from langgraph.prebuilt import ToolNode, tools_condition

from backend.agent import config
from backend.agent.logging_routage import EtapeRoutage, construire_etape
from backend.agent.prompts import PROMPT_SYSTEME
from backend.agent.tools import OUTILS

# SqliteSaver plutôt que MemorySaver : la mémoire de conversation survit à un
# redémarrage du conteneur. Fichier hors repo, cf. .gitignore.
REPERTOIRE_DONNEES = Path(__file__).resolve().parent / "data"
REPERTOIRE_DONNEES.mkdir(exist_ok=True)
FICHIER_CHECKPOINTS = REPERTOIRE_DONNEES / "checkpoints.sqlite"


def build_agent(llm, checkpointer: BaseCheckpointSaver | None = None):
    """Construit un agent LangGraph pour le LLM donné."""

    # Lie la liste des outils disponibles au LLM : à partir de maintenant, le
    # LLM peut choisir d'émettre un "tool_call" au lieu (ou en plus) de texte.
    llm_with_tools = llm.bind_tools(OUTILS)

    def chatbot_node(state: MessagesState):
        # Préfixe systématiquement l'historique par le prompt système, puis
        # envoie le tout au LLM. La réponse (texte et/ou appels d'outils) est
        # ajoutée à l'état sous forme d'un nouveau message.
        messages = [SystemMessage(content=PROMPT_SYSTEME)] + state["messages"]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    # handle_tool_errors=True (contrairement au défaut de ToolNode, qui ne
    # rattrape QUE les erreurs d'arguments malformés) : un outil qui échoue
    # (région invalide, API indisponible) doit revenir au LLM sous forme de
    # message d'erreur, jamais faire planter tout le graphe.
    tool_node = ToolNode(OUTILS, handle_tool_errors=True)

    # Construit le graphe d'états : deux nœuds (chatbot, tools) et leurs
    # transitions.
    workflow = StateGraph(MessagesState)

    workflow.add_node("chatbot", chatbot_node)
    workflow.add_node("tools", tool_node)

    # Le graphe démarre toujours par le nœud chatbot (le LLM voit la
    # question avant toute chose).
    workflow.add_edge(START, "chatbot")
    # Après chatbot : tools_condition regarde si le dernier message contient
    # des tool_calls. Si oui -> va vers "tools" ; sinon -> fin du graphe.
    workflow.add_conditional_edges("chatbot", tools_condition)
    # Après l'exécution des outils, on retourne toujours voir le LLM (pour
    # qu'il interprète le résultat et décide de la suite).
    workflow.add_edge("tools", "chatbot")

    # Compile le graphe en objet exécutable (.invoke()), avec persistance
    # optionnelle via checkpointer.
    return workflow.compile(checkpointer=checkpointer)


def _extraire_texte(contenu) -> str:
    # Le contenu d'un message peut être une simple chaîne...
    if isinstance(contenu, str):
        return contenu
    # ...ou une liste de blocs typés (format Anthropic) : ne garde que les
    # blocs de type "text" et les concatène.
    if isinstance(contenu, list):
        morceaux = [bloc.get("text", "") for bloc in contenu if isinstance(bloc, dict) and bloc.get("type") == "text"]
        return "\n".join(m for m in morceaux if m)
    return str(contenu) if contenu else ""


def _messages_du_tour_courant(messages: list) -> list:
    """Les messages de CETTE question (depuis le dernier `HumanMessage`) —
    pas tout l'historique persisté par le checkpointer sur une conversation
    multi-tours, sinon `routage_log()` grossirait à chaque tour au lieu de
    ne décrire que « la dernière réponse » (cf. frontend ChatPanel)."""
    # Parcourt l'historique à l'envers pour trouver le dernier message
    # humain, et ne garde que ce qui vient après (donc ce tour-ci uniquement).
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    return messages


def reponse_finale(messages: list) -> str:
    """Le texte de la dernière réponse du LLM pour ce tour (pas un appel
    d'outil)."""
    # Cherche, en partant de la fin du tour courant, le premier message IA
    # qui n'est PAS un appel d'outil : c'est la réponse en langage naturel
    # destinée à l'utilisateur.
    for message in reversed(_messages_du_tour_courant(messages)):
        if isinstance(message, AIMessage) and not message.tool_calls:
            return _extraire_texte(message.content)
    return ""


def routage_log(messages: list) -> list[EtapeRoutage]:
    """Reconstruit le journal de routage (C8) de ce tour à partir de
    l'historique de messages."""
    log: list[EtapeRoutage] = []
    # Relit chronologiquement les messages de ce tour et transforme chacun en
    # une "étape" de routage lisible (quel nœud, quelle décision).
    for message in _messages_du_tour_courant(messages):
        if isinstance(message, AIMessage):
            if message.tool_calls:
                # Le LLM a demandé un ou plusieurs appels d'outils.
                log.append(construire_etape("chatbot", "appel_outils", outils=[a["name"] for a in message.tool_calls]))
            else:
                # Le LLM a répondu directement, sans passer par un outil.
                log.append(construire_etape("chatbot", "reponse_finale"))
        elif isinstance(message, ToolMessage):
            # Résultat d'un outil : succès ou échec selon son statut.
            statut = "echec" if getattr(message, "status", None) == "error" else "ok"
            log.append(construire_etape("tools", f"{message.name}_{statut}"))
    return log


def construire_llm():
    # Seul le fournisseur Anthropic est supporté pour l'instant (cf.
    # docs/choix-llm.md pour la justification du choix).
    if config.LLM_PROVIDER != "anthropic":
        raise NotImplementedError(f"Fournisseur LLM non supporté : {config.LLM_PROVIDER!r} (voir docs/choix-llm.md)")
    if not config.LLM_API_KEY:
        raise RuntimeError(
            "LLM_API_KEY manquant. Renseigner .env (voir .env.example) avec une clé API Anthropic "
            "pour activer l'agent conversationnel (C8)."
        )
    # Import différé : évite de charger la dépendance langchain_anthropic si
    # elle n'est jamais utilisée (ex: tests avec un LLM factice).
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(model=config.LLM_MODEL, temperature=config.LLM_TEMPERATURE, api_key=config.LLM_API_KEY)


# Instance LLM mise en cache au niveau module (un seul client HTTP réutilisé).
_LLM = None
# Agents compilés mis en cache par clé, pour ne construire le graphe qu'une
# seule fois par process.
_AGENT_CACHE: dict[str, object] = {}


def obtenir_llm():
    global _LLM
    if _LLM is None:
        _LLM = construire_llm()
    return _LLM


def get_agent(cle: str = "default"):
    """Renvoie l'agent LangGraph en cache pour cette clé. Construit une
    seule fois par process et réutilisé ensuite — `cle` existe pour matcher
    la forme cache-par-clé même si ÉpiScope n'a qu'un seul modèle configuré
    (pas de sélection de modèle depuis le frontend)."""
    if cle not in _AGENT_CACHE:
        # Ouvre (ou crée) le fichier SQLite de checkpoints, avec
        # check_same_thread=False car FastAPI peut appeler depuis différents
        # threads/tâches asynchrones.
        conn = sqlite3.connect(FICHIER_CHECKPOINTS, check_same_thread=False)
        checkpointer = SqliteSaver(conn)
        # Crée les tables internes du checkpointer si elles n'existent pas encore.
        checkpointer.setup()
        _AGENT_CACHE[cle] = build_agent(obtenir_llm(), checkpointer=checkpointer)
    return _AGENT_CACHE[cle]


def repondre(question: str, thread_id: str | None = None) -> dict:
    """thread_id : identifiant de conversation. Fourni par l'appelant pour
    poursuivre une conversation existante (mémoire via SqliteSaver) ; sinon
    une nouvelle conversation est créée."""
    agent = get_agent()
    # Le thread_id est ce qui permet au checkpointer de retrouver
    # l'historique d'une conversation précédente.
    configuration = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    return agent.invoke({"messages": [HumanMessage(question)]}, config=configuration)


if __name__ == "__main__":
    import json
    import sys

    # La console Windows par défaut (cp1252) ne sait pas afficher tous les
    # caractères Unicode qu'un LLM peut renvoyer (emoji, etc.) — bug réel
    # rencontré lors du premier appel réel (cf. INCIDENTS.md).
    sys.stdout.reconfigure(encoding="utf-8")

    # Utilise la question passée en argument CLI, ou une question par défaut.
    q = " ".join(sys.argv[1:]) or "Quelle est l'incidence de la grippe en Bretagne ?"
    resultat = repondre(q)
    print(json.dumps(resultat, ensure_ascii=False, indent=2, default=str))
