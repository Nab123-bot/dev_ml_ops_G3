# Rapport — Sprints 7 & 8 : API FastAPI et Dashboard Streamlit (EnergyFlow AI)

## 1. Objectif
Mettre en place l'architecture applicative locale de la plateforme **EnergyFlow AI** :
- **Sprint 7** : API REST avec **FastAPI** intégrant le registre MLflow de l'équipe (`projet/monprojet/mlops/registry.py`).
- **Sprint 8** : Interface utilisateur interactive avec **Streamlit** consommant exclusivement l'API FastAPI.

## 2. Architecture mise en place
- `api/config.py` : configuration centralisée via `pydantic-settings` (`.env.example`).
- `api/schemas.py` : contrats d'entrée/sortie Pydantic (`HealthResponse`, `ReadyResponse`, `ModelInfoResponse`, `ModelMetricsResponse`, `PredictRequest`, `PredictResponse`, `BatchPredictRequest`).
- `api/services/model_service.py` : chargement du champion depuis `projet/monprojet/mlops/registry.py` avec gestion propre de l'indisponibilité (`HTTP 503`, `LookupError`).
- `api/services/prediction_service.py` : contrôle anti-fuite temporelle (`400`), validation d'unité (`422`), vérification des quantiles (`q10 <= q50 <= q90`).
- `api/main.py` : endpoints `/health`, `/ready`, `/model/reload`, `/model/info`, `/model/metrics`, `/model/schema`, `/buildings`, `/data/history`, `/predict`, `/predict/batch`.
- `frontend/api_client.py` & `frontend/app.py` : client HTTP et dashboard multi-pages (*Overview*, *Energy Analytics*, *Forecasting*, *Model Performance*, *Batch Prediction*, *Model Registry*).
- `tests/test_api.py` : 5 tests unitaires couvrant `/health`, `/ready` (503), `/predict` (503 sans modèle), fuite temporelle (400) et prédiction réussie (fixture).

## 3. Contraintes techniques rencontrées et résolues
- **Espace disque macOS** : projet déplacé sur le disque externe `/Volumes/Lexar/dev_ml_ops_G3` et `TMPDIR` redirigé vers `/Volumes/Lexar/tmp`.
- **Conflit NumPy / SciPy** : alignement sur `numpy<2` (`1.26.4`) et `scipy<1.14` (`1.13.1`).
- **Port 5000 occupé sur macOS (AirPlay Receiver)** : erreur `403` sur `/api/2.0/mlflow/model-versions/search`, résolue en lançant MLflow sur `http://127.0.0.1:5001`.
- **Chemin d'import du registre MLflow** : ajout prioritaire de `projet/` dans `sys.path` afin de charger `projet/monprojet/mlops/registry.py` à la place de l'ancien dossier `monprojet/` à la racine.

## 4. Résultats de validation
- **Tests automatisés** : `python -m pytest tests/test_api.py -v` → **5 passed**.
- **API FastAPI (`http://127.0.0.1:8000`)** :
  - `GET /health` → `200 OK`
  - `GET /ready` → `503 Service Unavailable` (`Modèle champion indisponible.`, normal sur une base MLflow locale vide sans champion promu)
  - Documentation interactive disponible sur `http://127.0.0.1:8000/docs`.
- **Dashboard Streamlit (`http://localhost:8501`)** : pages *Model Registry* et *Model Performance* opérationnelles avec gestion propre du code `HTTP 503`.
