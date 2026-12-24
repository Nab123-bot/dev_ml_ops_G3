# ADR 000 : Choix de la stratégie de découpage des documents du système RAG

Date : 10/12/2026 · Auteurs : Amrane Mohamed

## Contexte

Le projet MaintAI intègre un système RAG permettant de rechercher des informations pertinentes dans des documents de maintenance industrielle. La taille des chunks et leur chevauchement influencent la qualité de la recherche, le temps d’indexation et les performances du système.

## Options étudiées

1. **Chunks de 30 mots avec un chevauchement de 10 mots** : découpage précis, mais fragmentation importante du contexte. Hit@3 de 73 % et Hit@1 de 53 %.

2. **Chunks de 60 mots avec un chevauchement de 15 mots** : compromis entre précision et conservation du contexte. Hit@3 de 87 % et Hit@1 de 60 %.

3. **Chunks de 150 mots avec un chevauchement de 30 mots** : meilleure conservation du contexte et réduction du nombre de vecteurs à indexer. Hit@3 de 87 % et Hit@1 de 67 %.

## Décision

Nous retenons les chunks de 150 mots avec un chevauchement de 30 mots, associés au modèle d'embedding Qwen3-Embedding:0.6b exécuté localement avec Ollama et accéléré par le GPU NVIDIA RTX 5050.

Cette configuration offre les meilleurs résultats parmi les configurations testées, avec un Hit@3 de 87 %, un Hit@1 de 67 % et seulement 22 chunks à indexer.

## Conséquences

- Amélioration de la pertinence des résultats de recherche.
- Meilleure conservation du contexte documentaire.
- Réduction du nombre de vecteurs stockés.
- Fonctionnement local sans dépendance à une API externe.
- Risque d'intégration d'informations non pertinentes dans les chunks plus longs.
- Nécessité de surveiller les performances lorsque le corpus documentaire augmente.
- Nécessité de poursuivre l'évaluation sur un ensemble de questions plus représentatif.