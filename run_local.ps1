param(
    [switch]$SkipInstall,
    [switch]$NoBrowser,
    [switch]$Restart
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$requirementsFile = Join-Path $projectRoot "requirements.txt"
$appFile = Join-Path $projectRoot "app.py"
$appUrl = "http://127.0.0.1:5000"
$appPort = 5000

function Get-AppProcessIds {
    try {
        return @(Get-NetTCPConnection -LocalPort $appPort -State Listen -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique)
    }
    catch {
        return @()
    }
}

function Wait-AppPortRelease {
    param(
        [int]$Attempts = 10,
        [int]$DelaySeconds = 1
    )

    for ($attempt = 0; $attempt -lt $Attempts; $attempt++) {
        if ((Get-AppProcessIds).Count -eq 0) {
            return $true
        }
        Start-Sleep -Seconds $DelaySeconds
    }

    return (Get-AppProcessIds).Count -eq 0
}

function Test-AppOnline {
    param(
        [string]$Url
    )

    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 500
    }
    catch {
        return $false
    }
}

if (-not (Test-Path $venvPython)) {
    Write-Host "Criando ambiente virtual em .venv..." -ForegroundColor Cyan
    python -m venv (Join-Path $projectRoot ".venv")
}

if (-not (Test-Path $venvPython)) {
    throw "Nao foi possivel localizar o Python da .venv em $venvPython."
}

if (-not $SkipInstall) {
    Write-Host "Instalando/atualizando dependencias..." -ForegroundColor Cyan
    & $venvPython -m pip install -r $requirementsFile
}

$runningProcessIds = Get-AppProcessIds
if ($runningProcessIds.Count -gt 0 -and $Restart) {
    Write-Host "Encerrando servidor existente na porta $appPort..." -ForegroundColor Yellow
    foreach ($processId in $runningProcessIds) {
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
    if (-not (Wait-AppPortRelease)) {
        throw "Nao foi possivel liberar a porta $appPort para reiniciar a aplicacao."
    }
    $runningProcessIds = Get-AppProcessIds
}

if ($runningProcessIds.Count -gt 0 -and (Test-AppOnline -Url $appUrl)) {
    Write-Host "O servidor ja esta rodando em $appUrl" -ForegroundColor Yellow
    if (-not $NoBrowser) {
        Start-Process $appUrl
    }
    exit 0
}

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($Url)
        Start-Sleep -Seconds 3
        Start-Process $Url
    } -ArgumentList $appUrl | Out-Null
}

Write-Host "Subindo Monitor CVM 358 em $appUrl" -ForegroundColor Green
Write-Host "Use Ctrl+C para encerrar." -ForegroundColor DarkGray

Set-Location $projectRoot
& $venvPython $appFile
