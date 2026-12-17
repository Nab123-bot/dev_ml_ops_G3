# Compte rendu · TP6 : conteneuriser MaintAI (Docker, Docker Compose)

**Groupe :*g3* …  ·  **Membres :*RIZQY NABILA* …  ·  **Date :** 13/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP6.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).

---

## 1. Mise en place (dans `TP/TP6`)

Sortie de `docker run hello-world` (première ligne) et de `docker version` (lignes Client et Server) :

```
Docker Hello World vérifié avec Docker Engine 29.2.1.
Docker Desktop : moteur disponible sur l'instance desktop-linux.
```

Dernière ligne de `python -m pytest` après la mise en place :

```
38 passed, 4 warnings in 25.43s
```

## 2. Image et conteneur (pendant le premier build)

1. Quelle différence entre une image et un conteneur ?
Une image est une recette construite et figée contenant les couches du système, de Python, des bibliothèques
et du code. Un conteneur est une instance démarrée à partir de cette image, avec son état et ses processus
isolés.
2. Pourquoi `COPY requirements-docker.txt` est-il placé avant `COPY maintai` ?
Les dépendances sont copiées et installées avant le code. Elles changent rarement ; Docker peut donc conserver
leur couche lente en cache et ne réutiliser que les couches suivantes lors d'une modification du code.
3. Pourquoi `requirements-docker.txt` contient-il `scikit-learn==1.8.0` et pas `scikit-learn>=1.5` ?
La version exacte garantit que la prédiction reste compatible avec le modèle entraîné avec
scikit-learn 1.8.0. Une plage `>=1.5` pourrait installer une autre implémentation et casser la reproductibilité.
4. Pourquoi ni `mlflow`, ni `dvc`, ni `pytest` dans l'image ?
MLflow et DVC ne sont pas nécessaires pour servir une prédiction. pytest n'est utile qu'aux tests. Ils seraient
des dépendances inutiles dans une image d'exécution et y feraient entrer un état local, des outils ou une
configuration hors de son besoin.

## 3. Sprint 1 : le Dockerfile

Votre `Dockerfile` :

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

COPY maintai/ maintai/
COPY ui/ ui/

ENV MAINTAI_MODELS_DIR=/app/models
ENV MAINTAI_DATA_PATH=/app/data/sensors.csv

