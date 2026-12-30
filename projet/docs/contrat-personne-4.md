# Contrat d'intégration · personne 4 (API et interface)

Vérifié sur le champion réel, version 2, à travers le serveur MLflow du port 5000.

```python
from monprojet.mlops.registry import load_model

champion = load_model()                         # à garder en mémoire
champion.version                                # 2 (int)
champion.metrics["test_mae"]                    # 5.3439...
champion.input_schema                           # features, dtypes, unit, horizon_hours
champion.output_schema                          # ["prediction", "q10", "q50", "q90"]
champion.known_buildings                        # bâtiments vus à l'entraînement
forecast = champion.forecast_day(history, "2017-09-18")
```

Exemple exécutable : `python scripts/example_forecast.py --csv historique.csv`.

## Entrée `history`

Un DataFrame pour **un seul bâtiment**, une ligne par heure, strictement avant `day` à minuit.

| Colonnes | Règle |
|---|---|
| `timestamp` | heure locale du site, heure pile, sans fuseau, sans doublon |
| `building_id`, `site_id`, `primaryspaceusage` | texte, comme dans BDG2 |
| `meter_reading` | kWh sur l'heure, ≥ 0 ; `NaN` accepté si l'heure manque |
| `sqm`, `yearbuilt`, `numberoffloors` | nombre ou `NaN` ; la colonne doit exister |
| `air_temperature`, `dew_temperature`, `sea_level_pressure`, `wind_direction`, `wind_speed`, `precipDepth1HR`, `cloudCoverage` | nombre ou `NaN` ; la colonne doit exister |

Fournir au moins 168 heures, idéalement 14 jours. L'API n'a **pas** à calculer les 36 variables du
modèle : `forecast_day` s'en charge. La météo future n'est pas demandée, celle de la veille est utilisée.

Extrait réel (BDG2, CC BY-SA 4.0), les deux dernières heures avant le 18 septembre 2017 :

```
timestamp,meter_reading,building_id,site_id,air_temperature,dew_temperature,sea_level_pressure,wind_direction,wind_speed,primaryspaceusage,sqm,yearbuilt,numberoffloors,precipDepth1HR,cloudCoverage
2017-09-17 22:00:00,421.6814,Panther_education_Jerome,Panther,24.4,20.0,1015.6,360.0,3.1,Education,11974.0,2009.0,,0.0,0.0
2017-09-17 23:00:00,424.4819,Panther_education_Jerome,Panther,23.9,20.6,1015.5,350.0,2.6,Education,11974.0,2009.0,,0.0,0.0
```

## Sortie

24 lignes ordonnées de 00:00 à 23:00 du jour `day`, colonnes `timestamp`, `building_id`,
`prediction`, `q10`, `q50`, `q90`, en kWh, avec `q10 ≤ q50 ≤ q90`.

`prediction` et les quantiles viennent de deux modèles : `prediction` sort de l'intervalle sur
2,10 % des heures de test. Ne pas supposer `q10 ≤ prediction ≤ q90` dans l'API ou les graphiques.

## Erreurs

| Situation | Comportement |
|---|---|
| Aucun champion | `LookupError` |
| Serveur MLflow arrêté | `mlflow.exceptions.MlflowException`, après plusieurs tentatives |
| Colonne absente, valeur négative, infinie ou texte, date invalide, plusieurs bâtiments, doublon, donnée postérieure à minuit, historique vide | `ValueError` avec message |
| Dernière mesure à plus de 24 h, moins de 168 h d'historique, bâtiment inconnu | prévision rendue avec un `UserWarning` : qualité dégradée |

## Durées mesurées (Linux, 4 cœurs)

Premier chargement environ 1 s. `forecast_day` avec 14 jours d'historique : médiane 0,15 s,
maximum 0,27 s sur 20 appels.

Après une promotion ou un rollback, rappeler `load_model()` : l'objet en mémoire ne change pas seul.
