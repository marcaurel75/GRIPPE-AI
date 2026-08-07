# Journal des incidents — ÉpiScope (C21)

Ce journal recense les **incidents réels** rencontrés pendant le développement
(bugs bloquants, échecs d'ingestion, dérives de données, pannes de service, etc.),
au fil de l'eau, dès la première ligne de code. Rien n'est reconstitué a posteriori.

Chaque entrée suit la structure : **Détection → Diagnostic → Correctif → Prévention**.

## Gabarit

```
## [YYYY-MM-DD] Titre court de l'incident

- **Contexte** : où / quand / quel composant
- **Détection** : comment l'incident a été identifié (log, alerte, test en échec, usage manuel...)
- **Diagnostic** : cause racine
- **Correctif** : action corrective appliquée, avec lien vers le commit/PR
- **Prévention** : ce qui a été mis en place pour éviter la récidive (test, garde-fou, alerte...)
- **Impact** : sévérité / durée / composants affectés
```

---

*Aucun incident enregistré à ce stade (Phase 0 — socle du repo uniquement).*
