# ADR 009 : choisir le seuil d'alerte par le coût des erreurs

Date : 24/12/2026 · Auteurs : Salah Eddine Elmechrafi (groupe G3)

## Contexte
Le chef d'atelier trouve qu'il y a trop de pannes imprévues. Le seuil d'alerte de 0,30 (ADR 004, TP7) avait
été choisi à l'œil, et le F1 compte une panne ratée et une fausse alerte comme si elles coûtaient pareil.
Or une panne ratée coûte **10 000 DH** (arrêt de production, réparation en urgence) et une fausse alerte
**1 500 DH** (une inspection pour rien) : il faut un seuil qui minimise ce que les erreurs coûtent à l'atelier.

Coût d'un seuil = FN × 10 000 + FP × 1 500, mesuré sur le jeu de test (1 000 relevés, 136 pannes) par
`python -m maintai.evaluation`, pour 19 seuils de 0,05 à 0,95.

## Options étudiées
| Option | Seuil | VP | FP | FN | Rappel | Précision | F1 | Coût / 1 000 relevés |
|---|---|---|---|---|---|---|---|---|
| 1. Garder l'ancien seuil | 0,30 | 102 | 62 | 34 | 0,750 | 0,622 | 0,680 | 433 000 DH |
| 2. Le meilleur F1 | 0,35 | 98 | 53 | 38 | 0,721 | 0,649 | 0,683 | 459 500 DH |
| 3. Le moins cher | 0,15 | 119 | 119 | 17 | 0,875 | 0,500 | 0,636 | **348 500 DH** |

1. **0,30** : moins d'alertes (164), précision correcte ; mais 34 pannes ratées sur 136, soit 340 000 DH.
2. **0,35 (meilleur F1)** : le meilleur compromis rappel / précision « à poids égal » ; mais c'est le plus cher
   des trois, car il rate encore plus de pannes (38). Le F1 ne connaît pas les coûts.
3. **0,15 (le moins cher)** : 17 pannes ratées seulement ; en échange 119 fausses alertes (238 alertes en tout,
   une sur deux est fausse).

Repère : le seuil théorique, si les probabilités du modèle étaient parfaitement calibrées, vaut
1 500 / (1 500 + 10 000) = **0,13**. Le seuil mesuré (0,15) en est proche ; 0,10 coûte 354 500 DH.

## Décision
Le seuil d'alerte par défaut passe à **0,15** (`MAINTAI_THRESHOLD` dans `maintai/config.py`, modèle réentraîné).
C'est le seuil le moins cher mesuré : 348 500 DH pour 1 000 relevés, soit 84 500 DH de moins qu'à 0,30
(−19,5 %) et 111 000 DH de moins qu'au seuil du meilleur F1. Comme une panne ratée coûte presque sept fois
une fausse alerte, il vaut mieux alerter plus tôt.

## Conséquences
- **Pour l'atelier**, sur 1 000 relevés : 238 alertes au lieu de 164 (+74) ; 119 pannes vues au lieu de 102 ;
  17 pannes encore ratées au lieu de 34 (deux fois moins) ; 119 inspections pour rien au lieu de 62.
  L'équipe doit avoir la capacité de traiter environ une alerte sur quatre relevés.
- **Qualité minimale** inscrite dans la CI (`tests/test_comportement.py`) : au seuil choisi, rappel ≥ 0,85 et
  précision ≥ 0,45. Si un réentraînement fait passer sous ces niveaux, la CI devient rouge.
- **À surveiller** : la fatigue d'alerte (une alerte sur deux est fausse : les techniciens risquent de les
  ignorer) ; les coûts réels (si l'un des deux coûts change, relancer `python -m maintai.evaluation
  --cout-panne … --cout-alerte …`) ; la dérive des données et la calibration, qui déplacent le seuil optimal.
- Le seuil reste modifiable sans changer le code, par la variable d'environnement `MAINTAI_THRESHOLD`.
- La fiche du modèle (`docs/model_card.md`) donne le même seuil ; un test vérifie qu'ils restent égaux.
