# Fiche du modèle EnergyFlow AI

La forêt aléatoire prévoit la consommation électrique horaire en kWh pour 24 heures à partir de minuit local. Trois LightGBM fournissent Q10, Q50 et Q90. Usage prévu pour la planification des bâtiments Panther disposant d'un historique horaire. Les performances sur un nouveau site, une autre énergie ou avec des compteurs retardés restent inconnues.

## Reproduction depuis projet

Utiliser Python 3.12 sous Windows. Sur le poste de validation, l'interpréteur local est `.\.venv\cpython\tools\python.exe`. Pour une installation standard dans un environnement activé, exécuter les commandes suivantes.

```powershell
python -m pip install -r requirements.txt
python scripts/download_data.py
python scripts/prepare_data.py
python -m monprojet.features
python scripts/run_eda.py
python -m monprojet.train
python -m monprojet.evaluate
python -m pytest -v
```

Le périmètre par défaut est de dix bâtiments. La version des données correspond au SHA-256 a880ba7c8fc808d8c8f8f66aafa3066760b05a02e9267cb08d2878d1da888f15 du Parquet préparé. Graine 42. La version XGBoost 3.4.1 a été validée sous Windows avec Python 3.12.10. Le fichier forecast_daily.parquet contient les 24 sorties par jour et par bâtiment, y compris aux heures sans mesure. Conserver un nouveau test indépendant pour toute nouvelle itération de sélection.

## Exemple applicatif

```python
import pandas as pd
from monprojet.data import load_data
from monprojet.predict import forecast_day

data = load_data()
day = pd.Timestamp("2017-09-18")
history = data[(data.building_id == "Panther_education_Jerome") & (data.timestamp < day)]
print(forecast_day(history, day))
```

Entrée au format du Parquet pour un seul bâtiment. Fournir au moins une semaine si possible. Les dates dupliquées ou futures et l'historique sans mesure sont refusés. La sortie comprend timestamp, building_id, prediction, q10, q50 et q90. L'intervalle central est estimé sur la population et ne garantit pas la couverture de chaque bâtiment.

Le fichier local `models/model.joblib` inclut le prétraitement. Sa méthode predict reçoit uniquement les colonnes préparées de `feature_schema.json`. Les retards sont calculés en amont selon le [dictionnaire](feature_dictionary.md). Les trois pipelines probabilistes sont dans `quantiles.joblib`. Les fichiers metrics.json, comparison.csv, best_params.json, model_metadata.json et predictions_test.parquet complètent les artefacts locaux. Les tests utilisent un répertoire temporaire indépendant.

Voir les [résultats et limites](choix-modele.md).
