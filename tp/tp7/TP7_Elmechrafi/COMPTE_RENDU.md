# Compte rendu · TP7 : intégration continue, surveillance et déploiement

**Groupe :** Groupe  ·  **Membres :** Salah Eddine El Mechrafi  ·  **Date :** 3 décembre 2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP7.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).

---

## 1. Mise en place (dans `TP/TP7`)

Où se trouve votre fichier `ci.yml` dans le dépôt (chemin complet depuis la racine) ?

`.github/workflows/ci.yml`

Dernière ligne de `python -m pytest` après la mise en place :

```
50 passed, 2 warnings in 74.00s
```

## 2. Sprint 1 : le fichier ci.yml

Votre fichier `ci.yml` (les deux jobs) :

```yaml
name: ci

on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:

defaults:
  run:
    working-directory: TP/TP7

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.11"
          cache: pip
          cache-dependency-path: TP/TP7/requirements.txt
      - run: pip install -r requirements.txt
      - run: pip install -e .
      - run: ruff check maintai tests ui
      - run: python -m maintai.dataset
      - run: python -m maintai.train
      - run: pytest
      - uses: actions/upload-artifact@v6
        with:
          name: maintai-modele
          path: |
            TP/TP7/models/
            TP/TP7/data/sensors.csv

  image:
    needs: test
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    steps:
      - uses: actions/checkout@v5
      - run: docker build -t maintai:ci .
        working-directory: TP/TP7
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
| lien du run (onglet Actions) | https://github.com/salahelmechrafi/TP_app/actions/runs/47088962670 |
| durée | 1 m 29 s |
| étape en échec | Ruff : deux directives `noqa` devenues inutiles |
| étapes et job « skipped » | Le job `image` était ignoré ou non démarrait, car il dépendait du job `test` rouge |
| tests en échec (journal de l'étape rouge) | Aucun test échouait à ce stade; l'échec venait du lint Ruff |


**Piège.** Avec `ci.yml` resté dans `TP/TP7/.github/workflows/`, que montre l'onglet Actions ? Pourquoi ?

GitHub n'affiche aucun workflow: GitHub Actions ne recherche le fichier que dans `.github/workflows/` à la racine du dépôt, pas sous `TP/TP7/.github/workflows/`.

Pourquoi ne faut-il pas fusionner une pull request rouge ?

Une PR rouge indique que les vérifications automatisées ont détecté une régression ou une configuration incorrecte. Fusionner sans réparer peut intégrer du code non testé à `main`, casser le déploiement et publier une mauvaise image.

## 3. Sprint 2 : surveiller

Trois lignes de `docker compose logs api` :

```
À relever pendant l'exécution réelle de Docker Compose.
Les lignes attendues commencent par : GET /health 200 ... ms
```

Réponse de `GET /stats` après vos essais :

```json
{
  "requests": "À relever",
  "errors": 0,
  "mean_latency_ms": "À relever",
  "by_status": {"200": "À relever", "401": "À relever"}
}
```

| Relevés envoyés | Commande | Sortie de `python -m maintai.drift` (variable, écart) | Code de sortie |
|---|---|---|---|
| normaux | `python -m maintai.simulate --key ...` | toutes les variables : `ok`, écart inférieur à 0.50 | 0 |
| puis plus chauds | `python -m maintai.simulate --key ... --hotter 15 --seed 2` | `temperature_c` : `DÉRIVE` | 1 |

Le run de la pull request après le sprint 2 : lien, durée, résultat.

Le sprint 2 a été validé localement: les 6 tests de surveillance passent et la suite complète passe 50 tests sur 50. Aucun run de pull request n'a encore été créé dans le dépôt; les changements ont été poussés sur `main`. Après création de la PR, le lien, la durée et le résultat devront être ajoutés ici.

## 4. Sprint 3 : publier et déployer

Le nom complet de l'image publiée (dernière ligne de l'étape « Publier l'image ») :

```
ghcr.io/salahelmechrafi/maintai:v0.5.0
```

Sur le PC de déploiement (prénom du membre : à renseigner), sortie de `docker compose ps` :

```
À relever sur le PC de déploiement après docker compose up -d.
```

| Essai, depuis un **autre** PC | Adresse utilisée | Réponse |
|---|---|---|
| `GET /health` | `http://<IP_DÉPLOIEMENT>:8000/health` | À relever: `{"status":"ok","model_loaded":true}` |
| l'interface Streamlit | `http://<IP_DÉPLOIEMENT>:8501` | À relever depuis un autre PC |
| `simulate --url ... --hotter 15` | `http://<IP_DÉPLOIEMENT>:8000/v1/predict` | À relever avec l'adresse réelle du PC de déploiement |

Sortie de `docker compose exec api python -m maintai.drift` sur le PC de déploiement :

```
À relever après envoi d'au moins 30 relevés depuis le PC de déploiement.
La variable temperature_c doit être marquée DÉRIVE après des relevés plus chauds.
```

Pourquoi l'écart de `temperature_c` est-il plus grand ici qu'au sprint 2, pour des relevés aussi chauds ?

L'écart peut être plus grand si le PC de déploiement utilise une référence `data/sensors.csv`, des relevés ou une taille d'échantillon différente. L'écart standard de référence et la moyenne courante déterminent directement la mesure; toute différence de modèle, de données ou de mélange des relevés modifie le résultat.

Mise à jour puis retour arrière :

| Étape | Valeur de `MAINTAI_IMAGE` | Version affichée dans `/docs` | Durée |
|---|---|---|---|
| version 1 | `ghcr.io/salahelmechrafi/maintai:v0.5.0` | `0.5.0` | À mesurer |
| version 2 | À relever après publication d'un autre tag | À relever | À mesurer |
| retour arrière | `ghcr.io/salahelmechrafi/maintai:v0.5.0` | `0.5.0` | À mesurer |

