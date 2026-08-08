-- C2 (DuckDB, big data) : moyenne mobile 4 semaines de l'incidence grippe,
-- calculée directement sur la table brute longue série (avant agrégation
-- régionale finale), pour contrôle qualité et détection de valeurs
-- aberrantes en amont de l'écriture vers PostgreSQL (C3).
SELECT
    region_nom,
    semaine,
    incidence_100k,
    AVG(incidence_100k) OVER (
        PARTITION BY region_code_insee
        ORDER BY semaine
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ) AS moyenne_mobile_4_semaines
FROM raw_sentinelles
WHERE indicateur_libelle = 'grippe'
ORDER BY region_nom, semaine;
