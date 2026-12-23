# Contrat OpenAPI — API EnergyFlow AI

Le contrat OpenAPI dynamique est généré par FastAPI à `/openapi.json`.

## Prévision unique

Corps `PredictRequest` :

```json
{
  "building_id": "Panther_education_Jerome",
  "forecast_date": "2017-09-18",
  "history": [
    {
      "timestamp": "2017-09-17T23:00:00",
      "meter_reading": 424.4819,
      "building_id": "Panther_education_Jerome"
    }
  ],
  "unit": "kWh"
}
```

La réponse contient 24 objets avec `timestamp`, `prediction`, `q10`, `q50`, `q90`,
`building_id`, `model_version` et `unit`.

## Prévision par lot

`POST /predict/batch` accepte `{ "requests": [...] }`, au maximum 50 demandes.
Chaque résultat conserve l'ordre et contient `index`, `status`, `data` ou `error`.
