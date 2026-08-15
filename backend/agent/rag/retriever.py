"""RAG (C8) : recherche de fiches de prévention (SPF/Ameli) pertinentes pour
la question de l'utilisateur — utilisé par l'outil `search_advice` de
l'agent (backend/agent/tools.py). Fichier unique : embeddings, vectorstore,
lecture du corpus, indexation, recherche.

Choix techniques :
- Chroma en mémoire (pas de `persist_directory`) : le corpus (`corpus/`) est
  petit et statique, versionné dans le repo — le ré-embarquer à chaque
  démarrage du process est moins cher et plus sûr (jamais d'index périmé
  par rapport aux fichiers) qu'un index persistant à resynchroniser.
- Embeddings locaux via fastembed (modèle ONNX téléchargé une fois, mis en
  cache disque) plutôt qu'une API tierce : Anthropic ne propose pas d'API
  d'embeddings, et ceci évite une clé API supplémentaire rien que pour
  vectoriser (cohérent avec docs/choix-llm.md). Modèle multilingue
  (`paraphrase-multilingual-MiniLM-L12-v2`) : le corpus et les questions
  sont en français. Remplace l'ancien index TF-IDF (scikit-learn), qui
  restait un choix valide pour un corpus de cette taille mais ne capture
  pas les reformulations/synonymes aussi bien que des embeddings sémantiques.
"""
from __future__ import annotations

# re : découpage des fiches markdown en sections via une expression régulière.
import re
from pathlib import Path

# Chroma : base vectorielle en mémoire. Document : unité indexable (texte +
# métadonnées). Embeddings : interface abstraite que Chroma attend pour
# transformer du texte en vecteurs.
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

# Dossier contenant les fiches sources (.md), versionné dans le repo.
CORPUS_DIR = Path(__file__).resolve().parent / "corpus"
# Nom du modèle d'embeddings multilingue utilisé (fastembed/ONNX).
MODELE_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Chemin fixe (pas un dossier temp par défaut) : le modèle ONNX (~220 Mo)
# est pré-téléchargé au build de l'image Docker (docker/backend.Dockerfile)
# pour qu'aucun appel réseau ne soit nécessaire au démarrage du conteneur.
CACHE_EMBEDDINGS_DIR = Path(__file__).resolve().parent / ".embeddings_cache"


class EmbeddingsLocales(Embeddings):
    """Wrapper fin autour de fastembed (modèle ONNX local, aucune clé API,
    aucun appel réseau à l'inférence) pour l'interface `Embeddings` attendue
    par Chroma/LangChain."""

    def __init__(self, model_name: str = MODELE_EMBEDDINGS):
        # Import différé : évite de charger fastembed si cette classe n'est
        # jamais instanciée (ex: certains tests).
        from fastembed import TextEmbedding

        self._modele = TextEmbedding(model_name=model_name, cache_dir=str(CACHE_EMBEDDINGS_DIR))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # Vectorise une liste de documents (à l'indexation) — fastembed
        # renvoie des tableaux numpy, convertis en listes Python pour Chroma.
        return [vecteur.tolist() for vecteur in self._modele.passage_embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        # Vectorise une seule requête utilisateur (à la recherche).
        return next(iter(self._modele.query_embed(text))).tolist()


# Instance unique du modèle d'embeddings, réutilisée pour toute la vie du process.
embeddings = EmbeddingsLocales()

# Base vectorielle en mémoire, une seule collection dédiée aux fiches de prévention.
vectorstore = Chroma(collection_name="fiches_prevention_grippe", embedding_function=embeddings)


def _parse_frontmatter(contenu: str) -> tuple[dict, str]:
    # Une fiche peut commencer par un bloc "---\nclé: valeur\n---" (frontmatter,
    # comme Jekyll/Hugo) : cette fonction le sépare du corps du texte.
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


def read_corpus_file(file_path: Path) -> list[Document]:
    """Découpe une fiche markdown en sections (une par titre `## `), plus
    l'introduction sous le titre principal — chaque section devient un
    `Document` indépendant, plus précis à récupérer que le fichier entier."""
    contenu = file_path.read_text(encoding="utf-8")
    meta, corps = _parse_frontmatter(contenu)
    # Titre du document : celui du frontmatter, ou à défaut le nom de fichier.
    titre_document = meta.get("titre", file_path.stem)
    source = meta.get("source", "")

    documents: list[Document] = []
    # Découpe le corps à chaque titre de niveau 2 ("## ...") — le premier
    # bloc (avant le premier "##") est l'introduction.
    blocs = re.split(r"\n##\s+", corps)
    # Retire le titre principal ("# ...") de l'intro, ne garde que le texte.
    intro = re.sub(r"^#\s+.*\n", "", blocs[0]).strip()
    if intro:
        documents.append(
            Document(page_content=intro, metadata={"titre_document": titre_document, "titre_section": titre_document, "source": source})
        )
    # Chaque bloc suivant commence par le titre de section (première ligne),
    # suivi du texte de la section.
    for bloc in blocs[1:]:
        lignes = bloc.split("\n", 1)
        titre_section = lignes[0].strip()
        texte = lignes[1].strip() if len(lignes) > 1 else ""
        if texte:
            documents.append(
                Document(
                    page_content=f"{titre_section}\n{texte}",
                    metadata={"titre_document": titre_document, "titre_section": titre_section, "source": source},
                )
            )
    return documents


def add_corpus_to_rag(dossier: Path = CORPUS_DIR) -> dict:
    """Indexe toutes les fiches du corpus dans le vectorstore."""
    documents: list[Document] = []
    # Parcourt tous les fichiers .md du dossier, dans un ordre stable (tri
    # alphabétique), et accumule leurs sections.
    for chemin in sorted(dossier.glob("*.md")):
        documents.extend(read_corpus_file(chemin))

    if documents:
        # Calcule les embeddings et les ajoute à la base vectorielle en une fois.
        vectorstore.add_documents(documents)

    return {"fiches": len(list(dossier.glob("*.md"))), "sections": len(documents)}


def retrieve_advice(query: str, k: int = 3) -> str:
    """Recherche dans les fiches de prévention indexées et renvoie un texte
    prêt à être lu par le LLM, sources citées."""
    # Recherche par similarité sémantique : les k sections dont l'embedding
    # est le plus proche de celui de la requête.
    docs = vectorstore.similarity_search(query, k=k)

    if not docs:
        return "Aucune fiche de prévention pertinente trouvée."

    # Formate chaque section trouvée avec sa source, pour que le LLM puisse
    # citer d'où vient l'information (garde-fou anti-hallucination).
    resultats = []
    for i, doc in enumerate(docs, start=1):
        titre_document = doc.metadata.get("titre_document", "fiche de prévention")
        titre_section = doc.metadata.get("titre_section", "")
        source = doc.metadata.get("source", "source inconnue")
        resultats.append(f"[Source {i} : {titre_document} — {titre_section} ({source})]\n{doc.page_content}")

    return "\n\n".join(resultats)


# Indexe le corpus une seule fois, au premier import de ce module (donc au
# démarrage du process agent) — le vectorstore est prêt dès la première requête.
add_corpus_to_rag()
