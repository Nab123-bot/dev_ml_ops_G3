# Guide de monitoring

```powershell
docker compose --profile monitoring up -d
```

Grafana ouvre directement le dossier **EnergyFlow AI**. Sources de données et tableaux de bord sont
chargés depuis `monitoring/grafana/` : aucune configuration manuelle.

| Tableau | Contenu |
|---|---|
| API Monitoring | disponibilité, requêtes, codes HTTP, taux d'erreur, p50, p95, p99, alertes actives |
| Model Monitoring | version active, prévisions, inférence, dérive, performance sur valeurs réelles |
| Infrastructure Monitoring | CPU, RAM, disponibilité et état de chaque conteneur |

## D'où viennent les mesures

| Source | Mesures |
|---|---|
| `GET /metrics` de l'API | requêtes, erreurs, latences, prévisions, taille des lots, état du modèle |
| Derniers rapports de `monitoring_data/reports/` | dérive et performance, exposées par l'API |
| `containers` (`monitoring/container_exporter.py`) | CPU, mémoire et état des conteneurs, via l'API Docker |
| `blackbox` | réponse HTTP de l'API, Streamlit, MLflow et Grafana |

Aucun label ne contient d'identifiant de requête, de bâtiment ou d'horodatage : le nombre de séries reste borné.

## Rapport de dérive et de performance

```powershell
docker compose run --rm drift
docker compose run --rm drift python -m monitoring.drift.report --current-start 2017-12-01
```

Pour de nouvelles mesures : `--observations fichier.parquet`, au format de `energy_hourly.parquet`.
Chaque exécution conserve un rapport JSON et Markdown horodaté.

Le programme sépare trois questions :

| Question | Réponse fondée sur | Ce que cela ne prouve pas |
|---|---|---|
| **Data Drift** : les entrées ont-elles changé ? | distributions des variables | une baisse de performance |
| **Prediction Drift** : les sorties ont-elles changé ? | distribution des prévisions | que ces prévisions sont fausses |
| **Concept Drift** : la relation entre les deux a-t-elle changé ? | erreurs sur valeurs réelles | non évaluable sans mesure réelle |

**Règles de décision.**

- La référence est la période d'entraînement du champion, pour les mêmes bâtiments et les mêmes mois.
  Sinon, l'hiver comparé à l'année entière serait toujours une « dérive ».
- Une variable numérique dérive si PSI > 0,2 **et** KS > 0,1, et si l'écart dépasse le hasard
  d'échantillonnage. Avec des milliers d'heures, une p-value seule signalerait des écarts sans importance.
- Les moyennes glissantes sont calculées une fois par jour : elles comptent pour un jour, pas pour 24 heures.
- Une erreur n'est calculée que si une mesure existe pour le même bâtiment et le même horodatage. En dessous
  de 168 heures appariées, le résultat reste « provisoire » et ne déclenche rien.
- Une dégradation est « confirmée » si le gain passe sous le seuil de `params.yaml`, ou si la MAE dépasse
  1,25 fois celle du champion sur sa période de test, pour les mêmes bâtiments.

**Pourquoi pas Evidently ?** Il s'installe avec nos dépendances (version 0.7.23 essayée le 23 décembre 2026).
Les tests nécessaires tiennent en une page avec SciPy, déjà présent. Cela évite d'alourdir l'image et
permet la référence saisonnière et la correction d'échantillonnage ci-dessus.

## Alertes

Huit règles dans `monitoring/prometheus/alerts.yml`, visibles dans Prometheus (`/alerts`) et Grafana.

| Alerte | Condition |
|---|---|
| `ApiIndisponible` | API injoignable pendant 1 min |
| `ModeleIndisponible` | aucun champion chargé pendant 2 min |
| `ServiceIndisponible` | Streamlit, MLflow ou Grafana injoignable pendant 2 min |
| `TauxErreurEleve` | plus de 5 % de réponses 5xx |
| `LatenceExcessive` | p95 de `/predict` au-dessus de 2 s pendant 5 min |
| `DeriveDonneesImportante` | plus de 30 % des variables en dérive |
| `PerformanceDegradee` | détérioration confirmée sur valeurs réelles |
| `CouvertureHorsCriteres` | couverture hors de l'intervalle 75-85 % de `params.yaml` |

Les seuils techniques et leur justification sont dans `monitoring/config.yaml`. Une variable
`ENERGYFLOW_THRESHOLD_<NOM>` peut les remplacer. Les critères du modèle viennent uniquement de
`params.yaml` et ne peuvent pas être assouplis par l'environnement.

Aucune notification par courriel ou messagerie n'est configurée : il faudrait un compte et des secrets.
Pour en ajouter, utiliser les *contact points* de Grafana.

Tester les règles sans attendre une panne :

```powershell
docker run --rm -v "${PWD}/monitoring/prometheus:/p:ro" -w /p --entrypoint promtool prom/prometheus:v3.17.0 test rules alerts_test.yml
```

## Que faire quand une alerte se déclenche

1. Lire le dernier `monitoring_data/reports/rapport_*.md`.
2. Panne de service : `docker compose logs --tail 100 <service>`. L'API recharge seule le champion au
   retour de MLflow.
3. Dérive sans baisse de performance : surveiller, ne pas réentraîner par réflexe.
4. Performance dégradée : suivre la procédure de réentraînement ou de rollback de
   [gouvernance.md](gouvernance.md).

## Alimenter le suivi avec de vraies mesures passées

```powershell
python scripts/replay_predictions.py --start 2017-12-01 --end 2017-12-31
docker compose run --rm drift
```

Le script demande à l'API les prévisions de jours BDG2 déjà mesurés. C'est un rejeu de données réelles, à
présenter comme tel, et non du trafic d'utilisateurs.
