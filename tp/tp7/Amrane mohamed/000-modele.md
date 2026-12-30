# ADR 000 : Séparer l'image Docker du modèle lors du déploiement

Date : 03/12/2026 · Auteurs : équipe MaintAI

## Contexte

MaintAI doit être déployée sur un autre PC de manière reproductible, sans y installer Python ni les dépendances du projet. Le modèle entraîné évolue indépendamment du code de l'application et doit pouvoir être remplacé sans reconstruire l'image Docker.

## Options étudiées

1. Intégrer le modèle dans l'image Docker : déploiement simple avec un seul artefact, mais image plus lourde et reconstruction obligatoire après chaque nouvel entraînement.
2. Séparer l'image et le modèle : image versionnée publiée dans GHCR et modèle produit comme artefact par la CI, ce qui permet de les mettre à jour indépendamment, mais demande de gérer un volume supplémentaire sur le PC de déploiement.

## Décision

Nous retenons la séparation de l'image Docker et du modèle. La CI publie l'image de l'application dans GHCR uniquement pour les tags `v*`, tandis que le modèle et les données nécessaires sont transmis dans l'artefact `maintai-modele`, puis montés en lecture seule dans le conteneur au déploiement.

## Conséquences

Le PC de déploiement a seulement besoin de Docker, du fichier `compose.yaml`, du fichier `.env` et de l'artefact contenant le modèle. Cette solution facilite la mise à jour indépendante du code et du modèle ainsi que le retour arrière, réalisé en remettant l'ancien tag dans `MAINTAI_IMAGE` puis en relançant Docker Compose. En contrepartie, il faut vérifier la compatibilité entre chaque version de l'image et du modèle, conserver les anciennes images disponibles et protéger les secrets du fichier `.env`.
