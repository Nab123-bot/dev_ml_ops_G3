# Demarre EnergyFlow AI dans Docker. A lancer depuis n'importe quel dossier.
#   .\scripts\start_all.ps1               services principaux et monitoring, plafonds du profil 16 Go
#   .\scripts\start_all.ps1 -CoreOnly     MLflow, API et Streamlit seulement (conseille avec 8 Go)
#   .\scripts\start_all.ps1 -Build        reconstruit les images
# Ne lance jamais d'entrainement et ne supprime aucun volume.
param([switch]$CoreOnly, [switch]$Build, [switch]$NoLimits)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Native([string]$Label) { if ($LASTEXITCODE -ne 0) { throw "$Label : code $LASTEXITCODE" } }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker est introuvable. Installer Docker Desktop (WSL2), puis rouvrir PowerShell."
}
docker info --format "Docker {{.ServerVersion}}, {{.NCPU}} CPU"
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop n'est pas demarre." }

if (-not (Test-Path ".env")) { python scripts/init_env.py; Native "Creation de .env" }
if (-not (Test-Path "mlflow_data/mlflow.db")) {
    Write-Warning "Aucun registre MLflow dans mlflow_data/ : l'API repondra 503 tant qu'un champion n'est pas promu (docs/deployment-guide.md)."
}

$files = @("-f", "docker-compose.yml")
if (-not $NoLimits) { $files += @("-f", "docker-compose.16gb.yml") }
$profiles = @()
if (-not $CoreOnly) { $profiles = @("--profile", "monitoring") }
$options = @("up", "-d", "--wait", "--wait-timeout", "300")
if ($Build) { $options += "--build" }
docker compose @files @profiles @options
Native "Demarrage"
& (Join-Path $PSScriptRoot "check_services.ps1") -CoreOnly:$CoreOnly
exit $LASTEXITCODE
