# ADR 000 · Séparer l’image Docker du modèle

Date : 3/12/2026 · Auteurs : mammou

## Contexte

MaintAI doit pouvoir tourner sur un autre PC avec Docker. Comme le modèle peut être réentraîné indépendamment du code, il doit pouvoir être remplacé sans reconstruire l’image.

## Options étudiées

1. **Intégrer le modèle dans l’image Docker.** Le déploiement utilise un seul fichier à récupérer, mais chaque nouvel entraînement oblige à reconstruire et republier l’image.
2. **Séparer l’image et le modèle.** L’image est publiée dans GHCR et le modèle est téléchargé depuis GitHub Actions. Le code et le modèle peuvent évoluer séparément, mais il faut conserver les fichiers compatibles.

## Décision

Nous retenons la deuxième option. Docker Compose télécharge l’image depuis GHCR et monte en lecture seule le modèle et le dataset extraits de l’artefact `maintai-modele`.

## Conséquences

Le PC cible utilise Docker Compose, `compose.yaml`, `.env` et les fichiers de l’artefact. Pour revenir à une version précédente, on remet son tag dans `MAINTAI_IMAGE`, on restaure le modèle correspondant si nécessaire, puis on relance Compose et on vérifie `/health`.
