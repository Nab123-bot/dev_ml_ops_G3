# EnergyFlow AI

Prévision de la consommation électrique horaire de bâtiments, 24 heures à l'avance, avec intervalle Q10-Q90.
Données réelles Building Data Genome Project 2. API FastAPI, interface Streamlit, registre MLflow, pipeline DVC,
monitoring Prometheus et Grafana. Tout fonctionne en local.

## Télécharger les données et le registre

Les données et le registre MLflow ne sont pas dans Git. Ils sont dans le
[dossier Google Drive du projet](https://drive.google.com/drive/folders/1LPvMJiizJBXtKkmrscFd0uGjjQGl4O0H), en lecture libre
(environ 350 Mo). Depuis `projet/`, environnement Python activé :

```powershell
pip install -r requirements.txt
python scripts/pull_data.py
```

Le script télécharge les fichiers sans compte Google, vérifie leurs empreintes, puis lance `dvc pull`, qui remplit
`data/`, `models/`, `mlflow_data/` et `reports/raw_validation.json`. Ensuite, `dvc pull` seul suffit pour les restaurer.
Le lancer avant de démarrer MLflow ou Docker. Détails : [guide DVC](docs/dvc-guide.md).

## Démarrage rapide

Prérequis : Docker Desktop (WSL2), Python 3.12, et les données téléchargées (section précédente).

```powershell
python scripts/init_env.py
.\scripts\start_all.ps1
```

Streamlit : http://127.0.0.1:8501. API : http://127.0.0.1:8000/docs. Grafana : http://127.0.0.1:3000.

| Besoin | Document |
|---|---|
| Installer, démarrer, dépanner | [Guide de déploiement](docs/deployment-guide.md) |
| Comprendre l'ensemble | [Architecture finale](docs/architecture-finale.md) |
| Surveiller, lire les alertes | [Guide de monitoring](docs/monitoring-guide.md) |
| Réentraîner, promouvoir, revenir en arrière | [Gouvernance](docs/gouvernance.md) |
| Présenter le projet | [Guide de démonstration](docs/guide-demonstration.md) |
| Résultats et limites | [Validation finale](docs/rapport-validation-finale.md) |
| État des dix sprints | [Suivi](docs/sprint-status.md) |

Développement : `pip install -r requirements-app.txt`, puis `python -m pytest`, `ruff check .` et
`mypy monprojet api monitoring`.

## Data Engineering (sprints 1 et 2)

Ce lot realise les sprints 1 et 2: acquisition, ingestion, nettoyage et validation des donnees energetiques BDG2. Il produit un Parquet exploitable par le lot Machine Learning et un rapport JSON calcule pendant l'execution.

### Installation Windows 11 / Python 3.12

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Pipeline

```powershell
python scripts/download_data.py
python scripts/prepare_data.py
python -m pytest -v
```

Le telechargement officiel represente environ 195 Mo. Les fichiers sont places dans `data/raw/` et ignores par Git. La preparation choisit par defaut les 10 premiers identifiants du fichier d'electricite, de maniere deterministe. Pour choisir un autre perimetre dans PowerShell:

```powershell
$env:BDG2_BUILDING_LIMIT = "25"
# ou une liste exacte:
$env:BDG2_BUILDINGS = "Bear_education_Aldo,Bear_education_Bert"
python scripts/prepare_data.py
```

## Sorties

- `data/raw/`: fichiers officiels non modifies.
- `data/interim/electricity_harmonized.parquet`: mesures au format long.
- `data/processed/energy_hourly.parquet`: mesures, metadonnees et meteo validees.
- `data/processed/quality_report.json`: volumes, lacunes, anomalies, periode, batiments, jointures et duree.

La cible est `meter_reading`. Le rapport de conception demande une consommation horaire en kWh; l'unite doit rester controlee par site avant toute comparaison inter-batiments. Les horodatages BDG2 sont en heure locale.

## Acquisition manuelle de secours

Si GitHub LFS est indisponible, telecharger la version BDG2 v1.0 (DOI `10.5281/zenodo.3887306`) et placer exactement `electricity_cleaned.csv`, `metadata.csv` et `weather.csv` dans `data/raw/`.

## Documentation

Consulter `docs/audit.md`, `docs/data_dictionary.md`, `docs/data_contract.md` et `docs/sprint-status.md`. Les modules de modelisation existants sont conserves; leur execution exige d'abord le Parquet prepare.

## Docker · EnergyFlow ML

Depuis `projet/`, démarrer Docker Desktop en mode conteneurs Linux. Docker Compose construit une image Python 3.12 pour CPU. La première construction nécessite Internet.

```powershell
docker compose build ml
docker compose run --rm ml python -m pytest -q
```

Les tests utilisent des données temporaires. Si `data/processed/energy_hourly.parquet` manque, lancer la préparation existante. Cette commande télécharge BDG2 et régénère les fichiers préparés dans `data/`.

```powershell
docker compose run --rm prepare
```

Avec le Parquet présent, exécuter les variables temporelles, le notebook, l'entraînement et l'évaluation en une commande.

```powershell
docker compose run --rm ml
```

Le service `ml` lit `data/` en lecture seule. Les modèles et prédictions restent dans `docker-output/models/`. Le notebook exécuté, les figures et les rapports se trouvent dans `docker-output/artifacts/`. Une nouvelle exécution actualise ces sorties Docker. Les résultats Windows restent séparés.

Pour relancer uniquement l'évaluation après entraînement, utiliser `docker compose run --rm ml python -m monprojet.evaluate`. Reconstruire l'image après une modification du code ou des dépendances. Aucun port réseau n'est à ouvrir.

## MLOps (sprints 5 et 6)

```powershell
.\scripts\setup_dvc.ps1
.\scripts\start_mlflow.ps1     # terminal separe
dvc repro
python -m monprojet.mlops.promotion
```

Voir [installation Windows](docs/installation-windows.md), [MLflow](docs/mlflow-guide.md),
[DVC](docs/dvc-guide.md), [architecture](docs/mlops-architecture.md),
[contrat de l'API](docs/contrat-personne-4.md) et [rapport des sprints](docs/rapport-sprints-5-6.md).
