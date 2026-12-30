# ADR 009 — Choisir le seuil selon le coût des erreurs

## Contexte

Une panne manquée coûte 10 000 DH et une intervention inutile coûte 1 500 DH. Pour chaque seuil de 0,05 à 0,95 par pas de 0,05, on additionne 10 000 × FN et 1 500 × FP. Une probabilité égale au seuil déclenche une alerte.

## Options

- Garder 0,30 préserve la règle actuelle, choisie sans chiffrer les erreurs.
- Retenir 0,35 maximise le F1 selon le cours, sans pondérer les erreurs par leur coût.
- Minimiser le coût sur la grille tient compte du prix des interventions. À coût égal, le seuil le plus élevé limite le volume d’alertes.

## Décision adoptée le 24 décembre 2026

Retenir 0,15, minimum mesuré sur 1 000 relevés de test. Pour une probabilité calibrée p, le coût attendu du silence est 10 000 × p et celui de l’alerte est 1 500 × (1 − p). Leur égalité donne 1 500 / 11 500 ≈ 0,1304. Ce repère théorique est proche de 0,15. Le minimum empirique dépend des relevés observés.


| Seuil | Alertes | Pannes manquées | Rappel | Précision | F1 | Coût (DH) |
|---|---:|---:|---:|---:|---:|---:|
| 0,30 (ancien) | 164 | 34 | 0,750 | 0,622 | 0,680 | 433 000 |
| 0,35 (meilleur F1) | 151 | 38 | 0,721 | 0,649 | 0,683 | 459 500 |
| 0,15 (retenu) | 238 | 17 | 0,875 | 0,500 | 0,636 | 348 500 |

En passant de 0,30 à 0,15, l’atelier traite 74 alertes supplémentaires. Les 17 pannes supplémentaires détectées économisent 170 000 DH. Les 57 faux positifs supplémentaires coûtent 85 500 DH. Le gain net atteint 84 500 DH pour 1 000 relevés. Le F1 ignore cette différence de tarifs. Son optimum coûte 111 000 DH de plus que le seuil retenu.

## Conséquences

Les relevés de risque compris entre 15 % inclus et 30 % exclus déclenchent désormais une inspection. Le chef d’atelier doit prévoir davantage de contrôles. Recalculer le seuil si les coûts changent et vérifier le résultat sur un lot indépendant avant déploiement.
