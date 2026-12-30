# Évaluation EnergyFlow AI · 17 décembre 2026

## Protocole

Prévoir les 24 mesures électriques du jour à minuit local. Sur 175 440 mesures candidates, le pipeline BDG2 a validé 140 754 observations de 10 bâtiments du site Panther. Il conserve 281 anomalies IQR. L'unité est le kWh sur l'heure selon la [conversion BDG2 pour Panther](https://github.com/buds-lab/building-data-genome-project-2/wiki/BDG-Kaggle-mapping). Aucune deuxième conversion des données nettoyées.

Les fractions 70/15/15 portent sur les jours communs. L'entraînement se termine le 4 juin 2017 (90 419 lignes), la validation le 17 septembre (25 143), le test le 31 décembre (25 192). L'historique avance chaque jour avec les observations effectivement disponibles. Les modèles restent fixes. Le test ne sert à aucun réglage.

## Comparaison en validation

Douze modèles ajustés hors essais de recherche, dont deux constantes, sept régressions et trois LightGBM quantiles. Trois références historiques supplémentaires sans ajustement. La mise à jour vers XGBoost 3.4.1 a permis de terminer la comparaison avec les mêmes plis et critères. Le test déjà évalué a été rejoué sans modifier les réglages en fonction des scores de test.

| Modèle | MAE kWh | RMSE kWh | R² | WAPE % | Ajustement et recherche (s) | Prédiction du lot (s) |
|---|---:|---:|---:|---:|---:|---:|
| Moyenne | 99,000 | 140,304 | 0,000 | 87,54 | 0,43 | 0,028 |
| Médiane | 96,412 | 153,044 | −0,190 | 85,25 | 0,27 | 0,035 |
| Dernière valeur | 14,317 | 28,085 | 0,960 | 12,66 | — | — |
| J−1 | 6,340 | 14,239 | 0,990 | 5,61 | — | — |
| J−7 | 7,640 | 18,078 | 0,983 | 6,75 | — | — |
| Régression linéaire | 7,141 | 13,387 | 0,991 | 6,31 | 0,32 | 0,026 |
| Ridge | 7,141 | 13,387 | 0,991 | 6,31 | 0,28 | 0,025 |
| Arbre | 7,378 | 15,575 | 0,988 | 6,52 | 1,75 | 0,033 |
| **Random Forest** | **4,944** | 10,952 | 0,994 | 4,37 | 25,03 | 0,200 |
| Gradient Boosting | 5,647 | 11,559 | 0,993 | 4,99 | 9,11 | 0,049 |
| XGBoost | 5,254 | 11,299 | 0,994 | 4,65 | 3,13 | 0,048 |
| LightGBM | 5,475 | 10,804 | 0,994 | 4,84 | 1,79 | 0,061 |

Les références saisonnières disposent chacune de 25 086 mesures en validation. La MAE de validation des modèles ajustés détermine le choix. LightGBM est plus rapide et présente une RMSE légèrement moindre. La forêt réduit davantage l'erreur absolue. Sa structure est moins lisible qu'un arbre seul.

La recherche aléatoire teste trois combinaisons par famille sur 10 000 lignes du train, trois plis chronologiques croissants puis ajustement complet. MAE moyenne et écart type de la meilleure combinaison sur les plis, 6,650 ± 0,719 pour la forêt, 6,900 ± 0,695 pour LightGBM et 7,503 ± 1,123 pour XGBoost. XGBoost utilise 150 arbres, profondeur 6, taux 0,2, fraction de lignes 1 et fraction de colonnes 0,9. Forêt retenue avec 100 arbres, profondeur libre, minimum 5 observations pour diviser, 4 par feuille, sous-échantillon bootstrap de 20 %, graine 42.

## Test indépendant

- MAE 5,344 kWh, RMSE 10,561 kWh, R² 0,9945 et WAPE 4,90 %. Temps de prédiction ponctuelle de 0,172 s pour 25 192 lignes. Entraînement complet en 47,04 s avec un pic de mémoire résidente du processus de 731 Mo.
- Sur les 25 176 lignes communes, MAE de 5,345 contre 6,293 à J−1, 9,515 à J−7 et 14,124 pour la dernière valeur. **Gain de 15,07 %** sur la meilleure référence saisonnière, seuil de 10 % atteint.
- **Couverture de 80,28 %** dans la plage exigée de 75 à 85 %. Largeur moyenne de 16,506 kWh. Croisements bruts sur 3,66 % des lignes, aucun après tri des trois sorties par ligne. Pertes pinball corrigées de 1,368, 2,695 et 1,356 aux quantiles 10, 50 et 90 %.
- Les 1 050 journées bâtiment comportent chacune 24 prévisions, soit 25 200 sorties. Huit heures sans mesure réelle sont exclues des scores. Les 24 prévisions du premier jour complet ont été reproduites avec la fonction applicative. Voir le [profil des quantiles](../artifacts/figures/quantiles.png).

## Vérification des scripts et des tests

Les 27 tests automatisés ont réussi sous Python 3.12 dans Docker, sans échec ni test ignoré. Les 203 avertissements comprennent 168 signalements du retard hebdomadaire absent dans certains plis des données synthétiques et 35 avertissements liés aux noms des variables LightGBM. Les tests utilisent des données temporaires isolées.

Une exécution séparée sur les fichiers BDG2 déjà téléchargés a reproduit la MAE de 5,344 kWh sur 25 192 mesures. Les 32 fichiers Python du conteneur et du projet avaient les mêmes empreintes SHA-256. Le gain saisonnier et la couverture ont aussi été recalculés à partir des observations et des prévisions sauvegardées.

## Limites

La MAE atteint 11,51 kWh au-dessus du 95e percentile global du train contre 4,91 ailleurs. Ce seuil favorise les grands consommateurs. À midi la MAE atteint 6,68. Teofila présente la MAE la plus élevée (12,73), avec une sous-estimation de 144,48 le 10 décembre 2017 à 7 h. Les classes de température de la veille affichent des MAE de 5,12 à 5,60. Voir les [diagnostics](../artifacts/figures/errors.png).

Sur 500 lignes de validation avec trois permutations, lag_24, le bâtiment et la moyenne hebdomadaire dominent. L'importance interne privilégie l'indicateur du bâtiment Jerome. Ces associations dépendent des corrélations et ne démontrent aucune causalité. SHAP n'a pas été exécuté. Un seul site et une seule période de test limitent la généralisation.
