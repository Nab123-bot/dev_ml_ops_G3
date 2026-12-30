# Guide MLflow (Sprint 5)

## Demarrage (PowerShell, depuis `projet/`)

```powershell
python -m pip install -r requirements.txt
.\scripts\start_mlflow.ps1          # terminal 1 : http://127.0.0.1:5000
dvc repro                           # terminal 2
```

La base SQLite et les artefacts sont dans `projet/mlflow_data/` (ignore par Git, conserve apres arret).
Le serveur doit tourner pendant les stages `train`, `evaluate` et `register`.

## Contenu d'une experience (`EnergyFlow-AI`)

Un run parent `training-<modele>` (metriques `train_*`, `val_*`, `test_*`, bundle, signature,
figures, fiche du modele, versions) et 12 runs enfants (9 regresseurs, 3 quantiles).
Les trois references (naive, J-1, J-7) sont des metriques du parent.
La selection utilise `val_mae` uniquement (logique existante de `train.py`).

Tag `data_origin` : `BDG2` si les trois sources ont les empreintes officielles, sinon `non-BDG2`.
Filtre dans l'interface : `tags.data_origin = "BDG2"`. Les tests utilisent des registres temporaires.
Autres tags : `data_sha256`, `git_commit`, `git_dirty`, `code_sha256`.

Etat au 22 decembre 2026 : deux versions BDG2 aux metriques identiques. La version 1 a ete refusee
(code modifie depuis l'entrainement), la version 2 est `champion`.

## Promotion et rollback

```powershell
python -m monprojet.mlops.promotion               # candidate -> champion
python -m monprojet.mlops.promotion --version 3
python -m monprojet.mlops.rollback --list         # comparaison des versions
python -m monprojet.mlops.rollback --version 2
```

Criteres, tous obligatoires :

| Controle | Regle |
|---|---|
| Artefacts et evaluation finale | presents dans le run |
| Schema d'entree | signature = `feature_schema.json` = colonnes du modele |
| Validation et test | gain MAE >= 10 % sur la meilleure reference saisonniere |
| Validation et test | couverture Q10-Q90 entre 75 et 85 %, aucun croisement apres tri |
| Champion existant, memes donnees | `val_mae` pas moins bonne |
| Code | identique a celui de l'entrainement |
| Tests | `pytest` reussi au moment de la promotion |

Les seuils viennent de la section 5 de l'etude de conception, definis **sur le test**.
Leur application a la validation est un choix MLOps supplementaire, a valider par l'equipe.
Le test sert de controle final go/no-go : ne pas iterer sur les reglages pour le faire passer.

Chaque decision est journalisee dans les tags du modele enregistre et dans `reports/decisions.jsonl`.
Le rollback n'accepte que des versions deja approuvees.

Les modeles sont serialises avec cloudpickle : ne charger que des modeles d'un registre de confiance.
