# 🗂️ Catalogue de Données Multi-NAS

Système d'indexation massive de métadonnées de fichiers vers **Elasticsearch**, couplé à une **interface web complète** permettant la recherche, l'analyse, le nettoyage et le suivi d'évolution du catalogue de fichiers.

---

## 🏗️ Architecture Technique

```
┌────────────────────────────────────────────────────────────────────┐
│                         Docker (local)                             │
│                                                                    │
│  ┌──────────────┐    ┌──────────────┐    ┌────────────────────┐   │
│  │Elasticsearch │◄───│   Kibana     │    │  catalog-ui        │   │
│  │  8.12.0      │    │ (avancé)     │    │  Flask + React/Vite│   │
│  │  :9200       │    │  :5601       │    │  :5000             │   │
│  └──────┬───────┘    └──────────────┘    └──────────┬─────────┘   │
│         │ Volume persistant (es_data)                │             │
└─────────┼────────────────────────────────────────────┼────────────┘
          ▲                                            │ API REST JSON
          │ helpers.bulk (paquets de 2000)             ▼
┌─────────┴────────────────────────────┐    Navigateur web
│         indexer.py (Python)          │    http://localhost:5000
│  - Lit config.yml & scan_cache.db    │
│  - Parcourt les sources (PC, NAS…)   │
│  - Indexe via scan incrémental SQLite│
│  - Sauvegarde un snapshot JSON       │
└─────────┬────────────────────────────┘
          │ os.scandir (lecture bas niveau)
          ▼
  📁 C:/Users/.../Documents   //192.168.x.x/nas  ...
  
Scripts auxiliaires (exécutés localement ou via Flask) :
  cleaner.py        → Détection de fichiers inutiles (dry-run)
  alerter.py        → Évaluation des règles d'alerte
  migrate_add_tags.py → Migration du mapping ES (champ tags)
```

Le système repose sur cinq piliers :

