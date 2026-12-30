# ADR 009 : choisir le seuil par le coût

Date : 24/12/2026 · Auteurs : groupe MaintAI TP10

## Contexte
MaintAI doit limiter les pannes imprévues sans envoyer trop de fausses alertes à l'atelier. Une panne ratée coûte 10 000 DH contre 1 500 DH pour une fausse alerte ; le seuil doit donc représenter ce compromis.

## Options étudiées
1. Seuil 0,30 : seuil initial du projet, rappel de 0,750 et coût de 433 000 DH pour 1 000 relevés.
2. Meilleur F1 : seuil 0,35, rappel de 0,721, précision de 0,649 et coût de 459 500 DH pour 1 000 relevés.
3. Seuil le moins cher : seuil 0,15, rappel de 0,875, précision de 0,500 et coût de 348 500 DH pour 1 000 relevés.

## Décision
Nous retenons le seuil 0,15. Le balayage donne son coût minimal sur les seuils testés, 348 500 DH pour 1 000 relevés. Le seuil théorique, 0,130, est proche ; l'écart vient de la calibration approximative du modèle.

## Conséquences
L'atelier reçoit davantage d'alertes que au seuil 0,30, mais seulement 17 pannes sur 136 passent entre les mailles sur le jeu de test et une alerte sur deux est une vraie panne environ. Ce seuil augmente les inspections préventives et doit être surveillé à chaque nouveau jeu de données.
