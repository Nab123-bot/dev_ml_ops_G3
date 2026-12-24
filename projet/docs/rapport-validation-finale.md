# Rapport de validation finale

23 décembre 2026. Branche `feature/devops-monitoring`. Contrôle : `python scripts/validate_project.py`.

**Conclusion.** Les dix sprints fonctionnent ensemble sous Linux et sur un PC Windows 10 de 8 Go. **Le projet n'est pas
encore terminé** : deux critères restent à vérifier par l'équipe.

1. Démarrer la pile sur un PC Windows 11 de 16 Go.
2. Relire la branche à cinq, puis la fusionner dans `main`.

La [CI est verte sur GitHub](https://github.com/MEEDamrane/dev_ml_ops_G3/actions/runs/51212926277) : contrôles, 184 tests, couverture de 98 %, images et démarrage.

Les résultats marqués « rapport » viennent des documents de l'équipe. Les autres ont été reproduits le 23 décembre.

| Sprint | Responsable | Fonctionnalités et livrables | Vérification | Statut |
|---|---|---|---|---|
| 1. Conception, audit | Personne 1 | `audit.md`, `etude-de-conception.md`, `data_contract.md` | Lecture seule | validé (rapport) |
| 2. Ingestion, qualité | Personne 1 | `ingestion`, `cleaning`, `validation`, Parquet | 140 754 lignes, 10 bâtiments. `dvc status` à jour. Tests verts | validé |
| 3. Variables, EDA | Personne 2 | `features`, `eda`, découpage temporel | Tests anti-fuite verts | validé |
| 4. Modèles, quantiles | Personne 2 | `train`, `evaluate`, `model_card.md` | Gain 15,07 % (≥ 10 %), couverture 80,28 % (75-85 %), aucun croisement | validé, faiblesse fin décembre |
| 5. MLflow | Personne 3 | registre, promotion, rollback | Champion v2 relu. Promotion et rollback réels en copie isolée | validé |
| 6. DVC | Personne 3 | `dvc.yaml`, `dvc.lock` | `dvc pull` de 18 fichiers, pipeline exécuté dans Docker | validé, stockage local à un PC |
| 7. API | Personne 4 | `api/` | Erreur 500 avec le vrai modèle corrigée. Contrat testé | validé après correction |
| 8. Interface | Personne 4 | `frontend/` | Toutes les pages testées. Prévision réelle vue à l'écran | validé après correction |
| 9. Docker, CI/CD, qualité | Personne 5 | `docker/`, Compose, `ci.yml`, `scripts/`, tests | 184 tests, couverture 98 %, démarrage depuis une copie propre | validé sous Linux, Windows 10 et sur GitHub. Windows 11 à faire |
| 10. Monitoring, gouvernance | Personne 5 | `monitoring/`, tableaux de bord, alertes, réentraînement | Dérive et performance réelles, pannes, rollback | validé sous Linux et Windows 10 |

Détail des mesures : [rapport-sprints-9-10.md](rapport-sprints-9-10.md). Détail des sprints 5 et 6 :
[rapport-sprints-5-6.md](rapport-sprints-5-6.md).

## Anomalies restantes

| Anomalie | Gravité | Responsable proposé |
|---|---|---|
| Modèle moins bon que la baseline du 23 au 31 décembre 2017 | importante | Personne 2 : étudier une variable de vacances |
| Dix bâtiments d'un seul site (Panther) | importante | Personnes 1 et 2 |
| Stockage DVC et registre MLflow sur un seul PC | moyenne | Équipe : choisir un dossier partagé |
| Deux failles de dépendances sans correctif | faible ici | Personne 5 : suivre `pip-audit` |
| Accès au socket Docker par l'exporter de conteneurs | faible en local | Personne 5 |
| Dette de style et de types dans `monprojet/`, ignorée par configuration | faible | Personnes 1 à 3, au prochain réentraînement |

## Avant la fusion dans `main`

Cette branche retire de Git `projet/energyflow-mlops/` (copie en double), les données, les modèles et la base
MLflow. **Après la fusion, `git pull` supprimera ces fichiers chez les autres membres.** Chacun doit d'abord copier
`projet/mlflow_data/` ailleurs, puis récupérer les données avec `dvc pull` ou l'archive du projet.

## Reproduire depuis un environnement propre

```powershell
git clone https://github.com/MEEDamrane/dev_ml_ops_G3.git
cd dev_ml_ops_G3
git switch feature/devops-monitoring
cd projet
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-app.txt
python -m pytest
# Copier mlflow_data/ et data/ depuis l'archive du projet, puis :
.\scripts\start_all.ps1 -Build
python scripts/replay_predictions.py --start 2017-12-01 --end 2017-12-31
docker compose run --rm drift python -m monitoring.drift.report --current-start 2017-12-01
python scripts/validate_project.py
```
