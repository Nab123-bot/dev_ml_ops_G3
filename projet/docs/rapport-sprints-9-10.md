# Rapport des sprints 9 et 10

Mesures du 23 décembre 2026, sur la pile Docker complète et les données BDG2 réelles. Machine : Linux x86-64,
4 processeurs virtuels, 16,9 Go de RAM, Docker 29.10.1. **Ce n'est pas un PC Windows 11.**

## Audit de départ

| Constat | Correction |
|---|---|
| `/predict` renvoyait une erreur 500 avec le vrai champion : colonnes du contrat absentes, défaut masqué par des tests sur `MagicMock` | contrat complet, testé avec un vrai modèle |
| `/model/info` et `/model/metrics` vides, `/buildings` toujours vide | valeurs lues dans MLflow et le Parquet |
| Plusieurs pages Streamlit ne fonctionnaient pas | pages reliées à l'API, erreurs expliquées |
| `/model/reload` ouvert à tous | en-tête `X-API-Key` obligatoire |
| API en NumPy 1.26, modèle entraîné en NumPy 2 | mêmes versions partout, vérifiées par un test |
| `projet/energyflow-mlops/` : double du projet. Données, modèles et base MLflow suivis par Git | retirés du suivi Git sur cette branche, DVC en est la source |
| `requests` 2.32.5 vulnérable (PYSEC-2026-2275) | 2.34.2 |

`monprojet/`, `dvc.yaml`, `dvc.lock` et `params.yaml` sont **inchangés**. Le champion y est lié par empreinte.

## Sprint 9 : Docker, CI/CD, qualité

- Quatre images, deux profils, plafonds mémoire. Voir [deployment-guide.md](deployment-guide.md).
- CI : format, lint, types, Compose, alertes, tests, couverture, images, démarrage. Aucun déploiement.
- Le contenu exact de Git, extrait dans un dossier vide avec un registre vide, démarre en 36 s (images déjà
  construites) et passe les tests de démarrage. L'API signale l'absence de champion par une erreur 503.

### Tests

