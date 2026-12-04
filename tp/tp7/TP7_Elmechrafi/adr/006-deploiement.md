# 006. Déploiement de MaintAI

## Statut

Acceptée.

## Contexte

MaintAI doit pouvoir être installé sur un PC de déploiement sans dépôt Git ni environnement Python configuré. Le modèle doit pouvoir évoluer indépendamment du code applicatif, et une version précédente doit rester immédiatement réutilisable.

## Décision

La CI construit une image Docker à partir du code et des bibliothèques. Elle publie cette image sur GHCR uniquement pour les tags commençant par `v*`. L'image porte le nom `ghcr.io/<compte>/maintai:<tag>`.

Le modèle `model.joblib`, les données `data/sensors.csv` et les journaux ne sont pas intégrés à l'image. Ils sont montés depuis le dossier de déploiement : `./models:/app/models:ro`, `./data:/app/data:ro` et `./logs:/app/logs`.

Sur le PC de déploiement, Docker Compose utilise `MAINTAI_IMAGE` provenant du fichier `.env`. Pour revenir en arrière, il suffit de remettre dans `.env` le tag précédent, puis de relancer `docker compose up -d`. Les anciennes images restent disponibles localement ou sur GHCR.

## Conséquences

- La mise à jour ne nécessite ni Python, ni compilation locale, ni copie du code source.
- Le modèle et les données peuvent être remplacés sans reconstruire l'image.
- La clé API reste hors du dépôt et dans `.env`.
- Une image identifiée par son tag permet un retour arrière rapide.
- Le retour arrière n'invalide pas automatiquement les anciennes données ou journaux montés sur le PC.
