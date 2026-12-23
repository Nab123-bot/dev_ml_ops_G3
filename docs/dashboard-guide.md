# Guide Dashboard Streamlit

## Lancement

```powershell
python -m streamlit run frontend/app.py --server.port 8501
```

Le dashboard communique uniquement avec FastAPI. Il ne charge jamais directement le registre ou
le modèle MLflow.

## Variables

- `API_BASE_URL` : URL FastAPI, par défaut `http://127.0.0.1:8000`.
- `MLFLOW_UI_URL` : lien configurable vers MLflow.

## Pages

Overview, Energy Analytics, Forecasting, Model Performance, Batch Prediction et Model Registry.
