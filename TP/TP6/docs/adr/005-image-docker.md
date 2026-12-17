# ADR 005 : emplacement du modèle dans MaintAI

Date : 13/12/2026 · Auteurs : équipe MaintAI

## Contexte
L'image Docker doit être reproduisible et portable, tandis que le modèle dépend des données et du jeu
de bibliothèques utilisés lors de l'entraînement. MaintAI doit aussi permettre de remplacer le modèle
sans reconstruire toute l'application.

## Options étudiées
1. Modèle inclus dans l'image : l'image embarque `models/model.joblib` avec le code et les bibliothèques.
   Avantages : une seule image contient tout le nécessaire. Inconvénients : chaque nouvel entraînement
   oblige à reconstruire et redistribuer une image, augmente sa taille et peut figer des données locales
   obsolètes.
2. Modèle fourni au lancement par un volume : l'image reste légère et le dossier local `models/` est
   monté en lecture seule dans `/app/models`. Avantages : entraînement, remplacement et contrôle de
   version du modèle sont indépendants du déploiement du code. Inconvénients : le conteneur nécessite
   un volume valide et ne démarre pas avec une prédiction disponible si le modèle est absent.

## Décision
Nous retenons le modèle par volume. Cette séparation évite d'inclure des artefacts entraînés hors
version et garantit que l'image contient toujours le même code et les mêmes bibliothèques sans bloquer
les mises à jour du modèle.

## Conséquences
Le déploiement doit monter `models/` en lecture seule et vérifier que `/health` indique
`model_loaded: true`. Les données, le secret `.env`, MLflow, DVC et les caches restent eux aussi hors
de l'image : ils sont remplacés ou injectés au lancement selon leur cycle de vie propre.
