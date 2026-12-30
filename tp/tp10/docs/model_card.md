# Fiche du modèle : MaintAI, prédiction de panne

Version : 1.0.0 · Date : 24/12/2026 · Équipe : groupe MaintAI TP10

## Ce que fait le modèle
MaintAI reçoit temperature_c (°C), vibration_mm_s (mm/s), load_pct (% de charge) et runtime_hours (heures cumulées). Une régression logistique standardisée rend une probabilité de panne ; l'équipe de maintenance décide des interventions à partir de cette probabilité et du seuil d'alerte.

## Données
Les données sont synthétiques, générées par maintai/dataset.py à partir de quatre variables de capteurs. Elles comprennent 5 000 relevés dont 13,6 % sont des pannes. Elles sont découpées aléatoirement avec 80 % pour l'entraînement (4 000 relevés) et 20 % pour le test (1 000 relevés). La cible est failure.

## Performances
Au seuil 0,15, le jeu de test donne un rappel de 0,875, une précision de 0,500, un F1 de 0,636 et une exactitude de 0,864. La baseline « jamais de panne » a une exactitude de 0,864, un rappel de 0,000 et ne signale aucune panne.

## Seuil d'alerte
Seuil utilisé : 0,15

Le seuil vient de l'ADR 009 : une panne ratée coûte 10 000 DH et une fausse alerte 1 500 DH. Il minimise le coût sur le jeu de test à 348 500 DH pour 1 000 relevés, avec 119 vrais positifs, 119 faux positifs et 17 faux négatifs.

## Ce qui compte pour le modèle
Les coefficients standardisés placent vibration_mm_s en tête, suivie généralement de temperature_c, runtime_hours et load_pct ; l'ordre exact doit être confirmé par les sorties d'explication. L'importance par permutation mesure une baisse d'average precision quand chaque variable est mélangée. /v1/explain indique la base du logit et la contribution exacte de chaque variable pour un relevé.

## Limites
Les données sont synthétiques et ne représentent pas toutes les machines, opérations ou incidents réels. Des variables telles que le niveau de maintenance, le modèle exact de machine, l'humidité ou la qualité des pièces sont absentes. Les résultats hors des plages observées, notamment les valeurs limites des capteurs, peuvent être moins fiables. Les explications décrivent les corrélations du modèle et ne prouvent pas une cause physique.

## Usage prévu
MaintAI est prévu pour prioriser les inspections de maintenance à partir de relevés de capteurs. Il ne remplace ni le diagnostic d'un technicien, ni les procédures de consignation, ni une décision de sécurité.
