# Démonstration réelle du monitoring de dérive (C11)

`monitoring/scenario_derive_episode_atypique.py`, exécuté réellement le
2026-08-08 contre le modèle en production (`v20260808131003`) et les
données réelles de la Phase 1/2.

## Construction du scénario

Le scénario simule une **épidémie précoce et atypique** : le même niveau
d'incidence qu'un pic hivernal réel (décile haut de la cible, valeurs
réellement observées), mais positionné mi-octobre (semaine ISO 40) au lieu
de janvier — un décalage calendaire de ~2 mois par rapport à la
saisonnalité habituelle de la grippe (novembre-avril, cf.
`docs/modele-donnees.md`). Seule l'étiquette
temporelle est modifiée ; les valeurs d'incidence/météo restent celles
réellement observées. C'est un scénario de test explicite, pas une donnée
réelle présentée comme telle.

## Résultat réel

| Indicateur | Référence (historique complet) | Scénario (épidémie précoce) |
|---|---|---|
| Lignes | 1 066 | 107 (décile haut, semaines décalées) |
| RMSE | — (voir `model/artifacts/<version>/metadata.json`) | **397,4** |
| MAPE | — | 92,3 % |
| Dérive de dataset détectée (Evidently) | — | **oui**, 50 % des features (13/26) |

Comparé au RMSE de test ~11 obtenu en conditions normales (Phase 2), le
RMSE explose à **397,4** sur ce scénario : le modèle, qui n'a jamais appris
qu'un pic hivernal puisse survenir en octobre, échoue nettement — la
démonstration attendue d'un monitoring actif utile.

Rapport HTML complet (Evidently, data drift + performance de régression) :
`monitoring/rapports/episode_atypique_v20260808131003.html` (généré
localement, non versionné — régénérable via la commande ci-dessous).

## Reproduire

```bash
python -m monitoring.scenario_derive_episode_atypique
```

## Ce que ça prouve

- Le pipeline de monitoring (C11) fonctionne réellement de bout en bout :
  chargement du modèle en production, construction du rapport Evidently,
  détection de dérive, calcul RMSE/MAPE sur un jeu "courant".
- Le garde-fou de non-régression (C12/C13, `model/train.py`) est cohérent
  avec ce constat : un modèle entraîné sur ~1,5 an de données ne peut pas
  généraliser à un scénario aussi éloigné de son historique
  d'entraînement — attendu, et documenté comme limite connue (voir
  `README.md`, `COMPETENCES.md`).
