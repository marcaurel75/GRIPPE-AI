-- C2 (DuckDB, big data) : couverture de l'historique disponible par indicateur
-- Sentinelles, tous grains confondus (semaines x régions). Sert à vérifier
-- la profondeur de la série longue disponible pour l'entraînement du
-- modèle (Phase 2) avant tout feature engineering.
SELECT
    indicateur_libelle,
    COUNT(DISTINCT semaine) AS nb_semaines,
    COUNT(DISTINCT region_code_insee) AS nb_regions,
    MIN(semaine) AS premiere_semaine,
    MAX(semaine) AS derniere_semaine,
    COUNT(*) AS nb_lignes
FROM raw_sentinelles
GROUP BY indicateur_libelle
ORDER BY indicateur_libelle;
