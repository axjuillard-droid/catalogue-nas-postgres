#Requires -Version 5.1
<#
.SYNOPSIS
    Script d'installation one-liner du Catalogue Multi-NAS.

.DESCRIPTION
    Ce script installe et démarre automatiquement le Catalogue Multi-NAS :
    - Vérifie que Docker Desktop est installé et en cours d'exécution
    - Crée le dossier d'installation (C:\NasCatalog par défaut)
    - Télécharge docker-compose.yml et crée un config.yml minimal
    - Lance les containers Docker
    - Attend qu'Elasticsearch soit prêt
    - Ouvre l'interface web dans le navigateur

.PARAMETER InstallDir
    Dossier d'installation (défaut : C:\NasCatalog)

.PARAMETER GithubRepo
    URL du repo GitHub (pour télécharger docker-compose.yml)

.PARAMETER SkipBrowser
    Ne pas ouvrir le navigateur à la fin
#>

[CmdletBinding()]
param(
    [string]$InstallDir = "",
    [string]$GithubRepo = "https://raw.githubusercontent.com/axjuillard/projet_bdd_metadata/main",
    [switch]$SkipBrowser
)

# ══════════════════════════════════════════════════════════════════════
# Fonctions utilitaires
# ══════════════════════════════════════════════════════════════════════

function Write-Step {
    param([string]$Message, [string]$Status = "INFO")
    $colors = @{ "INFO" = "Cyan"; "OK" = "Green"; "WARN" = "Yellow"; "ERROR" = "Red"; "HEADER" = "Magenta" }
    $icons  = @{ "INFO" = "⏳"; "OK" = "✅"; "WARN" = "⚠️ "; "ERROR" = "❌"; "HEADER" = "🚀" }
    Write-Host "$($icons[$Status]) " -NoNewline -ForegroundColor $colors[$Status]
    Write-Host $Message -ForegroundColor $colors[$Status]
}

function Write-Separator {
    Write-Host ("═" * 60) -ForegroundColor DarkGray
}

function Exit-WithError {
    param([string]$Message)
    Write-Host ""
    Write-Step "ERREUR FATALE : $Message" "ERROR"
    Write-Host ""
    Write-Host "Appuyez sur Entrée pour fermer..." -ForegroundColor DarkGray
    Read-Host | Out-Null
    exit 1
}

function Test-Command {
    param([string]$Command)
    return [bool](Get-Command $Command -ErrorAction SilentlyContinue)
}

function Invoke-WithRetry {
    param(
        [scriptblock]$ScriptBlock,
        [int]$MaxAttempts = 3,
        [int]$DelaySeconds = 2
    )
    $attempt = 0
    while ($attempt -lt $MaxAttempts) {
        try {
            return & $ScriptBlock
        } catch {
            $attempt++
            if ($attempt -ge $MaxAttempts) { throw }
            Start-Sleep -Seconds $DelaySeconds
        }
    }
}

