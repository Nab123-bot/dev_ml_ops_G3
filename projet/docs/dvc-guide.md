# Guide DVC (Sprint 6)

## Telecharger depuis Google Drive (depuis `projet/`)

```powershell
python scripts/pull_data.py
```

`dvc pull` ne sait pas lire un lien de partage Google Drive : son acces direct exige un projet Google Cloud.
Le script fait donc le telechargement, sans compte Google :

1. `drive_manifest.json` associe chaque empreinte DVC a un fichier du
   [dossier Drive du projet](https://drive.google.com/drive/folders/1LPvMJiizJBXtKkmrscFd0uGjjQGl4O0H).
2. Chaque fichier est telecharge, verifie par son MD5 et range dans `.dvc/drive` (ignore par Git).
3. `dvc pull` lit ce dossier, qui est le remote par defaut `drive`.

Un telechargement interrompu reprend au fichier manquant. Ensuite, `dvc pull` seul restaure les fichiers sans reseau.
Prevoir 1,1 Go libre : stockage, cache DVC et fichiers de travail.

| Contenu | Suivi par |
|---|---|
| `data/`, `models/`, `reports/raw_validation.json` | `dvc.yaml` et `dvc.lock` |
| `mlflow_data/` (base SQLite et artefacts) | `mlflow_data.dvc` |

Il n'y a pas de `data.dvc` : ces fichiers sont deja des sorties du pipeline, et DVC refuse de suivre
deux fois le meme fichier.

Si `mlflow_data/` a change sur le poste (serveur lance, promotion), `dvc pull` demande avant de le remplacer :
arreter le serveur MLflow, copier le dossier ailleurs, puis `python scripts/pull_data.py --force`.

### Publier une nouvelle version

Apres `dvc repro` ou `dvc add mlflow_data`, `dvc push -r drive` ecrit les nouveaux fichiers dans `.dvc/drive`, pas en ligne.
Pour les partager :

1. Deposer ces fichiers dans le dossier Drive.
2. Ajouter pour chacun une ligne `"empreinte": "identifiant Drive"` dans `drive_manifest.json`. L'empreinte est le nom du
   sous-dossier suivi du nom du fichier ; l'identifiant est dans le lien de partage du fichier.
3. Valider `drive_manifest.json`, `dvc.lock` et `mlflow_data.dvc` dans Git. Un test verifie que rien ne manque.

## Stockage local (facultatif, une fois par poste, depuis `projet/`)

```powershell
.\scripts\setup_dvc.ps1                              # C:\dvc-stockage\energyflow
.\scripts\setup_dvc.ps1 -Remote "D:\mon\stockage"    # autre chemin
```

Le chemin est ecrit dans `.dvc/config.local`, jamais dans Git. Un remote sur un disque local
n'est pas partage : l'equipe utilise le dossier Google Drive.

## Pipeline

`ingest -> validate -> prepare -> features -> train -> evaluate -> register`

```powershell
.\scripts\start_mlflow.ps1       # autre terminal
dvc repro
dvc status
dvc dag
dvc metrics show
dvc metrics diff
dvc params diff
dvc exp show
dvc push
dvc pull
python scripts/validate_pipeline.py
```

## Etat verrouille

`dvc.lock` a ete produit avec BDG2 le 22 decembre 2026 (10 batiments, 140 754 observations).
`reports/evaluation.json` et `reports/decision.json` sont suivis par Git.

## Acquisition des donnees et panne DNS

L'echec precedent venait du reseau de l'environnement d'execution : l'hote
`media.githubusercontent.com` n'y etait pas resolu. L'adresse est correcte et repond (HTTP 200).
Diagnostic sur un poste : `Resolve-DnsName media.githubusercontent.com`.

Acquisition manuelle : ouvrir chaque adresse dans un navigateur (prefixe
`https://media.githubusercontent.com/media/buds-lab/building-data-genome-project-2/master/`),
enregistrer le fichier dans `data/raw/`, puis relancer `dvc repro`.

| Fichier | Adresse | Octets | SHA-256 |
|---|---|---:|---|
| `electricity_cleaned.csv` | `data/meters/cleaned/electricity_cleaned.csv` | 174 977 911 | `b6ffc9b4dfcefe5c753594730a08ae822b0d50fec6815abb8f185591e6c630a3` |
| `metadata.csv` | `data/metadata/metadata.csv` | 272 024 | `992d0b29f24f96ad4332bc4dbb534b7bdd7dd2689aad093f94e93068ecddca02` |
| `weather.csv` | `data/weather/weather.csv` | 19 457 782 | `a8189f1c6acdf3b9933a9e6354b8e7c1278cd56a7075929623a17565d44f04bd` |

Controle : `Get-FileHash data\raw\*.csv`. Les empreintes sont celles des pointeurs Git LFS officiels.
Un telechargement non conforme est refuse. Des fichiers deja presents mais differents sont acceptes
(tests, sous-ensembles) et marques `non-BDG2` dans `reports/raw_validation.json` et dans MLflow.

Schema constate : 17 544 heures consecutives (2016-2017), 1 578 compteurs electriques, tous decrits
dans les metadonnees, aucune valeur negative. Unite : kWh, conversion depuis les kBTU deja faite
par BDG2 pour le site Panther.

`ingest` utilise `persist: true` : des CSV deja presents (acquisition manuelle) sont conserves.
`dvc repro` ne verifie pas si la source distante BDG2 a change.

Revenir a une version : `git checkout <commit>` puis `dvc checkout` (ou `dvc pull`).

## Parametres

`params.yaml` est lu par `config.py`. Les retards (1, 24, 48, 168) et fenetres (24, 168) restent
dans `features.py` : les noms de colonnes en dependent aussi dans `data.py` et `baselines.py`.
Modifier ce code relance les stages concernes. Les variables `BDG2_*` priment sur `params.yaml`
mais DVC ne les voit pas : ne pas les definir lors d'un `dvc repro`.

## Limites de reproductibilite

- XGBoost et LightGBM utilisent 2 threads : ecarts numeriques possibles entre machines.
- Durees, identifiants de run et `quality_report.json` changent a chaque execution ;
  un `dvc repro --force` change donc les empreintes meme si les scores sont identiques.
- `train.py` recalcule les variables en memoire (0,4 s) car le decoupage est fige avant leur creation.
  `features.parquet` leur est strictement identique : le stage `train` le verifie et echoue sinon.
- `evaluate` reecrit aussi les figures et CSV de `artifacts/`, suivis par Git.
- Le registre MLflow est hors de DVC : `dvc status` reste « a jour » s'il est vide ou efface.
  Controler avec `python scripts/validate_pipeline.py --registry` ; sinon `dvc repro --force train`
  puis `dvc repro`.
- Modifier un module de `monprojet/` non liste dans `dvc.yaml` (exemple : `promotion.py`) ne relance pas
  `train`, mais la promotion exige le code de l'entrainement : relancer `dvc repro --force train`.
- Apres un `dvc repro`, `git checkout artifacts` annule les ecarts d'arrondi (1e-16) des figures.

## Licence des donnees

BDG2 v1.0, DOI 10.5281/zenodo.3887306. La fiche Zenodo indique CC BY 4.0, le fichier LICENSE du depot
GitHub CC BY-SA 4.0. Citer la source dans tous les cas et, par prudence, appliquer CC BY-SA 4.0 a toute
redistribution, y compris par un remote DVC partage.
