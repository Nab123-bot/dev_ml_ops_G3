# Compte rendu · TP7 : intégration continue, surveillance et déploiement

**Groupe :** à renseigner  ·  **Membres :** à renseigner  ·  **Date :** 3 décembre 2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP7.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).

---

## 1. Mise en place (dans `TP/TP7`)

Où se trouve votre fichier `ci.yml` dans le dépôt (chemin complet depuis la racine) ?

`.github/workflows/ci.yml`

Dernière ligne de `python -m pytest` après la mise en place :

```
5 failed, 45 passed, 4 warnings in 12.24s
```

## 2. Sprint 1 : le fichier ci.yml

Votre fichier `ci.yml` (les deux jobs) :

```yaml
# Intégration continue de MaintAI (TP7).
# GitHub ne lit ce fichier qu'à la racine du dépôt : .github/workflows/ci.yml
# À chaque push sur main et à chaque pull request : lint, entraînement, tests, image Docker.
# À chaque tag v* (v0.5.0, v0.5.1...) : l'image est en plus publiée sur ghcr.io.

name: ci

on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:

defaults:
  run:
    working-directory: TP7

jobs:
  test:
    runs-on: ubuntu-latest             # une machine Linux neuve, prêtée par GitHub
    steps:
      - uses: actions/checkout@v5      # 1. récupérer le code du commit
      - uses: actions/setup-python@v6  # 2. installer Python, comme sur nos PC
        with:
          python-version: "3.11"
          cache: pip
          cache-dependency-path: TP7/requirements.txt
      - run: python -m pip install -r requirements.txt
      - run: python -m pip install -e .
      - run: ruff check maintai tests ui
      - run: python -m maintai.dataset
      - run: python -m maintai.train
      - run: python -m pytest
      - uses: actions/upload-artifact@v6       # 7. le modèle produit, téléchargeable depuis la page du run
        with:
          name: maintai-modele
          path: |
            TP7/models/
            TP7/data/sensors.csv

  image:
    needs: test
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    steps:
      - uses: actions/checkout@v5
      - run: docker build -t maintai:ci .
      - name: Publier l'image (tags v* seulement)
        if: startsWith(github.ref, 'refs/tags/v')
        run: |
          IMAGE=ghcr.io/${GITHUB_REPOSITORY_OWNER,,}/maintai:${GITHUB_REF_NAME}
          echo "${{ secrets.GITHUB_TOKEN }}" | docker login ghcr.io -u "${{ github.actor }}" --password-stdin
          docker tag maintai:ci "$IMAGE"
          docker push "$IMAGE"
          echo "Image publiée : $IMAGE"
```

Le premier run de la pull request :

