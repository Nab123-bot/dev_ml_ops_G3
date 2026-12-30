# Guide de déploiement local

Tout s'exécute sur un PC, sans service payant. Docker Desktop (WSL2) doit être démarré.
Toutes les commandes se lancent depuis `projet/`.

## 1. Première installation

```powershell
git clone https://github.com/MEEDamrane/dev_ml_ops_G3.git
cd dev_ml_ops_G3\projet
python scripts/init_env.py
```

`init_env.py` crée `.env` avec un jeton d'API et un mot de passe Grafana aléatoires. Ce fichier est ignoré
par Git. Il n'est jamais remplacé s'il existe déjà.

Les données, les modèles et le registre MLflow ne sont pas dans Git. Quatre possibilités :

- **Google Drive** (depuis un clone) : `python scripts/pull_data.py`
  (voir [dvc-guide.md](dvc-guide.md)).
- **Archive complète** (le plus simple) : extraire `energyflow-ai-complet.zip`. Elle contient le code, l'historique
  Git, les données et le registre. Il reste à lancer `init_env.py`.
- **Reprendre le champion existant** dans un clone : extraire `energyflow-registre-mlflow.zip` pour obtenir
  `projet/mlflow_data/mlflow.db` et `projet/mlflow_data/artifacts/`, puis récupérer les données avec
  `dvc pull` (voir [dvc-guide.md](dvc-guide.md)).
- **Tout reconstruire depuis BDG2** : voir la section 5.

## 2. Démarrer

```powershell
.\scripts\start_all.ps1              # tous les services, plafonds du profil 16 Go
.\scripts\start_all.ps1 -CoreOnly    # MLflow, API et Streamlit seulement
```

Si PowerShell refuse les scripts : `powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1`.

Commandes équivalentes, sans script :

```powershell
docker compose config
docker compose build
docker compose up -d                          # profil core
docker compose --profile monitoring up -d     # core et monitoring
```

Avec le `.env` généré, ces commandes appliquent aussi les plafonds de `docker-compose.16gb.yml` (variable
`COMPOSE_FILE`). Sans `.env`, ajouter `-f docker-compose.yml -f docker-compose.16gb.yml`.

Le profil **core** n'a pas de nom à préciser : il démarre toujours. Aucun entraînement n'est lancé au
démarrage.

| Service | Adresse | Variable de port |
|---|---|---|
| API (documentation interactive) | http://127.0.0.1:8000/docs | `API_PORT` |
| Streamlit | http://127.0.0.1:8501 | `STREAMLIT_PORT` |
| MLflow | http://127.0.0.1:5000 | `MLFLOW_PORT` |
| Prometheus | http://127.0.0.1:9090 | `PROMETHEUS_PORT` |
| Grafana (identifiants dans `.env`) | http://127.0.0.1:3000 | `GRAFANA_PORT` |

## 3. Vérifier

```powershell
.\scripts\check_services.ps1
python scripts/smoke_test.py --monitoring
python scripts/validate_project.py
docker compose ps
docker compose logs --tail 100
docker stats --no-stream
```

Les scripts Python demandent `pip install -r requirements-app.txt` dans un environnement Python 3.12.

## 4. Machine de 8 Go

Le profil core suffit pour une démonstration. Limiter la mémoire de WSL2 dans
`C:\Users\<vous>\.wslconfig`, puis exécuter `wsl --shutdown` :

```ini
[wsl2]
memory=4GB
```

L'entraînement (`pipeline`, `retrain`) est plafonné à 4 Go par le profil 16 Go : avec 8 Go de RAM, le
lancer de préférence hors Docker, comme décrit dans [installation-windows.md](installation-windows.md).

## 5. Travaux à la demande

```powershell
docker compose run --rm pipeline     # dvc repro : données BDG2, entraînement, enregistrement d'un candidat
docker compose run --rm pipeline python -m monprojet.mlops.promotion    # tests puis promotion manuelle
docker compose run --rm drift        # rapport de dérive et de performance
docker compose run --rm retrain      # plan de réentraînement (n'exécute rien sans --execute)
docker compose run --rm ml           # exécution d'origine de la personne 2, sorties dans docker-output/
```

Construire l'image de ces travaux une première fois : `docker compose build pipeline`.

Après une promotion ou un rollback, l'API garde l'ancien modèle jusqu'à son rechargement :

```powershell
$jeton = (Select-String .env -Pattern "^API_ADMIN_TOKEN=(.*)").Matches[0].Groups[1].Value
Invoke-RestMethod -Method Post http://127.0.0.1:8000/model/reload -Headers @{ "X-API-Key" = $jeton }
```

## 6. Où sont conservées les données

| Contenu | Emplacement |
|---|---|
| Données BDG2 et Parquet | `data/`, lu en lecture seule par l'API |
| Base SQLite, versions et artefacts MLflow | `mlflow_data/` (`MLFLOW_DATA_DIR`) |
| Cache DVC | `../.dvc/cache` |
| Prévisions journalisées, rapports, journal d'audit | `monitoring_data/` |
| Séries Prometheus, état Grafana | volumes Docker `prometheus_data` et `grafana_data` |

`docker compose down` conserve tout. **`docker compose down -v` supprime les volumes Prometheus et
Grafana** : ne pas l'utiliser pour un simple arrêt.

## 7. Pannes fréquentes

| Symptôme | Cause et solution |
|---|---|
| `/ready` répond 503, `Aucun champion promu` | Registre vide : section 1, ou pipeline puis promotion |
| `/ready` répond 503, registre injoignable | `docker compose logs mlflow`. L'API réessaie seule toutes les 30 s |
| `/buildings` répond 503 | `data/processed/energy_hourly.parquet` absent : `dvc pull` ou pipeline |
| Port déjà utilisé | Changer la variable de port dans `.env`. Arrêter `start_mlflow.ps1` s'il occupe 5000 |
| `GRAFANA_ADMIN_PASSWORD` demandé | `.env` absent : `python scripts/init_env.py` |
| Écriture refusée dans `mlflow_data` (Linux) | Mettre `APP_UID` et `APP_GID` de `.env` à `id -u` et `id -g` |
| Construction derrière un proxy d'entreprise | Fournir le certificat par le secret de construction `pip_ca` |

Ne pas faire tourner en même temps `start_mlflow.ps1` et le conteneur `mlflow` sur le même
`mlflow_data` : deux serveurs écriraient dans la même base SQLite.
