# Rapport des tests · 22 décembre 2026

Environnement : Linux, Python 3.12.3, 4 cœurs, 16 Go, MLflow 3.19.0, DVC 3.67.1, données BDG2 officielles.

| Vérification | Résultat |
|---|---|
| Tests existants avant modification | 44/44 |
| Tests après modification | 66/66 (les 44 d'origine, inchangés, et 22 nouveaux) |
| `dvc repro` sur BDG2 | 7 stages réussis en 2 min 07 s |
| `dvc status` ensuite | à jour |
| Deux exécutions, mêmes données et paramètres | voir ci-dessous |
| `dvc push`, puis `dvc pull` dans un clone vierge | 18 fichiers, empreintes identiques, `dvc status` à jour |
| Autre version des données (5 bâtiments), puis retour | Parquet d'origine restauré à l'identique |
| Hyperparamètre modifié | `train` signalé, préparation conservée |
| Promotion de la version 1 | refusée : code modifié depuis l'entraînement |
| Promotion de la version 2 | acceptée, 12 contrôles sur 12 |
| Redémarrage du serveur (port 5000, SQLite) | versions, alias et artefacts conservés |
| Rechargement des versions 1 et 2 | réussi |
| Artefacts du registre comparés à `models/` | empreintes identiques |
| Rollback | réussi sur registre de test isolé, à travers un serveur HTTP |
| Mémoire maximale de `dvc repro` | 961 Mo (processus et enfants) |
| Mémoire du serveur MLflow | environ 2,0 Go avec un worker, 2,6 Go par défaut |

## Reproductibilité

Entre les versions 1 et 2, seul le code MLOps a changé (type du numéro de version).

- Identiques octet pour octet : données préparées, `features.parquet`, `model.joblib`,
  `quantiles.joblib`, `predictions_test.parquet`, `forecast_daily.parquet`, `evaluation.json`.
- Différents : `comparison.csv`, `metrics.json`, `model_metadata.json` (durées), `mlflow_run.json`
  et `decision.json` (identifiants).

Écart des métriques : zéro sur la même machine. Entre plateformes, voir XGBoost dans
[le rapport d'évaluation](rapport-evaluation.md).

## Défauts trouvés et corrigés

- `config.py`, `pipeline.py` et les paramètres MLflow n'étaient pas suivis par tous les stages :
  modifier `config.py` laissait DVC « à jour ».
- À travers le serveur HTTP, `champion.version` était une chaîne et non un entier. Les tests
  sur SQLite ne le voyaient pas ; un test avec un vrai serveur a été ajouté.
- `forecast_day` acceptait une consommation négative ou des horodatages décalés de 30 minutes.
- Sous Windows, des fins de ligne CRLF auraient changé les empreintes de `dvc.lock` : `.gitattributes`
  impose LF.
- Le test DVC de bout en bout échouait sous Windows : chemins de plus de 260 caractères et cache en
  lecture seule. Son dossier temporaire et son nettoyage ont été corrigés, ses assertions sont inchangées.

## Windows 10

Windows 10 Pro 10.0.19045, PowerShell 5.1, Python 3.12.10, 8 Go de RAM. **Windows 11 reste à vérifier.**

| Vérification | Résultat |
|---|---|
| `start_mlflow.ps1` : démarrage, port occupé refusé, persistance SQLite | réussi |
| `setup_dvc.ps1`, puis `dvc push` et `dvc pull` dans un clone temporaire | réussi, 4 fichiers comparés identiques |
| `dvc repro` sur BDG2 | réussi, `evaluation.json` et Parquet identiques à Linux |
| Tests | 65/66, puis 66/66 après correction du test |
| Promotion | refusée tant qu'un test échouait, puis acceptée, 12 contrôles sur 12 |
| Alias `champion` après redémarrage | conservé |
| `example_forecast.py` | 24 heures, 0,57 s |
| Mémoire maximale | 850 Mo pour une étape, 571 Mo pour le serveur |
