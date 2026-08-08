"""RAG (C8) : recherche de fiches de prévention (SPF/Ameli) pertinentes pour
la question de l'utilisateur — utilisé par l'outil `search_advice` de
l'agent (backend/agent/tools.py).

Choix technique : TF-IDF (scikit-learn) plutôt qu'un modèle d'embeddings.
Le corpus est petit et statique (quelques fiches officielles versionnées
dans `corpus/`, mises à jour manuellement) : un TF-IDF est largement
suffisant, évite une dépendance supplémentaire (modèle d'embeddings, voire
une clé API tierce rien que pour vectoriser), et reste inspectable et
déterministe. À reconsidérer si le corpus grossit significativement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CORPUS_DIR = Path(__file__).resolve().parent / "corpus"


@dataclass
class Section:
    titre_document: str
    titre_section: str
    source: str
    texte: str


def _parse_frontmatter(contenu: str) -> tuple[dict, str]:
    if not contenu.startswith("---"):
        return {}, contenu
    fin = contenu.find("---", 3)
    entete = contenu[3:fin].strip()
    reste = contenu[fin + 3 :].strip()
    meta = {}
    for ligne in entete.splitlines():
        if ":" in ligne:
            cle, valeur = ligne.split(":", 1)
            meta[cle.strip()] = valeur.strip()
    return meta, reste


def charger_corpus(dossier: Path = CORPUS_DIR) -> list[Section]:
    """Découpe chaque fiche markdown en sections (une par titre `## `), plus
    l'introduction sous le titre principal. Chaque section devient une unité
    de récupération indépendante — plus précis qu'indexer le document entier."""
    sections: list[Section] = []
    for chemin in sorted(dossier.glob("*.md")):
        contenu = chemin.read_text(encoding="utf-8")
        meta, corps = _parse_frontmatter(contenu)
        titre_document = meta.get("titre", chemin.stem)
        source = meta.get("source", "")

        blocs = re.split(r"\n##\s+", corps)
        intro = re.sub(r"^#\s+.*\n", "", blocs[0]).strip()
        if intro:
            sections.append(Section(titre_document, titre_document, source, intro))
        for bloc in blocs[1:]:
            lignes = bloc.split("\n", 1)
            titre_section = lignes[0].strip()
            texte = lignes[1].strip() if len(lignes) > 1 else ""
            if texte:
                sections.append(Section(titre_document, titre_section, source, texte))
    return sections


class RetrieverRAG:
    def __init__(self, dossier: Path = CORPUS_DIR):
        self.sections = charger_corpus(dossier)
        textes = [f"{s.titre_section}\n{s.texte}" for s in self.sections]
        self.vectorizer = TfidfVectorizer(strip_accents="unicode", lowercase=True)
        self.matrice = self.vectorizer.fit_transform(textes) if textes else None

    def rechercher(self, requete: str, k: int = 3) -> list[Section]:
        if not self.sections or self.matrice is None:
            return []
        vecteur_requete = self.vectorizer.transform([requete])
        scores = cosine_similarity(vecteur_requete, self.matrice)[0]
        indices = scores.argsort()[::-1][:k]
        return [self.sections[i] for i in indices if scores[i] > 0]