| Exécution | Résultat |
|---|---|
| Suite complète, Linux | 184 réussis |
| Bout en bout sur le champion BDG2 réel et la pile Docker | 1 réussi |
| Suite complète dans le conteneur, lors de la promotion | 183 réussis, 2 ignorés (absents du conteneur : Docker et pile à tester) |
| [CI GitHub Actions](https://github.com/MEEDamrane/dev_ml_ops_G3/actions/runs/51212926277), pull request 14 | trois jobs réussis, 184 tests, couverture de 98 % |
| Ruff, format, Mypy, actionlint, règles Prometheus | aucune erreur |
| Couverture de `monprojet`, `api`, `frontend` et `monitoring` | **98 %** de 2 320 instructions, module le plus bas : 89 % |

Aucun module n'est exclu de la couverture.

### Dépendances

`pip-audit` signale deux failles sans correctif publié : CVE-2026-92786 (LightGBM, fichier de modèle malveillant)
et CVE-2026-137940 (Pillow, `ImageMath`). Le projet ne charge que ses propres modèles et n'utilise pas `ImageMath`.
À revoir à chaque nouvelle version.

## Sprint 10 : monitoring

### Résultat sur données réelles

310 journées de prévision rejouées par l'API (10 bâtiments, décembre 2017), 7 440 heures appariées :

| Mesure | Décembre 2017 | Période de test entière |
|---|---:|---:|
| MAE (kWh) | 6,288 | 5,344 |
| RMSE (kWh) | 12,704 | 10,561 |
| R² | 0,992 | voir MLflow |
| Gain sur la baseline saisonnière | **−3,46 %** | 15,07 % |
| Couverture Q10-Q90 | 78,12 % | 80,28 % |
| Croisements de quantiles | 0 | 0 |

Les prévisions de l'API sont identiques à celles de l'évaluation d'origine : écart maximal nul.

- **Data Drift** : 4 variables sur 17 (23,5 %), sous le seuil de 30 %. Référence : décembre 2016.
- **Prediction Drift** : stable, PSI de 0,066.
- **Concept Drift** : probable, l'erreur augmente sans dérive importante des entrées.
- L'alerte `PerformanceDegradee` se déclenche réellement.

Gain mensuel : septembre 21,6 %, octobre 24,1 %, novembre 21,2 %, décembre −3,5 %. En décembre, il vaut 12,5 %
jusqu'au 22 et −52,7 % du 23 au 31. **Interprétation :** le modèle n'a aucune variable de vacances. C'est une
hypothèse cohérente avec les dates, pas une preuve de cause.

### Réentraînement et rollback, dans une copie isolée

Le registre du projet n'a pas été touché. Données BDG2 réelles, 12 bâtiments au lieu de 10 pour obtenir une
nouvelle version des données.

| Étape | Résultat |
|---|---|
| Motif | performance dégradée, issue du rapport ci-dessus |
| Comparaison sur les mêmes 30 520 heures | champion v2 : MAE 5,698, gain 3,70 %. Candidat v3 : MAE 5,124, gain 13,41 % |
| Première promotion | **refusée** : un test mal isolé échouait dans le conteneur. Le champion est resté en service |
| Seconde promotion, test corrigé | acceptée, 12 contrôles sur 12, API passée en version 3 |
| Rollback vers la version 2 | réussi, API revenue en version 2 après rechargement |
| Rollback vers une version inexistante | refusé |

La comparaison favorise le candidat : le champion n'avait jamais vu les deux bâtiments ajoutés. Elle prouve que la
procédure fonctionne, pas que la version 3 doit remplacer la version 2.

Les essais ont aussi révélé deux défauts de l'image d'entraînement, corrigés : utilisateur inconnu pour DVC, et
paquet `xgboost-cpu` au lieu de `xgboost`.

### Pannes

| Situation | Comportement mesuré |
|---|---|
| MLflow arrêté | `/predict` répond toujours 200. Rechargement refusé (503), ancien modèle gardé |
| API redémarrée sans MLflow | `/health` 200, `/ready` et `/predict` 503 |
| Retour de MLflow | champion rechargé seul, prêt après 33 s |
| API arrêtée | Streamlit reste en ligne. Alerte `ApiIndisponible` active en moins de 90 s |
| Champion absent | 503 avec explication |
| Requête de 6 Mo | 413 |
| JSON invalide, jeton absent | 422, 401 |
| `docker compose down`, puis `up` | prêt en 42 s, champion, prévisions et séries Prometheus conservés |

Données invalides, historique insuffisant, CSV invalide, délai dépassé et dérive sur un jeu de test sont couverts
par les tests automatisés.

### Performances

`python scripts/benchmark.py --restart`, valeurs brutes dans [benchmark-2026-12-23.json](benchmark-2026-12-23.json).

| Mesure | Valeur |
|---|---:|
| Redémarrage de l'API : en vie, puis prête | 4,9 s, puis 10,3 s |
| Chargement du modèle | 5,5 s |
| Prévision de 24 h, un client (60 demandes) | moyenne 0,22 s, p95 0,27 s |
| Prévision de 24 h, quatre clients (60 demandes) | moyenne 0,96 s, p95 1,17 s |
| Débit | 4,1 prévisions par seconde |
| Lot de 20 prévisions | 3,4 s |
| CPU de l'API en charge | environ un cœur |

| Service | RAM au repos |
|---|---:|
| API | 265 Mo (463 Mo en charge) |
| MLflow | 366 Mo |
| Grafana | 273 Mo |
| Streamlit | 68 Mo |
| Prometheus, blackbox, containers | 67 Mo |
| **Total** | **environ 1,04 Go** |

Images : API 790 Mo, Streamlit 709 Mo, MLflow 942 Mo, entraînement 2,9 Go. L'API est lourde car elle doit charger
le modèle avec les bibliothèques de son entraînement.

L'API traite une prévision à la fois. Quatre clients attendent donc leur tour : c'est suffisant pour une
démonstration, pas pour de nombreux utilisateurs.

## Essai sous Windows 10

PC de Salah, 23 décembre 2026 : Windows 10 Pro 19045, **8 Go de RAM**, PowerShell 5.1, Python 3.12.10,
Docker 29.8.2 sous WSL2 (6 Go au maximum).

| Contrôle | Résultat |
|---|---|
| Suite de tests | 183 réussis, 2 ignorés, aucun échec, 18 min |
| Test réel de bout en bout, un des deux ignorés, relancé avec Docker | réussi. L'autre exige un socket Unix |
| `start_all.ps1 -CoreOnly -Build` | réussi, 5 min 47 s |
| `start_all.ps1` complet, `check_services.ps1` | réussis, 7 services, champion version 2 |
| `smoke_test.py --monitoring` | 10 contrôles sur 10 |
| `validate_project.py`, pile démarrée | aucun échec après la correction ci-dessous |

- **Défaut trouvé et corrigé :** sous Windows, `validate_project.py` ne retrouvait pas les fichiers dans `dvc.lock`
  à cause des barres inverses. Un test couvre maintenant ce contrôle.
- **8 Go suffisent tout juste :** la RAM libre est descendue à 0,4 Go avec le monitoring. Préférer `-CoreOnly`.
- Grafana utilisait 327 Mo sur les 384 autorisés.

## Non vérifié

- Exécution sur un PC Windows 11 de 16 Go.
