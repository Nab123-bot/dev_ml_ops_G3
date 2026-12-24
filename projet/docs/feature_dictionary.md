# Entrées de la prévision quotidienne

Le contrat couvre un compteur électrique horaire par bâtiment. Toutes les heures sont locales. Le jour J est prévu à minuit, après réception de J−1. La fonction `build_features(..., daily=True)` applique cette convention. Le mode par défaut sert aux calculs à un pas.

| Variables | Information disponible |
|---|---|
| building_id, site_id, primaryspaceusage, sqm, yearbuilt, numberoffloors | Métadonnées stables. Le nombre d'étages est entièrement absent et ignoré par l'imputation sur Panther. |
| hour, day, day_of_week, month, quarter, season, is_weekend | Calendrier de l'heure cible. Lundi vaut 0. Décembre à février forment la saison 1. |
| hour, day_of_week, month avec suffixes _sin et _cos | Cycles de 24, 7 et 12 positions. Aucun calendrier local de jours fériés validé. |
| lag_1, last_known | Mesure de 23 h la veille et dernière mesure disponible avant minuit. |
| lag_24, lag_48, lag_168 | Même heure un, deux ou sept jours auparavant. Une lacune reste manquante. |
| rolling_mean_24, rolling_mean_168, rolling_std_24, rolling_min_24, rolling_max_24 | Fenêtres horaires terminées avant minuit, calcul sur valeurs présentes. |
| air_temperature, dew_temperature, sea_level_pressure, wind_speed, wind_direction, precipDepth1HR, cloudCoverage | Observations de la veille à la même heure. Le point de rosée renseigne sur l'humidité. |

Prévoir au moins sept jours d'historique pour les retards complets. Les statistiques de remplacement, l'échelle et les catégories sont apprises dans chaque train. Une catégorie inconnue produit un encodage nul. Les dates et la cible directe sont exclues. Le fichier local `models/feature_schema.json` donne les colonnes dans leur ordre exact.
