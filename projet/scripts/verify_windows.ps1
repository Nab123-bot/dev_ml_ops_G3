# Validation sous Windows 11 des scripts MLflow et DVC. A lancer depuis projet/, environnement active.
# Le serveur de controle utilise un port et un dossier temporaires : le vrai registre n'est pas touche.
# Resultat : reports/windows_check.txt ; code retour 1 si un controle echoue.
param([int]$Port = 5055, [string]$Remote = "C:\dvc-stockage\energyflow", [switch]$SkipTests)
$ErrorActionPreference = "Stop"
$env:MLFLOW_DISABLE_TELEMETRY = "true"
$env:NO_PROXY = "127.0.0.1,localhost"
$env:PYTHONUTF8 = "1"  # MLflow ecrit des emojis, refuses par la page de code cp1252
$env:MLFLOW_DISABLE_AGENT_HINT = "1"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $project
$work = Join-Path ([System.IO.Path]::GetTempPath()) ("energyflow-" + [guid]::NewGuid().ToString("N"))
$url = "http://127.0.0.1:$Port"
$shell = (Get-Process -Id $PID).Path
$results = New-Object System.Collections.ArrayList

function Check([string]$Name, [scriptblock]$Body) {
    try { $detail = (& $Body | Out-String).Trim(); $state = "OK   " }
    catch { $detail = $_.Exception.Message; $state = "ECHEC" }
    $line = "$state $Name : $detail"
    Write-Host $line
    [void]$results.Add($line)
}
function Native([string]$Label) { if ($LASTEXITCODE -ne 0) { throw "$Label : code $LASTEXITCODE" } }
function Start-Server {
    $script:server = Start-Process $shell -PassThru -RedirectStandardOutput "$work-out.log" `
        -RedirectStandardError "$work-err.log" -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", "`"$PSScriptRoot/start_mlflow.ps1`"", "-Port", $Port, "-DataDir", "`"$work`"")
    foreach ($i in 1..90) {
        Start-Sleep -Seconds 1
        try { Invoke-WebRequest "$url/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; return } catch { }
    }
    throw "serveur non demarre ; voir $work-err.log"
}
function Stop-Server {
    # Arrete uniquement le serveur lance ici et ses processus fils.
    python -c "import psutil,sys; p=psutil.Process(int(sys.argv[1])); a=p.children(recursive=True)+[p]; [x.kill() for x in a]; psutil.wait_procs(a, 15)" $server.Id
}

Check "Windows et memoire" {
    python -c "import platform,psutil; print(platform.platform(), round(psutil.virtual_memory().total/2**30,1), 'Go')"
}
Check "Python 3.12" {
    python -c "import sys; print(sys.version); sys.exit(sys.version_info[:2] != (3, 12))"; Native "version"
}
Check "Dependances" { python -m pip check; Native "pip check" }
Check "start_mlflow.ps1" { Start-Server; "HTTP 200 sur $url" }
Check "Port occupe refuse" {
    $before = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & $shell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot/start_mlflow.ps1" -Port $Port -DataDir "$work-2" *> $null
    $code = $LASTEXITCODE; $ErrorActionPreference = $before
    if ($code -eq 0) { throw "second serveur accepte" }; "message d'erreur explicite"
}
Check "Connexion et ecriture" {
    python -c "import mlflow,sys; mlflow.set_tracking_uri(sys.argv[1]); mlflow.set_experiment('controle'); r=mlflow.start_run(); mlflow.log_metric('x',1); mlflow.log_text('ok','a.txt'); print(r.info.run_id)" $url
    Native "ecriture MLflow"
}
Check "Memoire du serveur" {
    python -c "import psutil,sys; p=psutil.Process(int(sys.argv[1])); print(round(sum(x.memory_info().rss for x in p.children(recursive=True)+[p])/1e6), 'Mo')" $server.Id
}
Check "Persistance SQLite apres redemarrage" {
    Stop-Server; Start-Server
    python -c "import mlflow,sys; mlflow.set_tracking_uri(sys.argv[1]); r=mlflow.search_runs(experiment_names=['controle']); assert len(r)==1; print(mlflow.artifacts.load_text('runs:/'+r.run_id[0]+'/a.txt'), len(r), 'run conserve')" $url
    Native "relecture MLflow"
}
if ($server) { try { Stop-Server } catch { } }
Check "setup_dvc.ps1" { & "$PSScriptRoot/setup_dvc.ps1" -Remote $Remote }
Check "params.yaml" { python -c "import yaml; from monprojet import config; from scripts.validate_pipeline import validate_params as v; assert not v(config.PARAMS); print('valide')"; Native "params" }
if (-not $SkipTests) {
    Check "Tests" { python -m pytest -q -W ignore | Select-Object -Last 1; Native "pytest" }
}
New-Item -ItemType Directory -Force -Path reports | Out-Null
$results | Set-Content -Encoding utf8 reports/windows_check.txt
if ($results -match "^ECHEC") { exit 1 }
