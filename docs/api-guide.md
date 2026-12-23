# Guide API EnergyFlow AI

## Lancement

```powershell
python -m pip install -r requirements.txt
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Swagger est disponible sur `http://127.0.0.1:8000/docs`.

## Variables

Voir `.env.example` pour les variables FastAPI et MLflow.

## Endpoints

- `GET /health` : disponibilité du processus.
- `GET /ready` : disponibilité du champion chargé.
- `GET /model/info` : métadonnées du champion.
- `GET /model/metrics` : métriques validation/test.
- `GET /model/schema` : contrats d'entrée/sortie.
- `GET /buildings` : bâtiments connus du modèle.
- `GET /data/history` : historique filtré et paginé.
- `POST /predict` : prévision journalière de 24 heures.
- `POST /predict/batch` : lot limité à 50 demandes.
- `POST /model/reload` : rechargement contrôlé après promotion ou rollback.

## Contrat de prévision

Chaque point d'historique doit contenir `timestamp` et `meter_reading` ou `consumption`.
La date de prévision doit être strictement postérieure aux observations. Les données futures sont
refusées. Toute erreur du modèle est retournée sans trace interne.
