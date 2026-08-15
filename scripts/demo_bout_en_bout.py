"""Script de démonstration de bout en bout (Phase 6).

Exécute successivement les briques clés du projet et rapporte un résumé
OK/ÉCHEC pour chacune. Conçu pour tourner même quand certaines briques ne
sont pas disponibles (ex : PostgreSQL/Docker non démarrés sur ce poste,
cf. INCIDENTS.md) — chaque étape échoue proprement et le script continue,
cohérent avec la tolérance aux pannes appliquée dans tout le projet
(cf. data_pipeline/ingestion).

Usage :
    python scripts/demo_bout_en_bout.py                 # sans appel LLM réel
    python scripts/demo_bout_en_bout.py --appel-llm-reel # + 1 vrai appel Anthropic (payant)
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

# Permet `python scripts/demo_bout_en_bout.py` sans PYTHONPATH explicite —
# cf. INCIDENTS.md (même bug que scripts/ingest_and_aggregate.py et
# scripts/ci_train.py, corrigé partout en Phase 6).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("demo")


@dataclass
class Etape:
    # Une étape de la démo : son nom, son statut (OK par défaut si jamais
    # atteint, ECHEC sinon) et un détail lisible (résumé du succès ou message
    # d'erreur).
    nom: str
    statut: str = "ECHEC"
    detail: str = ""


# Liste cumulative de toutes les étapes exécutées, dans l'ordre — affichée en
# résumé à la fin.
resultats: list[Etape] = []


def executer(nom: str, fonction) -> None:
    try:
        detail = fonction()
        resultats.append(Etape(nom, "OK", detail or ""))
    except Exception as exc:  # noqa: BLE001 - le but est justement de capturer tout échec proprement
        # Une étape en échec n'interrompt jamais les suivantes (cf. docstring
        # du module) : l'exception est convertie en Etape "ECHEC" et on continue.
        resultats.append(Etape(nom, "ECHEC", str(exc)))


def etape_donnees_duckdb() -> str:
    # Import local (pas en tête de fichier) : isole l'étape, si le module
    # importé plante au chargement, seule cette étape échoue.
    from data_pipeline.aggregation.weekly_regional import build_indicateur_hebdo

    df = build_indicateur_hebdo()
    if df.empty:
        raise RuntimeError("Aucune donnée agrégée — lancer `python scripts/ingest_and_aggregate.py` d'abord (C1, C3)")
    return f"{len(df)} lignes région x semaine (agrégées depuis DuckDB, C3)"


def etape_features_modele() -> str:
    from model.model import table_apprentissage_complete

    df = table_apprentissage_complete()
    if len(df) < 20:
        raise RuntimeError(f"Table d'apprentissage trop petite ({len(df)} lignes)")
    return f"{len(df)} lignes prêtes pour l'entraînement (C12)"


def etape_registre_modele() -> str:
    from model import model as registry

    version = registry.version_production()
    if version is None:
        raise RuntimeError("Aucun modèle en production — lancer `python -m model.model` (C13)")
    return f"version en production : {version} (C9 support, C13)"


def etape_rag_local() -> str:
    from backend.agent.rag.retriever import retrieve_advice, vectorstore

    resultat = retrieve_advice("vaccination contre la grippe")
    if not resultat or resultat.startswith("Aucune fiche"):
        raise RuntimeError("Le RAG local n'a retourné aucune section")
    # Nombre total de sections indexées dans la collection Chroma — preuve
    # que l'indexation a bien eu lieu, pas seulement que la recherche répond.
    n_sections = len(vectorstore.get()["ids"])
    return f"{n_sections} sections indexées, réponse trouvée pour une requête test (C8)"


def _health(url: str) -> str:
    import requests

    r = requests.get(url, timeout=3)
    r.raise_for_status()
    return str(r.json())


def etape_api_data() -> str:
    return f"API /data joignable : {_health('http://localhost:8000/health')} (C5)"


def etape_api_predict() -> str:
    return f"API /predict joignable : {_health('http://localhost:8001/health')} (C9)"


def etape_api_agent() -> str:
    return f"API agent joignable : {_health('http://localhost:8002/health')} (C10)"


def etape_agent_reel() -> str:
    from backend.agent.agent import repondre

    # Seule étape qui déclenche un vrai appel payant à l'API Anthropic —
    # opt-in via --appel-llm-reel (voir main() ci-dessous).
    etat = repondre("Comment se faire vacciner contre la grippe ?")
    if not etat.get("reponse"):
        raise RuntimeError("Pas de réponse de l'agent")
    return f"intention={etat['intention']}, {len(etat.get('sections_conseil', []))} section(s) RAG, {len(etat.get('routage_log', []))} étape(s) de routage (C7, C8)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--appel-llm-reel", action="store_true", help="Effectue un vrai appel à l'API Anthropic (payant, nécessite LLM_API_KEY)")
    args = parser.parse_args()

    # Exécute chaque brique du projet dans l'ordre logique du pipeline
    # (données -> modèle -> RAG -> API -> agent), en accumulant les résultats.
    executer("1. Agrégation des données (DuckDB -> table région x semaine)", etape_donnees_duckdb)
    executer("2. Feature engineering pour le modèle", etape_features_modele)
    executer("3. Registre de modèles (version en production)", etape_registre_modele)
    executer("4. RAG local (fiches de prévention SPF/Ameli)", etape_rag_local)
    executer("5. API /data joignable", etape_api_data)
    executer("6. API /predict joignable", etape_api_predict)
    executer("7. API agent joignable", etape_api_agent)
    if args.appel_llm_reel:
        executer("8. Agent conversationnel — appel LLM réel", etape_agent_reel)

    print("\n=== Résumé démonstration bout-en-bout (ÉpiScope) ===")
    for e in resultats:
        print(f"[{e.statut:6}] {e.nom}")
        print(f"         -> {e.detail}")

    n_ok = sum(1 for e in resultats if e.statut == "OK")
    print(f"\n{n_ok}/{len(resultats)} étapes réussies.")
    print("Les étapes en échec sont normales si PostgreSQL/Docker ne sont pas démarrés sur ce poste (voir INCIDENTS.md).")
    # Toujours 0 : ce script est une démonstration/diagnostic, pas une
    # vérification stricte — le résumé imprimé suffit à juger du résultat.
    return 0


if __name__ == "__main__":
    sys.exit(main())
