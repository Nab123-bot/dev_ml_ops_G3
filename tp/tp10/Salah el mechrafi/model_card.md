# Fiche du modèle : MaintAI, prédiction de panne

Version : 1.0.0 · Date : 24/12/2026 · Équipe : groupe G3 (Salah Eddine Elmechrafi)

## Ce que fait le modèle
Le modèle reçoit un relevé de quatre capteurs d'une machine et rend une probabilité de panne, entre 0 et 1.
Quand cette probabilité atteint le seuil d'alerte, l'API lève une alerte (`alert: true`). C'est le chef
d'équipe qui décide de la suite (inspection, arrêt, intervention) : le modèle signale, il ne décide pas.
Type de modèle : une régression logistique (scikit-learn) précédée d'une standardisation des variables
(`StandardScaler`), dans un `Pipeline`.

## Données
Les données sont **synthétiques** : elles sont générées par `python -m maintai.dataset` (graine 42), avec une
règle de risque connue, et non relevées sur de vraies machines. 5 000 relevés, quatre variables :

| Variable | Unité | Distribution générée |
|---|---|---|
| `temperature_c` | °C | normale, moyenne 60, écart-type 10 |
| `vibration_mm_s` | mm/s | gamma (forme 2, échelle 1,5), moyenne 3 |
| `load_pct` | % de la capacité nominale | uniforme entre 20 et 100 |
| `runtime_hours` | heures cumulées | uniforme entre 0 et 20 000 |

Cible : `failure` (1 = panne), taux de panne 13,6 %. Découpage stratifié : 4 000 relevés pour l'entraînement,
1 000 pour le test (136 pannes dans le jeu de test).

## Performances
Sur le jeu de test (1 000 relevés), au seuil choisi de 0,15 :

| | Modèle (seuil 0,15) | « Jamais de panne » (baseline) |
|---|---|---|
| rappel | 0,875 (119 pannes vues sur 136) | 0,000 |
| précision | 0,500 (119 vraies pannes sur 238 alertes) | non définie (aucune alerte) |
| F1 | 0,636 | 0,000 |
| exactitude | 0,864 | 0,864 |
| coût pour 1 000 relevés | 348 500 DH | 1 360 000 DH (136 pannes ratées) |

Mesures sans seuil, pour comparer des modèles : AUC ROC 0,944, average precision (AP) 0,76.
L'exactitude est la même que la baseline : elle ne sert pas à juger ce modèle, car la panne est rare.

## Seuil d'alerte
Seuil utilisé : 0,15

Il a été choisi par le coût (ADR 009) : une panne ratée coûte 10 000 DH, une fausse alerte 1 500 DH. Sur les
19 seuils de 0,05 à 0,95, 0,15 est le moins cher : 17 pannes ratées et 119 fausses alertes, soit 348 500 DH
pour 1 000 relevés, contre 433 000 DH à l'ancien seuil de 0,30 et 459 500 DH au seuil du meilleur F1 (0,35).
Le seuil théorique, si les probabilités étaient parfaitement calibrées, vaut 1 500 / 11 500 = 0,13.
En contrepartie, l'atelier reçoit 238 alertes pour 1 000 relevés (164 à 0,30), dont une sur deux est fausse.
Le seuil se change sans toucher au code avec la variable d'environnement `MAINTAI_THRESHOLD`.

## Ce qui compte pour le modèle
Le même ordre par les deux méthodes : `vibration_mm_s` d'abord, puis `temperature_c`, `load_pct` et
`runtime_hours`.

| Variable | Coefficient (effet d'un écart-type sur le logit) | Importance par permutation (baisse de l'AP) |
|---|---|---|
| `vibration_mm_s` | 2,164 | 0,519 |
| `temperature_c` | 1,370 | 0,171 |
| `load_pct` | 1,248 | 0,162 |
| `runtime_hours` | 0,718 | 0,055 |

Pour une alerte, `POST /v1/explain` rend la base (le logit d'un relevé moyen, −3,728) et la contribution de
chaque variable (valeurs SHAP exactes pour une régression logistique : coefficient × valeur standardisée),
de la plus forte à la plus faible. Base + contributions = le logit, et la probabilité rendue est la même que
celle de `/v1/predict`. Par exemple, à 72,5 °C, 6,1 mm/s, 85 % et 15 000 h : −3,728 + 3,125 (vibration)
+ 1,733 (température) + 1,313 (charge) + 0,619 (heures) = 3,062, soit une probabilité de 0,955.
Ces explications décrivent le modèle, pas la cause physique d'une panne.

## Limites
1. **Données synthétiques** : le modèle a appris une règle inventée. Ses chiffres (rappel, coût, ordre des
   variables) ne disent rien d'un vrai atelier tant qu'il n'a pas été réentraîné et évalué sur de vrais relevés.
2. **Variables absentes** : le type de machine, l'historique des interventions, la date de la dernière
   lubrification, l'environnement (poussière, humidité) ne sont pas vus par le modèle.
3. **Hors des plages d'entraînement** : l'API accepte par exemple 150 °C ou 50 mm/s, valeurs jamais vues à
   l'entraînement ; la régression logistique extrapole alors sans prévenir.
4. **Modèle linéaire** : il ne capte pas une interaction (par exemple, une vibration dangereuse seulement à
   forte charge) ni un effet de seuil.
5. **Calibration et coûts** : le seuil dépend des coûts retenus (10 000 et 1 500 DH) et de la calibration des
   probabilités ; si les coûts réels ou le taux de panne changent, le seuil doit être recalculé
   (`python -m maintai.evaluation`).
6. **Un relevé isolé** : le modèle ne voit pas l'évolution dans le temps (une vibration qui monte depuis une
   semaine) ; la dérive des données est surveillée à part (`maintai.drift`).

## Usage prévu
Usage prévu : aider l'équipe de maintenance à prioriser les inspections, en signalant les machines dont le
relevé ressemble à ceux qui précèdent une panne, avec une explication de chaque alerte.

Ce modèle ne doit pas servir à : décider seul d'un arrêt de production ou d'une intervention, remplacer les
procédures de sécurité (consignation, surchauffe, vibration), évaluer le travail d'un technicien, ni être
utilisé sur des machines ou des capteurs différents de ceux des données d'entraînement sans réévaluation.
