-- C2 : classement des régions par incidence grippe sur la dernière semaine
-- disponible, avec le contexte météo/calendrier de la même semaine
-- (démontre la jointure incidence x météo x calendrier issue de
-- l'agrégation C3, directement en base relationnelle).
WITH derniere_semaine AS (
    SELECT s.id
    FROM semaine_epidemio s
    JOIN indicateur_hebdo ih ON ih.semaine_id = s.id
    ORDER BY s.annee DESC, s.numero_semaine_iso DESC
    LIMIT 1
)
SELECT
    r.nom AS region,
    ih.incidence_grippe_sentinelles,
    ih.taux_passages_urgences_grippe,
    ih.temperature_moyenne,
    ih.humidite_moyenne,
    ih.part_academies_en_vacances
FROM indicateur_hebdo ih
JOIN region r ON r.id = ih.region_id
WHERE ih.semaine_id = (SELECT id FROM derniere_semaine)
ORDER BY ih.incidence_grippe_sentinelles DESC NULLS LAST
LIMIT 5;