1. **Infrastructure Docker** — Elasticsearch + Kibana + Interface web, isolés dans des containers, données persistées.
2. **Configuration externe** — Toutes les sources, options et règles d'alerte dans `config.yml`.
3. **Indexeur Python haute performance** — Scan incrémental intelligent via SQLite (`last_mtime`), éviter les redondances dans ES, purge automatique des suppressions, multi-threading, snapshot automatique.
4. **Interface web Moderne** — Frontend React 18 + Vite JS (sans perte d'état grâce à Zustand), servant de superbes popovers de vignettes (Thumbnails inline).
5. **Scripts d'analyse** — `cleaner.py` (nettoyage), `alerter.py` (alertes), etc.

---

## 📄 Description des fichiers

### `docker-compose.yml`
Définit l'infrastructure locale via Docker :
- **Elasticsearch 8.12** — Moteur de stockage et de recherche. JVM allouée à 2 Go, container limité à 3 Go.
- **Kibana 8.12** — Interface avancée de visualisation.
- **catalog-ui** — Interface web Flask. Démarre automatiquement avec `docker compose up -d`.
- **Volume `es_data`** — Données de l'index persistantes entre les redémarrages.
- **Volumes montés** — `config.yml`, `reports/`, `cleaner.py`, `alerter.py` partagés entre hôte et container.
- La sécurité xpack est **désactivée** (`xpack.security.enabled=false`) pour l'usage en local.

### `config.yml`
Fichier de configuration externe. Structure complète :

```yaml
elasticsearch:
  url: "http://localhost:9200"
  index_name: "nas_catalog"
  chunk_size: 2000

nas_sources:
  - path: "C:/Users/axjui/Documents"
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
```

> ⚠️ **Toujours utiliser `/` dans les chemins**, jamais `\` — backslash = caractère d'échappement YAML.

### `indexer.py`
Cœur du système d'indexation. Classe `DataCataloger` :

| Méthode | Rôle |
|---|---|
| `create_index()` | Crée l'index ES avec le mapping complet (idempotent) |
| `_fast_scan(path)` | Parcours itératif `os.scandir` + pile. 2-5x plus rapide qu'`os.walk` |
| `generate_actions(source)` | Générateur de documents ES avec `_id` stable (MD5 du chemin) |
| `_index_source(source)` | Envoi bulk vers ES avec gestion des erreurs partielles |
| `save_snapshot()` | **[New]** Snapshot JSON de l'état de l'index dans `reports/snapshots/` |
| `run()` | Point d'entrée — scans parallèles + snapshot automatique en fin de run |

**Champs ES indexés par fichier :**

| Champ | Type | Description |
|---|---|---|
| `nom_fichier` | `text` + `keyword` | Nom du fichier |
| `chemin_complet` | `text` (path_hierarchy) + `keyword` | Chemin absolu tokenisé |
| `taille` | `long` | Taille en octets |
| `extension` | `keyword` | Extension sans le point |
| `date_modification` | `date` | Dernière modification (`st_mtime`) |
| `date_indexation` | `date` | Horodatage du run d'indexation |
| `proprietaire` | `keyword` | Propriétaire OS (cross-platform) |
| `nas_origine` | `keyword` | Label source défini dans `config.yml` |
| `est_vide` | `boolean` | `true` si taille = 0 octet |
| `tags` | `keyword` (multi-values) | **[New]** Tags manuels assignés via l'interface |

### `cleaner.py` ⭐ nouveau
Script de détection de fichiers inutiles en **dry-run** (aucune suppression automatique).
Génère un rapport JSON dans `reports/cleanup_YYYYMMDD_HHMMSS.json`.

Cinq catégories détectées :

| Catégorie | Critère de détection |
|---|---|
| **Fichiers vides** | `est_vide: true` (taille = 0 octet) |
| **Doublons** | Même `nom_fichier` + même `taille`, chemins différents (agrégation composite ES) |
| **Extensions parasites** | `.tmp`, `.log`, `.bak`, `.old`, `.temp`, `.lnk`, `~$*`, `Thumbs.db`, `desktop.ini`, `.DS_Store` |
| **Fichiers anciens** | `date_modification < now - N ans` (N configurable, défaut : 3 ans) |
| **Très petits** | `0 < taille < 1024 o` et extension hors whitelist utile |

### `alerter.py` ⭐ nouveau
Script d'évaluation des règles d'alerte configurées dans `config.yml`.
Génère un rapport JSON dans `reports/alerts/alert_YYYYMMDD_HHMMSS.json`.

| Type de règle | Déclenchement |
|---|---|
| `total_size_threshold` | Volume total > N Go |
| `junk_count_threshold` | Nb de fichiers parasites > N |
| `no_recent_files` | Aucun fichier modifié dans les N derniers jours |
| `large_file_appeared` | Au moins un fichier > N Go dans l'index |

Envoie un email récapitulatif via `smtplib` si les identifiants SMTP sont configurés.

### `migrate_add_tags.py` ⭐ nouveau
Script de migration unique à lancer **une fois** si l'index ES existait avant l'ajout du champ `tags`.
Utilise `put_mapping` (non-destructif — n'efface aucune donnée).

```powershell
python migrate_add_tags.py
```

### `app/app.py`
Backend Flask — proxy léger vers Elasticsearch. Expose 13 endpoints :

| Endpoint | Méthode | Description |
|---|---|---|
| `GET /` | — | Interface web |
| `GET /api/stats` | — | Statistiques globales |
| `GET /api/search` | — | Recherche full-text (+ filtre tags) |
| `GET /api/sources` | — | Sources disponibles (dropdowns) |
| `GET /api/heaviest` | — | Top N fichiers par taille |
| `GET /api/export/csv` | — | **[New]** Export CSV jusqu'à 50 000 fichiers (streaming `search_after`) |
| `GET /api/evolution` | — | **[New]** Liste des snapshots d'évolution |
| `POST /api/tags` | — | **[New]** Mise à jour des tags d'un fichier |
| `GET /api/tags/list` | — | **[New]** Liste de tous les tags distincts |
| `POST /api/cleanup/scan` | — | **[New]** Lance `cleaner.py`, retourne le rapport |
| `POST /api/cleanup/delete` | — | **[New]** Supprime les fichiers sélectionnés + bulk-delete ES |
| `POST /api/alerts/run` | — | **[New]** Lance `alerter.py`, retourne les alertes déclenchées |
| `GET /api/alerts/history` | — | **[New]** Historique des 20 derniers rapports d'alertes |
| `PATCH /api/config/alerts` | — | **[New]** Met à jour les seuils/états des règles dans `config.yml` |

### `app/frontend/` ⭐ nouveau
Interface SPA développée avec **React 18 + Vite + Tailwind CSS**.
Logique métier totalement découplée du backend python, avec state management asynchrone (React Query / Zustand). Intègre un endpoint Flask additionnel sur `/api/thumbnail` générant à la volée des miniatures d'images, de PDF et vidéos !

| Onglet | Fonctionnalités |
|---|---|
| **📊 Dashboard** | Cartes de stats dynamiques, graphiques modernes (Recharts), dernier fichier modifié |
| **🔍 Recherche** | Full-text, filtres (tags/sources), Thumbnails inline, export CSV |
| **⚖️ Fichiers lourds** | Top N par taille, tags éditables sans rechargement, copie du chemin |
| **🧹 Nettoyage** | Analyse asynchrone (doublons, vides...), sélection avec confirmations |
| **📈 Évolution** | Courbes dynamiques interactives (Recharts), filtrables sur de multiples dimensions |
| **🔔 Alertes** | Paramétrage en direct des compteurs/alertes, requêtes synchrones d'historisation |

### `reports/` ⭐ nouveau
Dossier de rapports auto-générés :
```
reports/
├── snapshots/          ← snapshot_YYYYMMDD_HHMMSS.json (créé par indexer.py)
├── alerts/             ← alert_YYYYMMDD_HHMMSS.json (créé par alerter.py)
└── cleanup_*.json      ← rapport de nettoyage (créé par cleaner.py)
```

---

## 🚀 Installation — One-liner PowerShell

**Option 1 — Script automatique (recommandé pour les nouveaux arrivants)**

```powershell
# Télécharger et exécuter le script d'installation en une commande
irm https://raw.githubusercontent.com/VOTRE_USER/VOTRE_REPO/main/install.ps1 | iex
```

Ce script va automatiquement :
1. Vérifier que Docker Desktop est installé et en cours d'exécution
2. Créer le dossier `C:\NasCatalog` (configurable)
3. Télécharger `docker-compose.yml` depuis GitHub
4. Créer un `config.yml` pré-configuré avec vos Documents comme source exemple
5. Démarrer les containers Docker
6. Attendre qu'Elasticsearch soit prêt (polling 120s)
7. Ouvrir `http://localhost:5000` dans votre navigateur

**Option 2 — Installation manuelle**

```powershell
# Cloner le repo
git clone https://github.com/VOTRE_USER/VOTRE_REPO.git C:\NasCatalog
cd C:\NasCatalog

# Copier et personnaliser le fichier d'environnement
Copy-Item .env.example .env
notepad .env

# Démarrer l'infrastructure
docker compose up -d

# Attendre ~60s qu'ES démarre, puis indexer
python indexer.py
```

### Pré-requis
- **Docker Desktop** avec WSL2 activé (min. 4 Go RAM disponible)
- **Python 3.9+** (pour les scripts locaux uniquement)
- Librairies : `pip install "elasticsearch>=8.0,<9.0" pyyaml`

### Variables d'environnement (`.env`)

Copiez `.env.example` → `.env` et personnalisez :

| Variable | Défaut | Description |
|---|---|---|
| `APP_PORT` | `5000` | Port de l'interface web |
| `ES_PORT` | `9200` | Port Elasticsearch |
| `ES_INDEX` | `nas_catalog` | Nom de l'index ES |
| `ES_HEAP_SIZE` | `2g` | Mémoire JVM Elasticsearch |
| `FLASK_ENV` | `production` | `production` (gunicorn) ou `development` |
| `DOCKERHUB_USERNAME` | `axjuillard` | Votre compte Docker Hub |

### Kibana (optionnel)

Kibana est désormais dans un **profil Docker optionnel** pour alléger le démarrage par défaut :

```powershell
# Démarrer AVEC Kibana
docker compose --profile kibana up -d

# Sans Kibana (défaut)
docker compose up -d
```

### En résumé (démarrage normal)
```powershell
# 1. Démarrer l'infrastructure
docker compose up -d

# 2. (Première fois uniquement) Migrer le mapping si l'index existait déjà
python migrate_add_tags.py

# 3. Configurer vos sources dans config.yml (utiliser / dans les chemins)

# 4. Lancer l'indexation (génère aussi le premier snapshot d'évolution)
python indexer.py

# 5. Consulter le catalogue
#    Interface web  → http://localhost:5000  ⭐ recommandé
#    Kibana avancé  → http://localhost:5601  (si profil kibana activé)
```

---

## 🐳 Docker Hub & CI/CD

L'image Docker est automatiquement buildée et publiée sur Docker Hub à chaque nouveau tag de version :

```bash
# Depuis votre machine de dev
git tag v1.0.0
git push origin v1.0.0
# → GitHub Actions build et pousse nas-catalog:latest + nas-catalog:v1.0.0
```

**Secrets requis dans GitHub Actions :**
- `DOCKERHUB_USERNAME` : votre nom d'utilisateur Docker Hub
- `DOCKERHUB_TOKEN` : Personal Access Token Docker Hub (pas le mot de passe)

L'image supporte les architectures **linux/amd64** (PC, serveur) et **linux/arm64** (NAS ARM, Raspberry Pi).

---

## 🗺️ Roadmap

- [x] Interface web de catalogue (recherche, stats, fichiers lourds)
- [x] Détection et gestion des fichiers inutiles (cleaner.py + onglet Nettoyage)
- [x] Liens d'ouverture directe de fichiers (`file://`)
- [x] Rapport d'évolution dans le temps (snapshots + graphique Chart.js)
- [x] Tags manuels sur les fichiers (pills colorées + popover + filtre)
- [x] Alertes configurables (alerter.py + onglet Alertes)
- [x] Export de sélection en CSV (jusqu'à 50 000 fichiers)
- [x] **[Chantier 1]** Dockerfile multi-stage optimisé (non-root, healthcheck, gunicorn)
- [x] **[Chantier 1]** Script `install.ps1` one-liner PowerShell
- [x] **[Chantier 1]** GitHub Actions CI/CD → Docker Hub (multi-arch)
- [x] **[Chantier 1]** Configuration `.env` + Kibana en profil optionnel
- [x] **[Chantier 2]** Migration frontend React + Vite (remplacement SPA Vanilla JS)
- [x] **[Chantier 3]** Scan incrémental (cache SQLite mtime — 10-100x plus rapide)
- [x] **[Chantier 4]** Vignettes / aperçu inline (images, PDF, vidéos)
- [ ] Dashboard Kibana préconfiguré (volumétrie par extension, par NAS, dans le temps)
- [ ] Calcul MD5 du contenu optionnel (`calculate_hash: true`) pour dédup avancée
- [ ] Activation xpack TLS + authentification pour déploiement NAS réel
- [ ] Planification automatique (Windows Task Scheduler / cron)