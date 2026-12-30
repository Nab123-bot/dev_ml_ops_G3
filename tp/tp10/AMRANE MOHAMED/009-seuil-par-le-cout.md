# ADR 009 : Choisir le seuil d'alerte par le coût

Date : 24/12/2026 · Auteurs : [noms du groupe]

## Contexte

Une panne non détectée coûte 10 000 DH à l'atelier, tandis qu'une fausse alerte coûte 1 500 DH. Le seuil d'alerte doit donc minimiser le coût métier observé sur le jeu de test plutôt que maximiser uniquement le F1.

## Options étudiées

1. Seuil historique de 0,30 : simple et déjà utilisé, mais il ne traduit pas explicitement l'écart de coût entre une panne ratée et une fausse alerte.
2. Seuil du meilleur F1 : équilibre rappel et précision, mais traite implicitement les deux types d'erreurs comme s'ils avaient la même importance.
3. Seuil de coût minimal : balaie les seuils de 0,05 à 0,95 et minimise `FN × 10 000 + FP × 1 500`; en cas d'égalité, retient le seuil le plus haut afin de limiter les alertes.

## Décision

| Option | Seuil | Alertes | Pannes ratées | F1 | Coût pour 1 000 relevés |
|---|---:|---:|---:|---:|---:|
| Historique | 0,30 | 164 | 34 | 0,680 | 433 000 DH |
| F1 maximal | 0,35 | 151 | 38 | 0,683 | 459 500 DH |
| Coût minimal | 0,15 | 238 | 17 | 0,636 | 348 500 DH |

Nous retenons le seuil 0,15, qui minimise le coût mesuré à 348 500 DH pour 1 000 relevés avec les coûts métier définis ci-dessus. Il est proche du seuil théorique de 0,130 lorsque les probabilités sont bien calibrées.

La configuration utilise 0,15 par défaut. Le gain estimé face au seuil historique est de 84 500 DH sur le jeu de test synthétique. La décision reste à valider sur des relevés réels avec les coûts et la capacité d'intervention de l'atelier.

## Conséquences

Par rapport au seuil 0,30, le seuil retenu fait passer les alertes de 164 à 238 par 1 000 relevés. Il produit 119 vraies alertes et 119 fausses alertes, mais ne rate plus que 17 pannes au lieu de 34. Le rappel passe de 0,750 à 0,875 et le coût estimé baisse de 433 000 à 348 500 DH. Le coût et la calibration devront être surveillés après chaque nouvel entraînement ou changement des conditions opérationnelles.
