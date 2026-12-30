# Architecture MLOps et contrats

```
BDG2 -> DVC (ingest..features) -> train.py -> MLflow (runs, registre)
                                     evaluate -> register (alias candidate)
                        promotion manuelle -> alias champion -> API
```

`monprojet/mlops/` : `tracking`, `registry`, `validation`, `promotion`, `rollback`,
`pipeline` (commandes DVC).

Modifications du code des autres lots, a faire relire :
`config.py` lit `params.yaml` ; `optimization.py` lit la graine et le nombre d'iterations ;
`predict.py` accepte un dossier de modele optionnel. Valeurs par defaut inchangees.

## Personne 4 (API)

Voir [le contrat d'integration](contrat-personne-4.md).

## Personne 5 (DevOps)

| Element | Valeur |
|---|---|
| Port | 5000, ecoute sur 127.0.0.1 |
| Volume persistant | `projet/mlflow_data/` (base SQLite et artefacts) |
| Autres volumes | `projet/data/`, `projet/models/`, remote DVC |
| Variables | `MLFLOW_TRACKING_URI`, `MLFLOW_EXPERIMENT_NAME`, `MLFLOW_MODEL_NAME` |
| Dependances | `requirements.txt` |
| Lancement | `scripts/start_mlflow.ps1`, puis `dvc repro` |
| Tests | `python -m pytest -v` (Git requis) |

Le serveur n'a pas d'authentification : ne pas l'exposer sur le reseau.