function Write-MinimalCompose {
    param([string]$Dest)
$composeContent = @"
version: '3.8'
services:
  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.12.0
    container_name: es_catalog
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false
      - "ES_JAVA_OPTS=-Xms2g -Xmx2g"
    ports: ["9200:9200"]
    volumes: ["es_data:/usr/share/elasticsearch/data"]
    healthcheck:
      test: ["CMD-SHELL", "curl -sf http://localhost:9200/_cluster/health || exit 1"]
      interval: 15s
      timeout: 5s
      retries: 8
      start_period: 30s
    deploy:
      resources:
        limits:
          memory: 3g

  catalog-ui:
    image: `${DOCKERHUB_USERNAME:-axjuillard}/nas-catalog:`${IMAGE_TAG:-latest}
    container_name: catalog_ui
    ports: ["5000:5000"]
    environment:
      - ES_URL=http://elasticsearch:9200
      - ES_INDEX=nas_catalog
      - FLASK_ENV=production
      - CONFIG_PATH=/app/config.yml
    volumes:
      - ./config.yml:/app/config.yml:ro
      - ./reports:/reports
    depends_on:
      elasticsearch:
        condition: service_healthy
    restart: unless-stopped
    healthcheck:
      test: ["CMD-SHELL", "curl -sf http://localhost:5000/api/stats || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 15s

volumes:
  es_data:
"@
    $composeContent | Set-Content -Path $Dest -Encoding UTF8
    Write-Step "docker-compose.yml minimal créé." "OK"
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 0 — En-tête
# ══════════════════════════════════════════════════════════════════════
Clear-Host
Write-Separator
Write-Step "Catalogue Multi-NAS — Script d'installation" "HEADER"
Write-Step "Version 1.0 | $(Get-Date -Format 'yyyy-MM-dd HH:mm')" "HEADER"
Write-Separator
Write-Host ""

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 1 — Vérification Docker Desktop
# ══════════════════════════════════════════════════════════════════════
Write-Step "Vérification de Docker Desktop..."

if (-not (Test-Command "docker")) {
    Exit-WithError "Docker Desktop n'est pas installé ou introuvable dans le PATH."
}

$dockerInfo = docker info 2>&1
if ($LASTEXITCODE -ne 0) {
    Exit-WithError "Docker Desktop est installé mais n'est pas démarré."
}

$composeVersion = docker compose version 2>&1
if ($LASTEXITCODE -ne 0) {
    Exit-WithError "'docker compose' (V2) n'est pas disponible."
}

Write-Step "Docker Desktop est prêt ($((docker --version).Trim()))" "OK"

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 2 — Choix du dossier d'installation
# ══════════════════════════════════════════════════════════════════════
Write-Step "Configuration du dossier d'installation..."

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $defaultDir = "C:\NasCatalog"
    Write-Host ""
    Write-Host "  Dossier d'installation [défaut : $defaultDir] : " -NoNewline -ForegroundColor White
    $userInput = Read-Host
    $InstallDir = if ([string]::IsNullOrWhiteSpace($userInput)) { $defaultDir } else { $userInput.Trim() }
}

try {
    if (-not (Test-Path $InstallDir)) {
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
        Write-Step "Dossier créé : $InstallDir" "OK"
    } else {
        Write-Step "Dossier existant utilisé : $InstallDir" "OK"
    }
} catch {
    Exit-WithError "Impossible de créer le dossier '$InstallDir' : $($_.Exception.Message)"
}

Set-Location $InstallDir

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 3 — Téléchargement de docker-compose.yml
# ══════════════════════════════════════════════════════════════════════
Write-Step "Téléchargement de docker-compose.yml..."

$composeUrl = "$GithubRepo/docker-compose.yml"
$composeDest = Join-Path $InstallDir "docker-compose.yml"

if (Test-Path $composeDest) {
    Write-Step "docker-compose.yml existe déjà." "WARN"
    Write-Host "  Le remplacer ? [o/N] : " -NoNewline -ForegroundColor Yellow
    $answer = Read-Host
    if ($answer -notmatch "^[oOyY]") {
        Write-Step "Fichier existant conservé." "INFO"
    } else {
        try {
            Invoke-WithRetry {
                Invoke-WebRequest -Uri $composeUrl -OutFile $composeDest -UseBasicParsing -TimeoutSec 30
            }
            Write-Step "docker-compose.yml téléchargé." "OK"
        } catch {
            Write-Step "Téléchargement échoué, création d'un docker-compose.yml minimal..." "WARN"
            Write-MinimalCompose -Dest $composeDest
        }
    }
} else {
    try {
        Invoke-WithRetry {
            Invoke-WebRequest -Uri $composeUrl -OutFile $composeDest -UseBasicParsing -TimeoutSec 30
        }
        Write-Step "docker-compose.yml téléchargé depuis GitHub." "OK"
    } catch {
        Write-Step "Téléchargement échoué, création d'un docker-compose.yml minimal..." "WARN"
        Write-MinimalCompose -Dest $composeDest
    }
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 4 — Création de config.yml
# ══════════════════════════════════════════════════════════════════════
Write-Step "Configuration du catalogue (config.yml)..."

$configDest = Join-Path $InstallDir "config.yml"

if (Test-Path $configDest) {
    Write-Step "config.yml existe déjà — conservation du fichier existant." "WARN"
} else {
    $defaultSource = "C:/Users/$env:USERNAME/Documents"
$configContent = @"
elasticsearch:
  url: "http://localhost:9200"
  index_name: "nas_catalog"
  chunk_size: 2000

nas_sources:
  - path: "$defaultSource"
    label: "PC_LOCAL_DOCS"

options:
  calculate_hash: false
  scan_threads: 4

alerts:
  enabled: true
  email:
    smtp_host: "smtp.gmail.com"
    smtp_port: 587
    smtp_user: ""
    smtp_password: ""
    recipient: ""
  rules:
    - name: "Volume total dépasse seuil"
      type: "total_size_threshold"
      threshold_gb: 500
      enabled: true
    - name: "Trop de fichiers parasites"
      type: "junk_count_threshold"
      extensions: [".tmp", ".log", ".bak"]
      threshold: 1000
      enabled: true
    - name: "Aucune modification détectée"
      type: "no_recent_files"
      days: 30
      enabled: true
    - name: "Fichier très lourd apparu"
      type: "large_file_appeared"
      threshold_gb: 10
      enabled: true

incremental:
  enabled: true
  cache_path: "reports/scan_cache.db"
  cleanup_deleted: true

thumbnails:
  enabled: true
  cache_dir: "reports/thumbnails"
  max_file_size_mb: 500
  pdf_dpi: 72
  video_frame_second: 5
"@
    try {
        $configContent | Set-Content -Path $configDest -Encoding UTF8
        Write-Step "config.yml créé." "OK"
    } catch {
        Exit-WithError "Impossible de créer config.yml : $($_.Exception.Message)"
    }
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 5 — Création des dossiers de rapports
# ══════════════════════════════════════════════════════════════════════
Write-Step "Création des dossiers..."

$dirs = @("reports\snapshots", "reports\alerts", "reports\thumbnails")
foreach ($dir in $dirs) {
    try {
        if (-not (Test-Path (Join-Path $InstallDir $dir))) {
            New-Item -ItemType Directory -Path (Join-Path $InstallDir $dir) -Force | Out-Null
        }
    } catch {
        Exit-WithError "Impossible de créer le dossier '$dir'."
    }
}
Write-Step "Dossiers créés." "OK"

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 6 — Démarrage des containers
# ══════════════════════════════════════════════════════════════════════
Write-Step "Démarrage des containers Docker..."
try {
    $composeOutput = docker compose up -d 2>&1
    if ($LASTEXITCODE -ne 0) {
        Exit-WithError "docker compose up -d a échoué."
    }
    Write-Step "Containers démarrés." "OK"
} catch {
    Exit-WithError "Erreur : $($_.Exception.Message)"
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 7 — Attente d'Elasticsearch
# ══════════════════════════════════════════════════════════════════════
Write-Step "Attente d'Elasticsearch (timeout 120s)..."
$esUrl = "http://localhost:9200/_cluster/health"
$timeout = 120
$elapsed = 0
$esReady = $false

while ($elapsed -lt $timeout) {
    try {
        $response = Invoke-WebRequest -Uri $esUrl -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        $health = $response.Content | ConvertFrom-Json
        if ($health.status -in @("green", "yellow")) {
            $esReady = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 5
    $elapsed += 5
}

if (-not $esReady) {
    Write-Step "Elasticsearch pas prêt au bout de $timeout s." "WARN"
} else {
    Write-Step "Elasticsearch prêt." "OK"
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 8 — Vérification de l'interface web
# ══════════════════════════════════════════════════════════════════════
Write-Step "Vérification de l'interface web..."
$appUrl = "http://localhost:5000"
$appReady = $false
$appElapsed = 0

while ($appElapsed -lt 30) {
    try {
        $response = Invoke-WebRequest -Uri "$appUrl/api/stats" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        if ($response.StatusCode -eq 200) {
            $appReady = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 3
    $appElapsed += 3
}

if ($appReady) {
    Write-Step "Interface web prête." "OK"
} else {
    Write-Step "Interface web pas encore prête." "WARN"
}

# ══════════════════════════════════════════════════════════════════════
# ÉTAPE 9 — Serveur web
# ══════════════════════════════════════════════════════════════════════
if (-not $SkipBrowser) {
    Write-Step "Ouverture du navigateur..."
    try {
        Start-Process $appUrl
        Write-Step "Navigateur ouvert sur $appUrl" "OK"
    } catch {
        Write-Step "Ouverture manuelle : $appUrl" "WARN"
    }
}

Write-Host "Installation terminée sur $appUrl !" -ForegroundColor Green
