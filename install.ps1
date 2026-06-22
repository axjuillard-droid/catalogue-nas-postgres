#Requires -Version 5.1
<#
.SYNOPSIS
    Script d'installation locale du Catalogue NAS sur Windows 10.
.DESCRIPTION
    Ce script prépare l'environnement Python local pour exécuter l'application :
    - Crée un environnement virtuel Python (venv) dans le dossier d'installation
    - Installe les dépendances nécessaires à partir de app/requirements.txt
    - Lance l'application ou génère un script de démarrage rapide
#>

[CmdletBinding()]
param(
    [string]$InstallDir = "C:\NasCatalog",
    [switch]$SkipLaunch
)

Clear-Host
Write-Host "============================================================" -ForegroundColor Magenta
Write-Host "  Catalogue NAS — Script d'installation locale Windows 10" -ForegroundColor Magenta
Write-Host "============================================================" -ForegroundColor Magenta
Write-Host ""

# 1. Vérifier si Python est installé
Write-Host "[...] Vérification de Python 3..." -ForegroundColor Cyan
if (-not (Get-Command "python" -ErrorAction SilentlyContinue)) {
    Write-Host "[X] ERREUR : Python n'est pas installé ou n'est pas présent dans le PATH." -ForegroundColor Red
    Write-Host "    Veuillez installer Python 3.10+ avant de lancer ce script." -ForegroundColor Yellow
    Read-Host "Appuyez sur Entrée pour quitter..."
    exit 1
}

$pythonVersion = python --version
Write-Host "[OK] Python détecté : $pythonVersion" -ForegroundColor Green

# 2. Création du répertoire de destination
Write-Host "[...] Préparation du répertoire $InstallDir..." -ForegroundColor Cyan
try {
    if (-not (Test-Path $InstallDir)) {
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    }
    # Copier les fichiers du projet
    $currentDir = Get-Location
    Copy-Item -Path "$currentDir\*" -Destination $InstallDir -Recurse -Force -Exclude @(".git", "node_modules", "venv", ".env")
    Write-Host "[OK] Fichiers du projet copiés dans $InstallDir." -ForegroundColor Green
} catch {
    Write-Host "[X] ERREUR : Impossible de copier les fichiers dans $InstallDir. $($_.Exception.Message)" -ForegroundColor Red
    Read-Host "Appuyez sur Entrée pour quitter..."
    exit 1
}

Set-Location $InstallDir

# 3. Création du Virtualenv
Write-Host "[...] Création de l'environnement virtuel Python (venv)..." -ForegroundColor Cyan
if (-not (Test-Path "venv")) {
    python -m venv venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[X] ERREUR : La création de l'environnement virtuel a échoué." -ForegroundColor Red
        Read-Host "Appuyez sur Entrée pour quitter..."
        exit 1
    }
    Write-Host "[OK] Environnement venv créé." -ForegroundColor Green
} else {
    Write-Host "[OK] Environnement venv existant détecté." -ForegroundColor Green
}

# 4. Installation des dépendances
Write-Host "[...] Installation des dépendances Python..." -ForegroundColor Cyan
& ".\venv\Scripts\pip.exe" install --upgrade pip | Out-Null
& ".\venv\Scripts\pip.exe" install -r ".\app\requirements.txt"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[X] ERREUR : L'installation des dépendances pip a échoué." -ForegroundColor Red
    Read-Host "Appuyez sur Entrée pour quitter..."
    exit 1
}
Write-Host "[OK] Dépendances installées avec succès." -ForegroundColor Green

# 5. Création du script de démarrage rapide
Write-Host "[...] Création du raccourci de démarrage (lancer_catalogue.bat)..." -ForegroundColor Cyan
$batContent = @"
@echo off
cd /d "%~dp0"
echo Demarrage du Catalogue NAS...
start "" ".\venv\Scripts\python.exe" ".\app\start.py"
"@
$batContent | Out-File -FilePath "lancer_catalogue.bat" -Encoding OEM
Write-Host "[OK] lanceur lancer_catalogue.bat créé dans $InstallDir." -ForegroundColor Green

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Installation terminée avec succès !" -ForegroundColor Green
Write-Host "  Pour démarrer l'application, double-cliquez sur :" -ForegroundColor White
Write-Host "  $InstallDir\lancer_catalogue.bat" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""

if (-not $SkipLaunch) {
    Write-Host "[...] Lancement automatique du catalogue..." -ForegroundColor Cyan
    Start-Process ".\lancer_catalogue.bat"
}
