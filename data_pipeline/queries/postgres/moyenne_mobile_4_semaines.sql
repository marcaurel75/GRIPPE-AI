-- C2 : moyenne mobile 4 semaines de l'incidence grippe, par région.
-- Utile pour lisser le signal Sentinelles avant de le présenter dans le
-- dashboard (C17) ou de le donner en contexte à l'agent (C10).
SELECT
    r.code_insee,
    r.nom AS region,
    s.annee,
    s.numero_semaine_iso,
    ih.incidence_grippe_sentinelles,
    AVG(ih.incidence_grippe_sentinelles) OVER (
        PARTITION BY r.id
        ORDER BY s.annee, s.numero_semaine_iso
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ) AS moyenne_mobile_4_semaines
FROM indicateur_hebdo ih
JOIN region r ON r.id = ih.region_id
JOIN semaine_epidemio s ON s.id = ih.semaine_id
ORDER BY r.code_insee, s.annee, s.numero_semaine_iso;
