# Architecture finale

```mermaid
flowchart LR
  subgraph demande[À la demande]
    raw[(BDG2)] --> dvc[Pipeline DVC<br/>7 étapes]
    dvc --> cand[Candidat]
    cand --> promo{Critères<br/>et tests}
  end
  promo -->|alias champion| mlflow[(MLflow :5000<br/>SQLite et artefacts)]
  mlflow --> api[FastAPI :8000]
  parquet[(Parquet<br/>lecture seule)] --> api
  api --> ui[Streamlit :8501]
  api -->|prévisions| journal[(monitoring_data)]
  journal --> drift[Rapport de dérive<br/>et de performance]
  drift -->|motif| retrain[Réentraînement contrôlé]
  retrain --> dvc
  drift --> api
  api -->|/metrics| prom[Prometheus :9090]
  exp[blackbox, containers] --> prom
  prom --> graf[Grafana :3000]
```

## Conteneurs

| Service | Rôle | Démarrage | Réseaux |
|---|---|---|---|
| `mlflow` | registre et artefacts | core | backend |
| `api` | prévisions, métriques | core | backend, monitoring |
| `frontend` | interface, passe toujours par l'API | core | backend |
| `prometheus`, `grafana` | collecte, alertes, tableaux de bord | monitoring | monitoring |
| `blackbox`, `containers` | disponibilité, CPU et mémoire | monitoring | monitoring |
| `pipeline`, `drift`, `retrain`, `ml`, `prepare` | travaux ponctuels | à la demande | backend |

Prometheus et blackbox rejoignent aussi `backend` pour sonder Streamlit et MLflow.

## Choix et raisons

| Choix | Raison |
|---|---|
| `api/` et `frontend/` déplacés dans `projet/` | un seul contexte Docker, et plus de manipulation de `sys.path` |
| `monprojet/` inchangé | le champion est lié à l'empreinte de ce code : le modifier impose un réentraînement |
| API et entraînement avec les mêmes versions de bibliothèques | le modèle est un objet sérialisé ; un test compare les fichiers |
| Artefacts servis par MLflow (`mlflow-artifacts:`) | aucun chemin propre à un PC n'est enregistré |
| Champion chargé en tâche de fond, puis réessayé | `/health` répond même si MLflow tarde ; reprise sans intervention |
| Rechargement en échec : l'ancien modèle reste actif | une panne de MLflow ne coupe pas les prévisions |
| Une inférence à la fois dans l'API | la capture des avertissements de Python n'est pas sûre entre threads |
| Exécuteur de tâches de MLflow désactivé | il sert à l'évaluation de LLM et occupait environ 1,5 Go |
| Exporter de conteneurs maison plutôt que cAdvisor | cAdvisor 0.55.1 ne voit aucun conteneur avec le stockage containerd de Docker 29 |
| Ports sur 127.0.0.1 seulement | rien n'est joignable depuis le réseau |

## Sécurité

- `.env` n'est pas versionné. Seul le rechargement du modèle modifie l'état de l'API : il exige
  l'en-tête `X-API-Key`, et il est désactivé si aucun jeton n'est configuré.
- Requêtes limitées à 5 Mo, 50 demandes par lot et 2 208 heures d'historique. Entrées validées par Pydantic
  puis par le contrat du modèle.
- CORS fermé par défaut. Les erreurs internes ne révèlent ni adresse ni exception.
- Conteneurs sans privilège : UID 1000, `cap_drop: ALL`, `no-new-privileges`.
- **Exception :** `containers` lit le socket Docker en root. Cet accès équivaut à un accès administrateur à
  la machine. Le service n'envoie que des requêtes GET et n'a aucun port publié. Le retirer si ce risque
  n'est pas accepté : seuls les graphiques CPU et mémoire disparaissent.
- MLflow n'a pas d'authentification : ne jamais l'exposer au-delà de 127.0.0.1.

L'architecture détaillée de MLflow et DVC reste dans [mlops-architecture.md](mlops-architecture.md).
