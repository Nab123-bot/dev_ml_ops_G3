# Suivi des sprints Data Engineering

## Sprint 1 - termine

- Audit du code, des tests et du rapport: termine.
- Tests initiaux: 8/8 passes le 17 decembre 2026.
- Dataset, cible, unite et risques de fuite: documentes.
- Configuration et architecture: implementees.

## Sprint 2 - termine

- Acquisition BDG2 reproductible: implementee.
- Ingestion CSV/Parquet et lots: implementee.
- Nettoyage, jointures, Pandera, Parquet et rapport JSON: implementes.
- Tests data quality: implementes. Validation finale: 16/16 tests passes le 17 decembre 2026.
- Execution BDG2 reelle: 175 440 mesures candidates, 140 754 observations finales, 10 batiments, periode du 2 janvier 2016 13:00 au 31 decembre 2017 23:00.
- Validation Pandera passee; 0 ligne sans metadonnees, 0 ligne sans meteo, 281 valeurs atypiques IQR signalees et conservees.
- Les statistiques detaillees restent dans `data/processed/quality_report.json` et sont regenerees a chaque execution.

## Hors perimetre

Modelisation probabiliste, optimisation, application, deploiement et sprints 3 a 10.
