# Gouvernance du modèle

## Traçabilité

| Élément | Où le vérifier |
|---|---|
| Provenance des données | Building Data Genome Project 2, URL et SHA-256 officiels dans `monprojet/config.py` |
| Version des données | `dvc.lock`, et tag `data_sha256` de chaque version du modèle |
| Version du code | tags `code_sha256` et commit Git de chaque run MLflow |
| Paramètres et critères | `params.yaml`, versionné |
| Version du modèle | registre MLflow, `EnergyFlow-Forecaster`, alias `champion` et `candidate` |
| Décisions de promotion et de rollback | tags du modèle dans MLflow, `reports/decisions.jsonl` |
| Réentraînements | `monitoring_data/journal/retraining.jsonl` |
| Prévisions rendues | `monitoring_data/predictions/`, avec la version du modèle |

Un modèle dont les données n'ont pas l'empreinte officielle est marqué `non-BDG2` et ne peut pas être promu.

## Critères d'acceptation

Ils viennent de `params.yaml`, et s'appliquent à la validation **et** au test :

- gain en MAE d'au moins 10 % sur la baseline saisonnière ;
- couverture de l'intervalle Q10-Q90 entre 75 % et 85 % ;
- aucun croisement de quantiles ;
- artefacts complets, évaluation documentée, code identique à celui de l'entraînement ;
- suite de tests réussie.

Le réentraînement ajoute un critère : sur les mêmes heures, le candidat ne doit pas être moins bon que le champion.

## Stratégie de réentraînement

```text
rapport de dérive ou de performance -> motif -> validation des données -> entraînement
-> candidat MLflow -> comparaison avec le champion -> tests -> promotion ou rejet
```

| Motif | Action |
|---|---|
| Dérive des données seule | surveiller et chercher la cause. Le programme la signale comme motif, un humain décide |
| Performance dégradée, confirmée sur au moins 168 heures réelles | préparer un réentraînement |
| Couverture hors critères | préparer un réentraînement |
| Nouvelles données BDG2 | `--reason "..."` |

```powershell
docker compose run --rm retrain                                                 # plan seulement
docker compose run --rm retrain python -m monitoring.retraining --execute           # candidat, sans promotion
docker compose run --rm retrain python -m monitoring.retraining --execute --promote # promotion si tout passe
```

- Rien n'est planifié ni déclenché automatiquement. `--execute` et `--promote` sont deux décisions distinctes.
- Une étape en échec arrête la chaîne. Le champion en service ne change pas.
- Sans données ni code nouveaux, DVC ne réentraîne rien et la commande le dit : relancer le même
  entraînement ne corrige pas une dérive.
- Déposer les nouvelles sources dans `data/raw/` et mettre à jour les empreintes officielles, avec l'accord
  de la personne 1.

## Rollback

```powershell
docker compose run --rm retrain python -m monprojet.mlops.rollback --list
docker compose run --rm retrain python -m monprojet.mlops.rollback --version 2
```

Puis recharger l'API (commande dans [deployment-guide.md](deployment-guide.md)) et vérifier la version dans
`/ready`. Seule une version déjà approuvée peut être restaurée.

## Responsabilités

| Rôle | Décide de |
|---|---|
| Data Engineering (sprints 1-2) | sources, empreintes, règles de qualité |
| Machine Learning (sprints 3-4) | variables, algorithmes, recherche d'hyperparamètres |
| MLOps (sprints 5-6) | registre, promotion, rollback |
| API et interface (sprints 7-8) | contrat d'entrée et de sortie, affichage |
| DevOps et monitoring (sprints 9-10) | déploiement, alertes, déclenchement proposé du réentraînement |
| Équipe entière | critères d'acceptation, fusion dans `main` |

La personne qui propose un candidat ne devrait pas être la seule à l'approuver.

## Limites et risques

| Limite | Conséquence |
|---|---|
| Dix bâtiments, période 2016-2017 | aucune garantie sur d'autres bâtiments, pays ou années |
| Variables absentes : occupation, jours fériés | le modèle est moins bon que la baseline saisonnière du 23 au 31 décembre 2017 |
| Météo décalée de 24 heures | une rupture météo brutale n'est pas anticipée |
| Q10-Q90 | intervalle de 80 % en moyenne, pas une garantie heure par heure |
| Modèles sérialisés par joblib | charger un modèle inconnu peut exécuter du code : ne charger que notre registre |
| MLflow sans authentification | registre modifiable par toute personne ayant accès au PC |
| Registre local à un PC | à sauvegarder : copier `mlflow_data/`, conteneurs arrêtés |

Usage prévu : aide à la planification énergétique. Ne pas l'utiliser pour piloter un équipement de sécurité ni
pour facturer. Les données concernent des bâtiments, pas des personnes. Une consommation horaire peut toutefois
révéler l'occupation d'un petit bâtiment : ne pas publier de nouvelles données sans l'accord de leur propriétaire.
