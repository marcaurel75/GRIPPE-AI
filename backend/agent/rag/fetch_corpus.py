"""Documente et reproduit la collecte des fiches de prévention réelles du
corpus RAG (C8). Les fiches versionnées dans `corpus/*.md` ont été produites
manuellement à partir du texte extrait de ces pages officielles (nettoyage
HTML, réorganisation en sections, attribution de la source en en-tête) —
ce script permet de retélécharger le texte source brut pour vérifier ou
actualiser le contenu, mais n'écrit pas directement les fiches (qui restent
sous contrôle éditorial, pas une resynchronisation automatique).

Sources (vérifiées le 2026-08-08) :
  - Ameli.fr, dossier "Grippe" (Assurance Maladie), Licence Ouverte
  - Santé publique France, "La grippe" / "Gestes barrières"
"""
from __future__ import annotations

import sys
from pathlib import Path

import requests
# BeautifulSoup : parsing HTML, utilisé pour extraire le texte utile des
# pages web sources et retirer le bruit (menus, scripts, pied de page...).
from bs4 import BeautifulSoup

# Nom de fichier local -> URL source à télécharger.
PAGES = {
    "ameli_prevention": "https://www.ameli.fr/assure/sante/themes/grippe/prevention",
    "ameli_que_faire": "https://www.ameli.fr/assure/sante/themes/grippe/que-faire-quand-consulter",
    "spf_gestes_barrieres": "https://www.santepubliquefrance.fr/les-actualites/gestes-barrieres-adopter-les-bons-reflexes-pour-se-proteger-des-virus-hivernaux",
    "spf_grippe_maladie": "https://www.santepubliquefrance.fr/index.php/grippe/la-maladie",
}


def extraire_texte(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    # Retire les éléments qui ne contiennent jamais de contenu éditorial utile.
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    # Cible la zone de contenu principal si elle existe, sinon retombe sur le body entier.
    main = soup.find("main") or soup.find("article") or soup.body
    texte = main.get_text(separator="\n", strip=True) if main else soup.get_text(separator="\n", strip=True)
    # Retire les lignes vides résultant de l'extraction.
    return "\n".join(l for l in texte.split("\n") if l.strip())


def main(dossier_sortie: Path) -> None:
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    for nom, url in PAGES.items():
        reponse = requests.get(url, timeout=20, headers={"User-Agent": "EpiScope/0.1 (projet de certification RNCP37827)"})
        reponse.raise_for_status()
        texte = extraire_texte(reponse.text)
        # Écrit le texte brut extrait, un fichier .txt par page source — à
        # relire/retravailler manuellement pour mettre à jour les fiches .md.
        (dossier_sortie / f"{nom}.txt").write_text(texte, encoding="utf-8")
        print(f"{nom} : {len(texte.splitlines())} lignes -> {dossier_sortie / f'{nom}.txt'}")


if __name__ == "__main__":
    # Dossier de sortie passé en argument CLI, ou dossier local par défaut.
    sortie = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./_corpus_brut")
    main(sortie)
