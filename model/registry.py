"""Registry local de modèles (C13) : chaque entraînement produit une version
horodatée, versionnée sur disque (artefact + métadonnées), indexée dans
`registry.json`. Pas de registre cloud (MLflow, etc.) pour ce projet à
déploiement local — un registre fichier suffit et reste inspectable/versionné
comme le reste du repo (les artefacts eux-mêmes sont gitignorés, seul le code
qui les produit est versionné par git).
"""
from __future__ import annotations

import json
from pathlib import Path

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
REGISTRY_PATH = ARTIFACTS_DIR / "registry.json"


def _lire_registre() -> dict:
    if not REGISTRY_PATH.exists():
        return {"versions": [], "production": None}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _ecrire_registre(registre: dict) -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registre, ensure_ascii=False, indent=2), encoding="utf-8")


def enregistrer_version(version: str, metadata: dict, promouvoir_en_production: bool) -> None:
    registre = _lire_registre()
    registre["versions"] = [v for v in registre["versions"] if v["version"] != version]
    registre["versions"].append({"version": version, **metadata})
    registre["versions"].sort(key=lambda v: v["version"])
    if promouvoir_en_production:
        registre["production"] = version
    _ecrire_registre(registre)


def version_production() -> str | None:
    return _lire_registre().get("production")


def chemin_modele(version: str) -> Path:
    return ARTIFACTS_DIR / version / "model.joblib"


def metadata_version(version: str) -> dict | None:
    for v in _lire_registre()["versions"]:
        if v["version"] == version:
            return v
    return None


def lister_versions() -> list[dict]:
    return _lire_registre()["versions"]
