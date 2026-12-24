# Rapport d'évaluation du champion · BDG2, 22 décembre 2026

Modèle `EnergyFlow-Forecaster` version 2, alias `champion`. Forêt aléatoire pour la prévision
ponctuelle, trois LightGBM pour Q10, Q50 et Q90. Run MLflow `edbf1a8952684491b5ca3f7882d9f513`,
commit `fe19aeb`, Parquet préparé `a880ba7c…`, Python 3.12.3 sous Linux.
Valeurs complètes dans `reports/evaluation.json`.

## Critères d'acceptation (seuils inchangés, section 5 de l'étude de conception)

| Critère | Seuil | Validation | Test |
|---|---|---:|---:|
| Gain MAE sur la meilleure référence saisonnière (J−1) | ≥ 10 % | 22,55 % | **15,07 %** |
| Couverture Q10–Q90 | 75 à 85 % | 76,22 % | **80,28 %** |
| Croisements après tri | 0 | 0 | 0 |
| MAE (kWh) | — | 4,944 | **5,344** |
| RMSE (kWh) | — | 10,952 | 10,561 |

Le schéma, les artefacts, l'origine du code et les 66 tests ont aussi été contrôlés lors de la
promotion, acceptée le 22 décembre 2026 à 17:40 UTC.

## Comparaison aux résultats historiques de la personne 2

Le Parquet régénéré a la même empreinte SHA-256. MAE, gain et couverture de test sont reproduits.

Une seule différence : XGBoost obtient 5,408 kWh en validation au lieu de 5,254, car la recherche
retient une autre des trois combinaisons. Celle retenue sous Windows (150 arbres, profondeur 6)
obtient ici 7,660 en validation croisée au lieu de 7,503 et passe derrière une autre (7,574).
Une exécution sous Windows 10 (Python 3.12.10) avec le même code redonne 5,254 : l'écart vient de la
plateforme.
Le modèle retenu ne change pas : la forêt reste meilleure dans les deux cas (4,944).

## Points à transmettre à la personne 2

Aucun ne bloque la promotion. Les algorithmes n'ont pas été modifiés.

- La couverture de validation (76,22 %) est proche du plancher de 75 %.
- La couverture de test varie selon le bâtiment : 72,1 % pour Hannah, 72,9 % pour Jerome,
  91,2 % pour Lorriane. Le critère global masque ces écarts.
- La prévision ponctuelle sort de l'intervalle Q10–Q90 sur 2,10 % des heures de test, car elle
  vient d'un autre modèle que les quantiles. Exemple : Jerome, 18 septembre 2017 à 0 h,
  413,10 kWh pour un intervalle de 364,22 à 390,41.
- Les MAE les plus élevées concernent Teofila (12,73 kWh) et Jerome (10,49 kWh).

## Limites

Dix bâtiments d'un seul site (Panther) et une seule période de test, déjà consultée par la
personne 2 : elle confirme le résultat mais n'est plus un test vierge.
