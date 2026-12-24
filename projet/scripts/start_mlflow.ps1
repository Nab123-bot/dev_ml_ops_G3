# Serveur MLflow local : SQLite + artefacts persistants dans projet/mlflow_data (ignore par Git).
# Un seul worker : suffisant avec SQLite, et environ 0,6 Go de memoire economise.
param([int]$Port = 5000, [string]$DataDir = (Join-Path (Join-Path $PSScriptRoot "..") "mlflow_data"))
$ErrorActionPreference = "Stop"
$probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
try { $probe.Start() } catch { throw "Port $Port deja utilise : arreter l'autre serveur ou choisir -Port." }
finally { $probe.Stop() }
New-Item -ItemType Directory -Force -Path (Join-Path $DataDir "artifacts") | Out-Null
$root = (Resolve-Path $DataDir).Path -replace '\\', '/'
mlflow server --host 127.0.0.1 --port $Port --workers 1 `
    --backend-store-uri "sqlite:///$root/mlflow.db" `
    --artifacts-destination "file:///$root/artifacts"
