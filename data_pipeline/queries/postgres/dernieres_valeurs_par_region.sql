-- C2 : dernière semaine disponible, par région, avec évolution vs la semaine précédente.
-- Sert de base à la vue "carte régionale" du dashboard (C17).
-- Note : la comparaison (LAG) doit être calculée sur l'historique complet
-- AVANT de filtrer sur la dernière semaine (sinon le filtre WHERE réduit la
-- fenêtre du LAG à une seule ligne par région et le résultat est toujours NULL).
WITH historique AS (
    SELECT
        r.id AS region_id,
        r.code_insee,
        r.nom AS region,
        s.annee,
        s.numero_semaine_iso,
        ih.incidence_grippe_sentinelles,
        LAG(ih.incidence_grippe_sentinelles) OVER (
            PARTITION BY r.id ORDER BY s.annee, s.numero_semaine_iso
        ) AS incidence_grippe_semaine_precedente
    FROM indicateur_hebdo ih
    JOIN region r ON r.id = ih.region_id
    JOIN semaine_epidemio s ON s.id = ih.semaine_id
),
derniere_semaine AS (
    SELECT annee, numero_semaine_iso
    FROM historique
    ORDER BY annee DESC, numero_semaine_iso DESC
    LIMIT 1
)
SELECT
    h.code_insee,
    h.region,
    h.annee,
    h.numero_semaine_iso,
    h.incidence_grippe_sentinelles,
    h.incidence_grippe_semaine_precedente,
    h.incidence_grippe_sentinelles - h.incidence_grippe_semaine_precedente AS variation_absolue
FROM historique h
JOIN derniere_semaine d ON d.annee = h.annee AND d.numero_semaine_iso = h.numero_semaine_iso
ORDER BY h.incidence_grippe_sentinelles DESC NULLS LAST;
