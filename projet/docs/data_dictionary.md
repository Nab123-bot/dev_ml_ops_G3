# Dictionnaire des donnees traitees

| Colonne | Type | Unite / sens | Disponibilite prediction |
|---|---|---|---|
| `timestamp` | datetime | heure locale du site | oui |
| `building_id` | string | identifiant technique BDG2 | oui |
| `meter_reading` | float | consommation electrique, kWh sur l'heure apres validation | cible, non |
| `site_id` | string | site meteo | oui |
| `air_temperature` | float | degC | uniquement prevision meteo ou scenario connu |
| `dew_temperature` | float | degC | idem |
| `sea_level_pressure` | float | hPa | idem |
| `wind_direction` | float | degres | idem |
| `wind_speed` | float | m/s | idem |
| `primaryspaceusage` | string | usage principal | oui |
| `sqm` | float | surface, m2 | oui |
| `yearbuilt` | float | annee de construction | oui |
| `numberoffloors` | float | nombre d'etages | oui |

Les noms exacts de certaines metadonnees non essentielles restent ceux de BDG2 et peuvent etre absents selon le sous-ensemble.
