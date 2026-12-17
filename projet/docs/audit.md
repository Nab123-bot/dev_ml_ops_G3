# Audit technique - Sprints 1 et 2

## Etat initial

Le 17 decembre 2026, les 8 tests initiaux passent sous Python 3.12.10. Le projet etait un squelette ML fonctionnel mais configure pour `data/cantine_repas.csv`, cible `repas_servis`, sans ingestion energetique, controle qualite, contrat de donnees ni stockage Parquet.

## Ecart entre rapport et code

Le rapport retient Building Data Genome Project 2 (BDG2), une prevision horaire a 24 h et une consommation electrique en kWh par heure apres validation des unites. Le code initial traitait des repas quotidiens. Il manquait la meteo, les metadonnees, la validation Pandera, les trois niveaux de stockage et le rapport qualite.

## Dependances et architecture

`pandera`, `pyarrow` et `requests` ont ete ajoutes. Le pipeline separe les donnees `raw`, `interim` et `processed`, et limite par defaut la preparation a 10 batiments deterministes pour respecter 16 Go de RAM. Les fichiers sources volumineux restent hors Git.

## Risques de fuite

- Le split doit rester chronologique; un split aleatoire exposerait le futur au modele.
- Les retards de consommation devront etre crees apres le split, sans utiliser de valeurs posterieures a la date de decision.
- Toute imputation apprise doit etre ajustee sur l'entrainement uniquement.
- La meteo future observee constitue un scenario « meteo connue » et ne doit pas etre presentee comme disponible en production.

## Source et licence

BDG2 v1.0, DOI `10.5281/zenodo.3887306`, contient 3 053 compteurs et 1 636 batiments sur 2016-2017. La distribution GitHub consultee est sous CC BY-SA 4.0. Cible retenue: `meter_reading`, electricite horaire, unite annoncee kWh/h sous reserve de controle des metadonnees par site.

## Limites

Les valeurs atypiques sont signalees et conservees. Les fichiers BDG2 « cleaned » ont deja subi un nettoyage amont; le rapport qualite du projet ne doit donc pas etre interprete comme un audit des mesures brutes originales.
