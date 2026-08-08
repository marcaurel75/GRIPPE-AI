-- C2 (DuckDB, big data) : pic épidémique (incidence grippe max pour 100k
-- habitants) par région et par saison grippale, sur l'ensemble de la série
-- longue disponible (depuis 1984). Une saison grippale S désigne la
-- période de la semaine 40 de l'année S à la semaine 20 de l'année S+1
-- (convention épidémiologique usuelle en France).
WITH annotee AS (
    SELECT
        region_code_insee,
        region_nom,
        semaine,
        incidence_100k,
        CASE
            -- DuckDB : '/' est une division flottante par défaut (contrairement à
            -- PostgreSQL) ; '//' est l'opérateur de division entière à utiliser ici.
            WHEN (semaine % 100) >= 40 THEN semaine // 100
            ELSE (semaine // 100) - 1
        END AS saison_debut
    FROM raw_sentinelles
    WHERE indicateur_libelle = 'grippe'
)
SELECT
    region_nom,
    saison_debut,
    saison_debut + 1 AS saison_fin,
    MAX(incidence_100k) AS pic_incidence_100k,
    ARG_MAX(semaine, incidence_100k) AS semaine_du_pic
FROM annotee
GROUP BY region_nom, saison_debut
ORDER BY region_nom, saison_debut;
