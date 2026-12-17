# EnergyFlow AI - Data Engineering

Ce lot realise les sprints 1 et 2: acquisition, ingestion, nettoyage et validation des donnees energetiques BDG2. Il produit un Parquet exploitable par le lot Machine Learning et un rapport JSON calcule pendant l'execution.

## Installation Windows 11 / Python 3.12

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