| Question | Réponse |
|---|---|
| lien du run (onglet Actions) | [Premier run](https://github.com/HB642802y/Session09-tp7/actions/runs/47091553569) |
| durée | 72 s |
| étape en échec | `python -m pytest` |
| étapes et job « skipped » | Dépôt de l’artefact, nettoyage de setup-python, job `image` |
| tests en échec (journal de l'étape rouge) | 5 tests de `test_monitoring.py` : journal des requêtes, compteurs, journal des prédictions, dérive par variable, code de sortie |

**Piège.** Avec `ci.yml` resté dans `TP/TP7/.github/workflows/`, que montre l'onglet Actions ? Pourquoi ?

GitHub Actions ne découvre les workflows que dans `.github/workflows/` à la racine du dépôt. Ce workflow imbriqué n’apparaît donc pas dans Actions.

Pourquoi ne faut-il pas fusionner une pull request rouge ?

Une PR rouge peut introduire une régression sur `main` et bloquer la construction ou la publication de la prochaine version.

## 3. Sprint 2 : surveiller

Trois lignes de `docker compose logs api` :

```
api-1 | 2026-12-03 20:48:34,831 INFO POST /v1/predict 200 3.1 ms
api-1 | 2026-12-03 20:48:34,835 INFO POST /v1/predict 200 3.4 ms
api-1 | 2026-12-03 20:48:35,949 INFO GET /stats 200 1.0 ms
```

Réponse de `GET /stats` après vos essais :

```
{"requests":101,"errors":0,"mean_latency_ms":3.5,"by_status":{"200":101}}
```

| Relevés envoyés | Commande | Sortie de `python -m maintai.drift` (variable, écart) | Code de sortie |
|---|---|---|---|
| normaux | `simulate --key ...` | 50 relevés, température 0,02, aucune dérive | 0 |
| puis plus chauds | `simulate --key ... --hotter 15 --seed 2` | 100 relevés cumulés, dérive de température de 0,76 écart-type | 1 |

Le run de la pull request après le sprint 2 : lien, durée, résultat.

[Run Sprint 2](https://github.com/HB642802y/Session09-tp7/actions/runs/47097294918) · 161 s, réussi.

## 4. Sprint 3 : publier et déployer

L’[exécution du tag v0.5.0](https://github.com/HB642802y/Session09-tp7/actions/runs/47102981036) a validé les tests et la construction Docker. La première tentative de publication a reçu `denied` de GHCR. La relance a publié l’image après l’ajout du droit Write pour le dépôt dans les paramètres du package. L’artefact `maintai-modele` de ce run a été extrait dans le dossier de déploiement.

Sur le PC de déploiement, l’archive `maintai-modele.zip` téléchargée depuis GitHub Actions a été décompressée dans `maintai-prod`. Le modèle est stocké dans `maintai-prod/models/model.joblib` et le dataset dans `maintai-prod/data/sensors.csv`. Le fichier `.env` sélectionne l’image GHCR et `compose.yaml` monte les dossiers du modèle et du dataset en lecture seule dans le conteneur API.

Commandes exécutées depuis `maintai-prod` dans PowerShell.

```powershell
docker compose pull
docker compose up -d
docker compose ps
Invoke-RestMethod http://localhost:8000/health
docker compose exec -T api sh -c 'python -m maintai.simulate --key "$MAINTAI_API_KEY" --hotter 15'
docker compose exec -T api python -m maintai.drift
```

L’API a répondu `{"status":"ok","model_loaded":true}` sur le port 8000. Le contrôle de santé de Streamlit a répondu `ok` sur le port 8501.

Le nom complet de l'image publiée (dernière ligne de l'étape « Publier l'image ») :

```
ghcr.io/hb642802y/maintai:v0.5.0
```

Services observés avec `docker compose ps` sur le PC de déploiement (prénom du membre à renseigner).

```
NAME                 IMAGE                              SERVICE   STATUS   PORTS
maintai-prod-api-1   ghcr.io/hb642802y/maintai:v0.5.0   api       Up       0.0.0.0:8000->8000/tcp
maintai-prod-ui-1    ghcr.io/hb642802y/maintai:v0.5.0   ui        Up       0.0.0.0:8501->8501/tcp
```

| Essai | Adresse ou lieu d’exécution | Réponse |
|---|---|---|
| `GET /health` | `http://192.168.11.106:8000/health` | Réponse confirmée depuis un autre PC |
| l'interface Streamlit | `http://192.168.11.106:8501` | Interface accessible depuis un autre PC |
| `simulate --url ... --hotter 15` | Conteneur API sur le poste de déploiement | 50 relevés envoyés, 16 alertes |

Sortie de `docker compose exec api python -m maintai.drift` sur le PC de déploiement :

```
150 relevés reçus, comparés à 5000 relevés d'entraînement
  temperature_c    écart  1.48   DÉRIVE
  vibration_mm_s   écart  0.06   ok
  load_pct         écart  0.02   ok
  runtime_hours    écart  0.12   ok
```

La commande de dérive a renvoyé le code `1`. Les 50 relevés de la dernière simulation se sont ajoutés aux 100 relevés chauds des essais précédents.

Pourquoi l'écart de `temperature_c` est-il plus grand ici qu'au sprint 2, pour des relevés aussi chauds ?

Au sprint 2, les relevés normaux restent dans le journal lorsque les relevés chauds s’y ajoutent. La moyenne du lot mixte se rapproche donc de la moyenne de référence. Ici, les 150 relevés du journal provenaient de simulations chaudes.

Mise à jour puis retour arrière :

| Étape | Valeur de `MAINTAI_IMAGE` | Version affichée dans `/docs` | Durée |
|---|---|---|---|
| version 1 | `ghcr.io/hb642802y/maintai:v0.5.0` | 0.5.0 | |
| version 2 | `ghcr.io/hb642802y/maintai:v0.5.1` | 0.5.1 | 32,4 s, téléchargement compris |
| retour arrière | `ghcr.io/hb642802y/maintai:v0.5.0` | 0.5.0 | 3,9 s, image en cache |

La version a été lue dans le schéma utilisé par `/docs`. À chaque changement, `/health` a confirmé le chargement du modèle correspondant et Streamlit a répondu. [Run de publication v0.5.1](https://github.com/HB642802y/Session09-tp7/actions/runs/47199646922)

Que faut-il sur le PC de déploiement ? Qu'est-ce qui n'y est **pas** ?

Il faut Docker et Compose, un accès à l’image GHCR, le fichier Compose, le `.env` et les artefacts du run de la version. Python, les dépendances et le code d’exécution sont dans l’image. Le poste n’a besoin ni d’une installation Python ni d’un clone du dépôt.

## 5. Comparaison : MLflow + Docker + GitHub Actions, Kubeflow, Azure ML

Une page au plus. Complétez le tableau avec la démonstration et vos lectures.

| Critère | Notre chaîne (MLflow, DVC, Docker, Actions) | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | GitHub Actions pour la CI, Docker Compose sur le poste cible | Cluster Kubernetes | Espace de travail Azure et ressources de calcul |
| Ce qu'il faut installer ou payer | Docker sur le poste cible, ressources CI et stockage | Cluster, stockage et administration | Calcul, stockage et services Azure consommés |
| Suivi des expériences | Paramètres, métriques et artefacts dans MLflow | Expériences, exécutions et artefacts Kubeflow Pipelines | Suivi MLflow dans l’espace de travail |
| Pipeline d'entraînement planifié | GitHub Actions avec un déclencheur planifié à configurer | Exécutions récurrentes de Kubeflow Pipelines | Planification des jobs de pipeline |
| Mise en service du modèle | FastAPI et Streamlit avec Compose, image dans GHCR | KServe sur Kubernetes | Points de terminaison managés en ligne ou batch |
| Surveillance | `/health`, `/stats`, journaux et commande de dérive | Observabilité du cluster et instrumentation du service | Collecte des prédictions et surveillance du modèle à configurer |
| Quand ça vaut la complexité | Petit projet avec une équipe qui exploite un seul déploiement | Plusieurs équipes ou workflows sur un cluster partagé | Besoin de services managés et budget Azure |

Pour MaintAI aujourd'hui, que recommandez-vous, et à partir de quand changeriez-vous d'avis ?

Conserver la chaîne actuelle pour un seul modèle et un seul poste. Réévaluer Kubeflow si plusieurs équipes partagent déjà un cluster et planifient leurs entraînements, ou Azure ML si le projet doit exploiter des endpoints managés et une surveillance centralisée.

[Kubeflow](https://www.kubeflow.org/docs/components/central-dash/overview/) · [Planification Azure ML](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-schedule-pipeline-job) · [Déploiement MLflow sur Azure](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-deploy-mlflow-models) · [Collecte Azure ML](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-collect-production-data)

## 6. Décision : l'ADR 006

Dans `docs/adr/006-deploiement.md` : comment l'image et le modèle arrivent sur le PC de déploiement, et comment revenir en arrière. Résumez en deux phrases :

GitHub Actions publie l’image dans GHCR et conserve le modèle et le dataset dans l’artefact du même run. Pour revenir en arrière, le poste sélectionne l’image précédente dans `.env`, restaure ses artefacts si nécessaire et relance Docker Compose. [ADR 006](docs/adr/006-deploiement.md)

## 7. Questions de compréhension

1. Intégration continue : que vérifie-t-elle, et que ne vérifie-t-elle pas ?
   Elle vérifie le lint, la génération des données, l’entraînement, les tests automatisés et la construction de l’image. La disponibilité du service sur le réseau de déploiement et la qualité réelle des prédictions nécessitent des mesures sur ce poste et sur des données représentatives.
2. Pourquoi l'image n'est-elle publiée que pour un tag `v*`, et pas à chaque push ?
   Le tag associe l’image publiée à une version explicite et permet de sélectionner la même version pour un déploiement ou un retour arrière.
3. Le mot de passe de ghcr.io n'apparaît nulle part dans `ci.yml`. D'où vient-il ?
   GitHub Actions fournit `GITHUB_TOKEN` au workflow. L’étape de publication le transmet à Docker par l’entrée standard, avec le droit `packages: write`.
4. `/health` répond `ok` mais les prédictions sont fausses. Lequel des trois niveaux de surveillance peut le voir ?
   La surveillance du modèle peut alerter sur un changement de distribution des entrées. Pour confirmer que les prédictions sont fausses, il faut les comparer à des pannes réellement observées.

## 8. Le rendu Git

- Pull requests du [Sprint 2](https://github.com/HB642802y/Session09-tp7/pull/1), de la [version 0.5.1](https://github.com/HB642802y/Session09-tp7/pull/2) et du [compte rendu](https://github.com/HB642802y/Session09-tp7/pull/3).
- La CI est verte sur les trois pull requests. Le job de publication de `v0.5.1` a validé les 50 tests.
- Le [tag de rendu `tp7`](https://github.com/HB642802y/Session09-tp7/tree/tp7) est publié et pointe sur `30de4bf`.
- Avant le commit, `git status` n’affichait aucun `.env`, modèle, journal ou CSV de données.

## 9. Ce qui reste flou

La commande de dérive mesure les changements des relevés. Pour fixer un seuil d’alerte adapté à des machines réelles, il faudrait des relevés représentatifs et un historique de pannes.
