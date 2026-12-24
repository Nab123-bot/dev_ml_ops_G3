# Installation sous Windows 11

Procédure vérifiée sous Windows 10 ; à confirmer sous Windows 11.

Prérequis : Python 3.12 (64 bits), Git, 5 Go libres. Commandes PowerShell, depuis `projet/`.

```powershell
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
.\scripts\setup_dvc.ps1            # C:\dvc-stockage\energyflow
.\scripts\verify_windows.ps1       # contrôle complet, résultat dans reports\windows_check.txt
```

`verify_windows.ps1` contrôle Python, les dépendances, la mémoire, `start_mlflow.ps1`, le refus d'un
port occupé, la persistance SQLite, `setup_dvc.ps1` et les tests. Il utilise le port 5055 et un
dossier temporaire : le vrai registre n'est pas touché.

## Obtenir le champion

Le registre MLflow n'est pas dans Git. Deux possibilités :

1. **Reprendre le registre existant** : `python scripts/pull_data.py` (voir [dvc-guide.md](dvc-guide.md)), ou extraire `energyflow-ai-complet.zip`, qui contient déjà
   `mlflow_data\`, les données et les modèles, puis lancer une fois `dvc commit --force` pour remplir
   le cache DVC. `dvc status` doit ensuite être à jour.
2. **Reconstruire** : démarrer le serveur, puis `dvc repro --force` et
   `python -m monprojet.mlops.promotion`.

```powershell
.\scripts\start_mlflow.ps1                          # terminal 1, port 5000
python scripts\validate_pipeline.py --registry      # terminal 2
python scripts\example_forecast.py
```

## Problèmes fréquents

- **Port 5000 occupé** : `Get-NetTCPConnection -LocalPort 5000` donne le processus. Autre port :
  `.\scripts\start_mlflow.ps1 -Port 5001` et `$env:MLFLOW_TRACKING_URI = "http://127.0.0.1:5001"`.
- **`dvc status` signale tous les scripts** : fins de ligne CRLF d'un ancien clone. Cloner à nouveau.
- **Mémoire** : fermer les autres serveurs MLflow avant `dvc repro` ; besoin total d'environ 3 Go.
- **Téléchargement BDG2 bloqué** : voir l'acquisition manuelle dans [dvc-guide.md](dvc-guide.md).
