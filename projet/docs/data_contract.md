# Contrat de donnees EnergyFlow AI

Le livrable canonique est `data/processed/energy_hourly.parquet`; le rapport associe est `quality_report.json`.

- Cle unique: (`timestamp`, `building_id`).
- Cible: `meter_reading`, flottant non nul et superieur ou egal a zero.
- Horodatage: datetime valide, ordre chronologique par batiment, heure locale du site BDG2.
- Identifiant: caracteres alphanumeriques, tiret ou underscore.
- Granularite attendue: une observation par batiment et par heure; les lacunes restent explicites.
- Aucune imputation statistique n'est effectuee par le lot Data Engineering.
- Les jointures metadonnees sont `many_to_one`; les jointures meteo sont `many_to_one` sur (`timestamp`, `site_id`).
- Les anomalies IQR sont signalees, non supprimees.

Le membre ML doit effectuer un split chronologique avant toute imputation ou creation de retards. Le membre application ne doit fournir que des variables connues au moment de la prevision. Le membre MLOps peut regler le sous-ensemble via `.env.example`.