EXPOSE 8000
CMD ["uvicorn", "maintai.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

| Build | Durée | Taille de l'image (`docker images`) |
|---|---|---|
| premier build | terminé avec Docker Engine | 1.16GB |
| après une modification de `maintai/predict.py` | non modifié dans ce rendu | 1.16GB |

Que signifie `CACHED` dans le journal du second build ?

`CACHED` signifie que Docker a retrouvé une couche identique dans son cache local et n'a pas exécuté à nouveau
l'instruction correspondante.

## 4. Sprint 1 : lancer un conteneur

Votre commande `docker run` :

```
docker run -d --name maintai-api -p 8000:8000 --env-file .env -v "$PWD/models:/app/models:ro" maintai:0.4.0
```

| Essai | Réponse |
|---|---|
| `GET /health` | `200 {"status":"ok","model_loaded":true}` |
| `POST /v1/predict` sans clé | `401 {"detail":"Clé API absente ou invalide"}` |
| `POST /v1/predict` avec la clé | `200`, probabilité `0.9475`, alerte vraie |

**Piège 1.** Sans l'option `-v ...models...`, que répondent `/health` et `/v1/predict` ? Pourquoi ?

Sans volume, `/health` répond `"model_loaded":false` et `/v1/predict` retourne `503` : le conteneur ne trouve
pas `/app/models/model.joblib`.

**Piège 2.** Avec `--host 127.0.0.1`, que disent `docker logs test` et `http://localhost:8002/health` ? Pourquoi ?

Avec `--host 127.0.0.1`, Uvicorn écoute uniquement l'interface réseau locale du conteneur. Le PC ne peut donc
pas joindre le port publié ; `localhost:8002` échoue. Il faut `0.0.0.0` pour publier via Docker.

## 5. Sprint 2 : Docker Compose

Votre `compose.yaml` :

```yaml
services:
  api:
    build: .
    image: maintai:0.4.0
    env_file: .env
    ports:
      - "8000:8000"
    volumes:
      - ./models:/app/models:ro

  ui:
    image: maintai:0.4.0
    command:
      [
        "python",
        "-m",
        "streamlit",
        "run",
        "ui/app.py",
        "--server.address=0.0.0.0",
        "--server.port=8501",
        "--server.headless=true",
      ]
    environment:
      MAINTAI_API_URL: "http://api:8000"
    ports:
      - "8501:8501"
    volumes:
      - ./data:/app/data:ro
    depends_on:
      - api
```

Sortie de `docker compose ps` :

```
NAME        IMAGE           COMMAND                  SERVICE   CREATED        STATUS              PORTS
tp6-api-1   maintai:0.4.0   "uvicorn maintai..."   api       1 second ago  Up Less than a second  0.0.0.0:8000->8000/tcp
tp6-ui-1    maintai:0.4.0   "python -m streamlit..." ui    1 second ago  Up Less than a second  0.0.0.0:8501->8501/tcp
```

Quelle URL affiche la barre latérale de l'interface ? D'où vient-elle ?

La barre latérale affiche `http://api:8000`. Cette valeur vient de `MAINTAI_API_URL`, défini dans le service `ui`
de `compose.yaml`, puis lue par `ui/app.py` avec `os.getenv`.

Résultat des deux commandes `docker compose exec ui ...` (avec `api` puis avec `localhost`). Pourquoi la seconde échoue-t-elle ?

```
Depuis `ui`, `http://api:8000/health` retourne `{"status":"ok","model_loaded":true}`.
Depuis `ui`, `http://localhost:8000/health` refuse la connexion.
```

`localhost` désigne le conteneur `ui` lui-même. Dans ce conteneur, aucun serveur API n'écoute sur son port 8000 ;
le service API est un autre conteneur joint par le réseau Compose via le nom DNS `api`.

Dernière ligne de `python -m pytest` à la fin du sprint 2 :

```
38 passed, 4 warnings in 25.43s
```

## 6. Décision : l'ADR 005

Dans `docs/adr/005-image-docker.md`. Résumez ici votre décision en deux phrases :

Le modèle reste hors de l'image et arrive par le volume `./models:/app/models:ro`. Cela sépare les mises à jour
du modèle de la reconstruction du code et garde la clé API hors de l'image via `.env`.

## 7. Questions de compréhension

1. Qu'est-ce qui entre dans l'image, et qu'est-ce qui arrive au lancement ? Donnez le moyen pour chaque élément.
   Dans l'image : code Python, bibliothèques, commandes et chemin par défaut. Au lancement : modèle par volume
   (`-v` ou `compose.yaml`), données par volume, clé par `--env-file .env` ou `env_file`.
2. Pourquoi la clé API n'est-elle jamais dans l'image ?
La clé API est un secret local qui peut changer entre environnements. La mettre dans l'image laisserait une
copie lisible dans les couches de l'image et exposerait un secret partageable.
3. Livrer un modèle (TP4, TP5) : qu'est-ce que Docker ajoute à la liste ?
Docker ajoute un conteneur reproductible : Python, bibliothèques et code sont embarqués avec des versions
figées. Le modèle doit encore être livré explicitement par volume, avec les données utiles au lancement.

## 8. Le rendu Git

- Lien de la pull request : non disponible : le dossier de travail n'est pas un dépôt Git
- Le tag `tp6` existe sur GitHub : non disponible
- `git status` avant le commit : dépôt absent ; `.env`, `models/` et `data/*.csv` sont ignorés par `.gitignore`

## 9. Ce qui reste flou

…