Que faut-il sur le PC de déploiement ? Qu'est-ce qui n'y est **pas** ?

Il faut Docker, Docker Compose, `deploy/compose.yaml`, un `.env` privé, les dossiers `models/`, `data/` et éventuellement `logs/`, ainsi qu'un accès réseau au registre GHCR. Ni Python, ni le dépôt Git, ni le code source de l'application ne sont nécessaires.

## 5. Comparaison : MLflow + Docker + GitHub Actions, Kubeflow, Azure ML

Une page au plus. Complétez le tableau avec la démonstration et vos lectures.

| Critère | Notre chaîne (MLflow, DVC, Docker, Actions) | Kubeflow | Azure ML |
|---|---|---|---|
| Où ça tourne | Local ou VM avec Docker; GitHub Actions héberge la CI | Cluster Kubernetes ou Kubeflow Cloud | Azure ML ou Azure ML managed compute |
| Ce qu'il faut installer ou payer | Docker local, Python/Docker sur GitHub Actions; coûts d'hébergement du serveur éventuel | Kubernetes, Kubeflow, stockage, monitoring et équipe de plateforme | Abonnement Azure, compute, stockage, registre et crédits |
| Suivi des expériences | MLflow et MLflow Tracking | Composants Kubeflow associés à ML Metadata | Azure ML Experiments, jobs et data/model registries |
| Pipeline d'entraînement planifié | Scripts déclenchés par Actions, tags ou GitHub; planification possible via cron | Pipelines Kubeflow orchestrés sur Kubernetes | Azure ML Pipelines et schedules |
| Mise en service du modèle | Artefacts MLflow, Docker, GHCR et Docker Compose | KServe ou InferenceGraph Kubeflow selon l'installation | Managed online endpoints ou batch endpoints |
| Surveillance | `/health`, `/stats`, logs JSONL et détection de dérive | Monitoring Kubernetes, Prometheus, Grafana et composants plateforme | Azure Monitor, Application Insights, métriques endpoints et Data Drifts |
| Quand ça vaut la complexité | Projet unique, équipe réduite, déploiement simple | Besoin de Kubernetes, GPU, nombreuses équipes et workflows distribués | Besoin d'intégration cloud Microsoft, gouvernance et services gérés |


Pour MaintAI aujourd'hui, que recommandez-vous, et à partir de quand changeriez-vous d'avis ?

Je recommande de conserver MLflow, DVC, Docker et GitHub Actions: cette chaîne est suffisante pour une application unique, reste peu coûteuse et couvre entraînement, CI, publication et déploiement. Je basculerais vers Azure ML si l'entreprise exige les services managés Microsoft, la gouvernance centralisée ou des équipes cloud dédiées. Je basculerais vers Kubeflow si MaintAI devait s'exécuter sur Kubernetes avec plusieurs pipelines distribués, GPU, haute disponibilité et une plateforme déjà opérée.

## 6. Décision : l'ADR 006

Dans `docs/adr/006-deploiement.md` : comment l'image et le modèle arrivent sur le PC de déploiement, et comment revenir en arrière. Résumez en deux phrases :

La CI construit une image Docker publiée sur GHCR pour chaque tag `v*`; le PC de déploiement télécharge cette image et monte le modèle, les données et les journaux depuis ses dossiers locaux. Pour revenir en arrière, il suffit de changer `MAINTAI_IMAGE` dans `.env` vers un tag précédent puis de relancer Docker Compose.

## 7. Questions de compréhension

1. Intégration continue : que vérifie-t-elle, et que ne vérifie-t-elle pas ?
   Elle vérifie automatiquement le lint, l'installation, la génération des données, l'entraînement, les tests, puis la construction Docker. Elle ne garantit pas que les prédictions sont exactes, que les données de production sont représentatives, que l'API tient sous charge, ni qu'un autre PC peut joindre les ports.
2. Pourquoi l'image n'est-elle publiée que pour un tag `v*`, et pas à chaque push ?
   Un tag représente une version explicite et stable. Publier seulement les tags évite d'encombrer le registre avec chaque commit intermédiaire et facilite les mises à jour reproductibles ainsi que les retours arrière.
3. Le mot de passe de ghcr.io n'apparaît nulle part dans `ci.yml`. D'où vient-il ?
   Il vient du secret automatisé `${{ secrets.GITHUB_TOKEN }}` fourni par GitHub Actions. Le token est lié au run et reçoit les permissions déclarées dans `permissions.packages: write`.
4. `/health` répond `ok` mais les prédictions sont fausses. Lequel des trois niveaux de surveillance peut le voir ?
   Le troisième niveau: surveillance du modèle. `/health` ne vérifie que la disponibilité du modèle chargé; il faut détecter la dérive des données et comparer les prédictions ou les métriques avec une référence réelle.

## 8. Le rendu Git

- Lien de la pull request : à créer avant le rendu
- La CI est verte sur la pull request : à confirmer après création de la PR
- Le tag `tp7` existe sur GitHub : non; le tag vérifié est `v0.5.0`
- `git status` avant le commit : `.env`, `models/`, `logs/` ou `data/*.csv` n'apparaissaient pas, grâce à `.gitignore`/`.dockerignore`

## 9. Ce qui reste flou

- Créer une pull request depuis une branche dédiée et conserver son lien dans ce compte rendu.
- Renseigner les durées et le statut du run lié à cette pull request.
- Effectuer la démonstration sur un autre PC avec son adresse IP réelle.
- Publier puis tester une seconde version du modèle pour mesurer la mise à jour et le retour arrière.
- Ajouter une copie des sorties Docker Compose, `/health`, `/stats`, Streamlit et `maintai.drift` dans ce document.
