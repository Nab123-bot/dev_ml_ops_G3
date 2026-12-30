# Etat des services, memoire utilisee et adresses. Code retour 1 si un service ne repond pas.
param([switch]$CoreOnly)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$settings = @{}
if (Test-Path ".env") {
    foreach ($line in Get-Content ".env") {
        if ($line -match "^([A-Z0-9_]+)=(.*)$") { $settings[$Matches[1]] = $Matches[2].Trim() }
    }
}
function Port([string]$Name, [int]$Default) {
    if ($settings[$Name]) { return $settings[$Name] } else { return $Default }
}

$services = @(
    @{ Name = "API"; Port = (Port "API_PORT" 8000); Path = "/health"; Open = "/docs" },
    @{ Name = "Streamlit"; Port = (Port "STREAMLIT_PORT" 8501); Path = "/_stcore/health"; Open = "/" },
    @{ Name = "MLflow"; Port = (Port "MLFLOW_PORT" 5000); Path = "/health"; Open = "/" }
)
if (-not $CoreOnly) {
    $services += @(
        @{ Name = "Prometheus"; Port = (Port "PROMETHEUS_PORT" 9090); Path = "/-/ready"; Open = "/alerts" },
        @{ Name = "Grafana"; Port = (Port "GRAFANA_PORT" 3000); Path = "/api/health"; Open = "/" }
    )
}

$failed = 0
foreach ($service in $services) {
    $base = "http://127.0.0.1:$($service.Port)"
    try {
        Invoke-WebRequest "$base$($service.Path)" -UseBasicParsing -TimeoutSec 10 | Out-Null
        Write-Host ("OK     {0,-11} {1}{2}" -f $service.Name, $base, $service.Open)
    } catch {
        $failed++
        Write-Host ("ECHEC  {0,-11} {1} : {2}" -f $service.Name, $base, $_.Exception.Message)
    }
}

# Le champion se charge en tache de fond : laisse-lui une minute.
$ready = $false
foreach ($i in 1..30) {
    try {
        $answer = Invoke-RestMethod "http://127.0.0.1:$(Port 'API_PORT' 8000)/ready" -TimeoutSec 5
        Write-Host "OK     Champion    version $($answer.model_version)"
        $ready = $true
        break
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) { $failed++; Write-Host "ECHEC  Champion    aucun modele charge (docker compose logs api)" }

docker compose --profile monitoring ps --format "table {{.Service}}\t{{.Status}}"
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
if (-not $CoreOnly) { Write-Host "Grafana : utilisateur et mot de passe dans .env (GRAFANA_ADMIN_USER, GRAFANA_ADMIN_PASSWORD)" }
if ($failed) { exit 1 }
exit 0
