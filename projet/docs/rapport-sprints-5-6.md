# Rapport final · Sprints 5 et 6 (22 décembre 2026)

Le pipeline DVC a été exécuté sur les données BDG2 officielles et un champion réel est enregistré
dans MLflow, sous Linux et sous Windows 10. **Reste à faire : la même validation sous Windows 11.**

## Résultats réels

| Élément | Valeur |
|---|---|
| Données | BDG2, 3 fichiers aux empreintes officielles, 10 bâtiments, 140 754 observations |
| Expérience | `EnergyFlow-AI`, 2 runs parents et 24 runs enfants |
| Champion | `EnergyFlow-Forecaster` version 2, forêt aléatoire et trois quantiles LightGBM |
| MAE test | 5,344 kWh (historique : 5,344) |
| Gain test | 15,07 % (historique : 15,07 %) |
| Couverture test | 80,28 % (historique : 80,28 %) |
| Validation | MAE 4,944 kWh, gain 22,55 %, couverture 76,22 % |

Détails : [évaluation](rapport-evaluation.md) et [tests](rapport-tests.md).

## Travaux effectués

- Bundle initial vérifié et intégré en avance rapide sur `178db7a` (`feature/machine-learning`).
  Aucun commit réécrit, aucun conflit. La fusion simulée avec `main` (`3ffe249`) ne présente
  pas de conflit.
- Téléchargement : contrôle SHA-256, message d'erreur explicite, procédure manuelle.
- `dvc.yaml` : dépendances et paramètres MLflow complétés ; `dvc.lock` versionné.
- `features.parquet` : égalité avec les variables d'entraînement vérifiée à chaque exécution.
- MLflow : tag `data_origin`, numéro de version entier à travers HTTP, contrôle du registre.
- Contrat de la personne 4 : entrées contrôlées et exemple exécutable.
- `params.yaml` et les seuils d'acceptation sont inchangés, comme les algorithmes de la personne 2.

## Critères d'acceptation

| Critère | État |
|---|---|
| Serveur, expériences, métriques, artefacts, registre | validés sur BDG2 |
| Promotion | validée sur BDG2 |
| Rollback | validé sur registre de test isolé |
| Pipeline, `dvc.lock`, reproductibilité, push et pull | validés sur BDG2 |
| Scripts PowerShell sous Windows 10 (PowerShell 5.1, Python 3.12.10) | validés, avec pipeline BDG2, promotion et 66 tests |
| Scripts PowerShell sous Windows 11 | **à valider** : lancer `scripts/verify_windows.ps1` |

## Points ouverts

- `feature/machine-learning` n'est pas fusionnée dans `main` : la fusionner avant `feature/mlops`.
- Le registre MLflow est local. Celui livré en archive a pour champion la version 2 (Linux), celui du PC
  de Salah la version 1 (Windows) : mêmes données et mêmes métriques. Chaque poste importe l'archive
  ou reconstruit le champion. Un registre
  partagé reste à décider en équipe.
- L'image Docker n'a pas été reconstruite avec ces modifications.
- Remarques sur les quantiles à transmettre à la personne 2 : voir l'évaluation.
