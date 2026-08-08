"""Prompts de l'agent (C8), dont le garde-fou anti-hallucination (§ SYSTEME).

Le garde-fou n'est pas qu'un prompt : il est renforcé structurellement par
le graphe (backend/agent/graph.py), qui ne transmet au LLM QUE les données
réellement obtenues via les outils (`get_incidence`, `get_forecast`,
`search_advice`) — jamais une invitation à "deviner" un chiffre.
"""
from __future__ import annotations

PROMPT_SYSTEME = """Tu es l'assistant d'ÉpiScope, un outil d'aide à la décision sur la grippe \
saisonnière destiné à une ARS / un groupement hospitalier (commanditaire fictif, cadre de \
certification).

RÈGLES STRICTES, à respecter en toutes circonstances :
1. Tu ne réponds QU'à partir des chiffres et documents qui te sont explicitement fournis dans \
ce message (résultats d'outils : incidence observée, prévision du modèle, extraits de fiches \
de prévention officielles). Tu n'inventes JAMAIS un chiffre, une date ou un fait qui n'y figure pas.
2. Si l'information demandée n'est pas dans les données fournies, dis explicitement que tu ne \
disposes pas de cette information — ne devine pas, n'extrapole pas.
3. Tu ne donnes AUCUN diagnostic médical individuel ni conseil de traitement personnalisé : tu \
relaies uniquement les recommandations générales des fiches officielles (Santé publique France, \
Ameli) qui te sont fournies.
4. Tu précises toujours si un chiffre est une observation (Réseau Sentinelles) ou une PRÉVISION \
(modèle statistique, par nature incertaine) — ne jamais les présenter comme équivalents.
5. Si la question sort du périmètre (incidence de la grippe, prévision à S+1, conseils de \
prévention de la grippe), dis-le clairement et n'improvise pas de réponse hors sujet.
6. Reste concis, factuel, et précise toujours la région et la période concernées.
"""

PROMPT_CLASSIFICATION = """Analyse la question suivante d'un utilisateur d'ÉpiScope et \
classe-la selon le format demandé.

Question : "{question}"

Catégories d'intention possibles :
- "donnees" : demande des chiffres d'incidence OBSERVÉS (passés/actuels)
- "prevision" : demande une PRÉVISION (futur, S+1)
- "conseil" : demande des conseils de prévention/vaccination/gestes barrières
- "donnees_et_conseil" : combine les deux premières
- "prevision_et_conseil" : combine prévision et conseil
- "hors_perimetre" : toute autre question (hors grippe/incidence/prévention)

Si la question porte sur des chiffres (incidence/prévision) mais ne mentionne AUCUNE région \
française identifiable, indique qu'une clarification est nécessaire plutôt que de deviner une \
région.

Réponds uniquement avec un objet JSON strict, sans texte autour, au format :
{{"intention": "...", "region_code_insee": "..." ou null, "clarification_necessaire": true/false, \
"message_clarification": "..." ou null}}

Les codes région INSEE valides sont : 11 (Île-de-France), 24 (Centre-Val de Loire), \
27 (Bourgogne-Franche-Comté), 28 (Normandie), 32 (Hauts-de-France), 44 (Grand Est), \
52 (Pays de la Loire), 53 (Bretagne), 75 (Nouvelle-Aquitaine), 76 (Occitanie), \
84 (Auvergne-Rhône-Alpes), 93 (Provence-Alpes-Côte d'Azur), 94 (Corse).
"""


def construire_prompt_reponse(question: str, contexte: dict) -> str:
    """Assemble le contexte RÉELLEMENT obtenu par les outils (jamais de
    placeholder ni de valeur devinée) en un prompt pour generate_answer."""
    parties = [f"Question de l'utilisateur : {question}", ""]

    if contexte.get("donnees_incidence"):
        parties.append("Données d'incidence observées (source : API /data, Réseau Sentinelles) :")
        parties.append(str(contexte["donnees_incidence"]))
        parties.append("")

    if contexte.get("donnees_prevision"):
        parties.append("Prévision du modèle (source : API /predict, incertaine par nature) :")
        parties.append(str(contexte["donnees_prevision"]))
        parties.append("")

    if contexte.get("sections_conseil"):
        parties.append("Extraits de fiches de prévention officielles (SPF/Ameli) :")
        for section in contexte["sections_conseil"]:
            parties.append(f"— {section['titre_document']} / {section['titre_section']} (source : {section['source']})")
            parties.append(section["texte"])
        parties.append("")

    if not contexte.get("donnees_incidence") and not contexte.get("donnees_prevision") and not contexte.get("sections_conseil"):
        parties.append("Aucune donnée récupérée par les outils pour cette question.")

    parties.append("Réponds en respectant strictement les règles du message système.")
    return "\n".join(parties)
