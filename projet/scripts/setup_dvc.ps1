# Remote DVC individuel, ecrit dans .dvc/config.local (non versionne).
param([string]$Remote = "C:\dvc-stockage\energyflow")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $Remote | Out-Null
dvc remote add --local --force -d energyflow $Remote
if ($LASTEXITCODE -ne 0) { throw "Configuration du remote DVC impossible" }
dvc remote list
