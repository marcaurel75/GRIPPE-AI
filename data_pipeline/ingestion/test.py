# import requests

# RECORDS_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"


# response = requests.get(RECORDS_URL)

# response_json = response.json()

# print(response_json)


# # {'total_count': 2320, 'results': [{'description': 'Vacances de la Toussaint', 'population': '-', 'start_date': '2017-10-20T22:00:00+00:00', 'end_date': '2017-11-05T23:00:00+00:00', 'location': 'Bordeaux', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de la Toussaint', 'population': '-', 'start_date': '2017-10-20T22:00:00+00:00', 'end_date': '2017-11-05T23:00:00+00:00', 'location': 'Poitiers', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de Noël', 'population': '-', 'start_date': '2017-12-22T23:00:00+00:00', 'end_date': '2018-01-07T23:00:00+00:00', 'location': 'Besançon', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de Noël', 'population': '-', 'start_date': '2017-12-22T23:00:00+00:00', 'end_date': '2018-01-07T23:00:00+00:00', 'location': 'Clermont-Ferrand', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de Noël', 'population': '-', 'start_date': '2017-12-22T23:00:00+00:00', 'end_date': '2018-01-07T23:00:00+00:00', 'location': 'Dijon', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': "Vacances d'Hiver", 'population': '-', 'start_date': '2018-02-09T23:00:00+00:00', 'end_date': '2018-02-25T23:00:00+00:00', 'location': 'Grenoble', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': "Vacances d'Hiver", 'population': '-', 'start_date': '2018-02-09T23:00:00+00:00', 'end_date': '2018-02-25T23:00:00+00:00', 'location': 'Lyon', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de Printemps', 'population': '-', 'start_date': '2018-04-06T22:00:00+00:00', 'end_date': '2018-04-22T22:00:00+00:00', 'location': 'Besançon', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': 'Vacances de Printemps', 'population': '-', 'start_date': '2018-04-06T22:00:00+00:00', 'end_date': '2018-04-22T22:00:00+00:00', 'location': 'Limoges', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}, {'description': "Vacances d'Été", 'population': 'Enseignants', 'start_date': '2018-07-06T22:00:00+00:00', 'end_date': '2018-08-30T22:00:00+00:00', 'location': 'Besançon', 'zones': 'Zone A', 'annee_scolaire': '2017-2018'}]}
# # (.venv) PS C:\Users\marcj\episcope> 
# # il y a 2320 lignes mais la sortie en affiche que 10, un système de pagination sera donc nécéssaire
# Il y a des fois "population":"Enseignants" 
# et il faut traduit location se sont des villes, en région 

# SOLUTION PAGINATION 

# import requests

# RECORDS_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"

# lignes = []
# offset = 0
# while True:
#     reponse = requests.get(RECORDS_URL, params={"limit": 100, "offset": offset, "where": 'population="-"'})
#     paquet = reponse.json()["results"]
#     lignes.extend(paquet)                 # j'empile ce paquet avec les précédents
#     if len(paquet) < 100:                 # paquet incomplet = dernière page
#         break
#     offset += 100                         # sinon j'avance de 100 pour la page suivante

# print(len(lignes), "lignes récupérées")





# SOLUTION FINALE:


import json
import requests

RECORDS_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"
CHEMIN_JSON = r"C:\Users\marcj\episcope\data_pipeline\reference\academies_regions.json"


response = requests.get(RECORDS_URL)


response_json = response.json()


print(len(response_json['results'])) # affiche que 10 lignes alors qu'on a 2300 lignes environ
# on doit donc itérer pour réupérer les dates sur chaque page


lignes = []

page = 0


#boucle pour récupérer toutes les lignes 
academie_json = json.loads("C:\Users\marcj\episcope\data_pipeline\reference\academies_regions.json")
academies_code_region = academie_json["academies"]

while True:
    response = requests.get(RECORDS_URL,params={"limit": 100, "offset": page, "where": 'population="-"'})
    paquet = response["results"]
    lignes.extend(paquet)
    if len(paquet) < 100:
        break
    page +=100




    

records = []

for ligne in lignes:
    # on récupère l'académie
    ville = ligne['location']
    code_region=academies_code_region.get(ville) 
    records.append(
        {
        "ville": ville,
         "region_code_insee": code_region,
         "description": ligne["description"],
         "date_debut": ligne["start_date"][:10],
         "date_fin": ligne["end_date"][:10],
            
            
        }
    )


print(records)