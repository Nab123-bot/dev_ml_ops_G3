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

## Sprint 3 - valide le 17 decembre 2026

Parquet et rapport Pandera regeneres par les scripts existants. Notebook execute sur le train, dix figures EDA, dictionnaire de variables, decoupage par jour et tests anti-fuite disponibles.

## Sprint 4 — validé le 17 décembre 2026

Les sept régressions ont été comparées, dont XGBoost 3.4.1. Recherche temporelle pour Random Forest, XGBoost et LightGBM. Random Forest retenue en validation. Gain de 15,07 % en MAE et couverture de 80,28 % sur le test. Les 1 050 journées bâtiment ont 24 sorties chacune. Les 27 tests passent sous Python 3.12.10 avec 203 avertissements concernant le retard hebdomadaire absent dans certains plis synthétiques et les noms des variables LightGBM. La simulation de planning relève d’un autre lot.

Voir [le rapport](choix-modele.md) et [la fiche du modèle](model_card.md).

## Sprint 5 - valide sur BDG2 sous Linux et Windows 10 le 22 decembre 2026, Windows 11 a confirmer

Suivi, registre et promotion verifies sur donnees reelles : champion version 2, MAE test 5,344 kWh,
gain 15,07 %, couverture 80,28 %. Rollback verifie sur un registre de test isole.
`start_mlflow.ps1` verifie sous Windows 10. Reste : la meme verification sous Windows 11.

## Sprint 6 - valide sur BDG2 sous Linux et Windows 10 le 22 decembre 2026, Windows 11 a confirmer

`dvc.lock` produit avec BDG2 et versionne. Reproductibilite, restauration d'une version des donnees,
`dvc push` et `dvc pull` verifies. `setup_dvc.ps1` verifie sous
Windows 10. Reste : la meme verification sous Windows 11.

Voir [le rapport](rapport-sprints-5-6.md) et [les tests](rapport-tests.md).

## Sprints 7 et 8 - corrigés et validés sous Linux le 23 décembre 2026

`/predict` échouait avec le vrai champion. Corrigé, puis testé avec un vrai modèle et dans Docker.
Voir [le rapport d'origine](rapport-sprints-7-8.md) et [les corrections](rapport-sprints-9-10.md).

## Sprint 9 - validé sous Linux et Windows 10 le 23 décembre 2026, Windows 11 à confirmer

Images, profils Compose, CI, 184 tests, couverture de 98 %, démarrage depuis une copie propre.
[Première CI verte sur GitHub](https://github.com/MEEDamrane/dev_ml_ops_G3/actions/runs/51212926277). Reste : démarrage sous Windows 11.

## Sprint 10 - validé sous Linux et Windows 10 le 23 décembre 2026

Métriques, trois tableaux de bord, huit alertes, dérive et performance sur BDG2, réentraînement et rollback en copie
isolée. Le suivi montre une faiblesse réelle du modèle du 23 au 31 décembre.
Reste : relecture et fusion dans `main` par l'équipe.

Voir [la validation finale](rapport-validation-finale.md).
