# 📖 Guide d'utilisation — Catalogue de Données Multi-NAS

Ce guide documente **étape par étape** toutes les opérations nécessaires pour lancer, utiliser et reproduire le système depuis zéro, y compris les nouvelles fonctionnalités (nettoyage, tags, alertes, évolution, export CSV).

---

## Pré-requis à installer une seule fois

| Outil | Version minimale | Vérification |
|---|---|---|
| Docker Desktop (avec WSL2) | 4.x | `docker --version` |
| Python | 3.9+ | `python --version` |
| RAM disponible | 4 Go minimum | — |

### Installer les dépendances Python

> ⚠️ Ces librairies sont nécessaires pour lancer les scripts locaux (`indexer.py`, `cleaner.py`, `alerter.py`, `migrate_add_tags.py`). L'interface web tourne entièrement dans Docker.

```powershell
pip install "elasticsearch>=8.0,<9.0" pyyaml
```

---

## Étape 1 — Démarrer l'infrastructure Docker

### 1.1 Vérifier que Docker Desktop est lancé

Assurez-vous que l'icône Docker est présente dans la barre des tâches Windows et qu'elle indique "Running".

### 1.2 Lancer les containers

Dans un terminal PowerShell, depuis le dossier du projet :

```powershell
cd C:\Users\axjui\Downloads\projet_bdd_metadata
docker compose up -d
```

Résultat attendu :
```
Container es_catalog      Running
Container kibana_catalog  Running
Container catalog_ui      Running   ← interface web catalogue
```

> Le flag `-d` lance les containers en arrière-plan. Lors du **premier lancement**, la construction de l'image `catalog-ui` peut prendre 1 à 2 minutes.

### 1.3 Vérifier qu'Elasticsearch est prêt

ES peut mettre **20 à 40 secondes** à démarrer. Vérifiez son état :

```powershell
# Attendre qu'ES soit prêt (yellow ou green)
Invoke-RestMethod "http://localhost:9200/_cluster/health?wait_for_status=yellow&timeout=60s"
```

Résultat attendu — `status` doit être `yellow` ou `green` (jamais `red`) :
```json
{
  "cluster_name": "docker-cluster",
  "status": "yellow",
  ...
}
```

> `yellow` est normal pour un nœud unique (les shards de réplique ne peuvent pas être assignés). Le catalogue fonctionne parfaitement dans cet état.

---

## Étape 2 — Configurer les sources à scanner

Ouvrez `config.yml` et renseignez les chemins des dossiers à indexer :

```yaml
elasticsearch:
  url: "http://localhost:9200"
  index_name: "nas_catalog"
  chunk_size: 2000

nas_sources:
  - path: "C:/Users/axjui/Documents"   # ← Adaptez ce chemin
    label: "PC_LOCAL_DOCS"             # ← Nom visible dans le catalogue

options:
  calculate_hash: false
  scan_threads: 4
```

**Règles importantes :**
- ✅ Toujours utiliser `/` dans les chemins, jamais `\` seul
- ✅ `"C:/Users/axjui/Documents"` → correct
- ❌ `"C:\Users\axjui\Documents"` → erreur YAML
- Si une source est inaccessible, le script le signale et **continue** sans planter.

---

## Étape 3 — Lancer l'indexation

```powershell
python indexer.py
```

### Lecture des logs

```
2026-04-12 13:20:54 - INFO - Index 'nas_catalog' créé avec succès.
2026-04-12 13:20:54 - INFO - Mode parallèle activé : 4 thread(s) pour 2 source(s).
2026-04-12 13:20:54 - INFO - [ecole_axel] Démarrage du scan...
2026-04-12 13:21:19 - INFO - [ecole_axel] ✓ 247667 fichier(s) indexés/mis à jour.
2026-04-12 13:21:19 - INFO - === Catalogage terminé. ===
2026-04-12 13:21:20 - INFO - ✓ Snapshot sauvegardé : reports/snapshots/snapshot_20260412_132120.json
```

### Comportement idempotent et Incrémental Intelligent

Grâce à la base de données SQLite locale (`reports/scan_cache.db`), relancer `python indexer.py` ne re-scanne pas inutilement l'intégralité du disque ! L'indexeur détectera les fichiers n'ayant pas été modifiés (même date, même taille) et les ignorera. Les temps d'indexation seront donc réduits magistralement (ex: 20 secondes au lieu de 6 minutes).

De plus, si un fichier a été supprimé sur votre disque, le script s'en rend compte et procède à un **nettoyage automatique** de la base Elasticsearch en fin de scan !

Si vous avez besoin d'options avancées (pour relancer un scan forcé par exemple), utilisez :
```powershell
python indexer.py --full-rescan          # Ignore le cache
python indexer.py --source MY_NAS_LABEL  # Scan 1 seule source précise
python indexer.py --dry-run              # Simuler le processus
```

### Snapshot automatique

À chaque fin d'indexation, un fichier `reports/snapshots/snapshot_YYYYMMDD_HHMMSS.json` est automatiquement sauvegardé avec la volumétrie complète (total fichiers, taille, répartition par extension, source et tranche de taille). Ces snapshots alimentent l'onglet **📈 Évolution** de l'interface.

---

## Étape 4 — (Première fois uniquement) Migration du mapping

Si l'index ES existait **avant** l'ajout de la feature Tags, exécutez la migration une seule fois :

```powershell
python migrate_add_tags.py
```

Ce script ajoute le champ `tags` (keyword) au mapping sans réindexer les données existantes.

> Si vous créez l'index pour la première fois (premier run de `indexer.py`), cette étape est inutile — le champ `tags` est déjà inclus dans le mapping initial.

---

## Étape 5 — Consulter le catalogue via l'interface web

Ouvrez un navigateur et allez sur : **http://localhost:5000**

### Onglet 📊 Dashboard

La page d'accueil affiche :
- **Total fichiers** — nombre exact de fichiers dans l'index
- **Volume total** — espace disque cumulé de tous les fichiers indexés
- **Fichiers vides** — fichiers de 0 octet (corrompus ou temporaires)
- **Sources NAS** — nombre de sources distinctes
- **Top extensions** — les 10 types de fichiers les plus fréquents
- **Répartition par NAS** — distribution des fichiers par source
- **Dernier fichier modifié** — le fichier le plus récemment touché

### Onglet 🔍 Recherche

| Fonctionnalité | Description |
|---|---|
| **Recherche full-text** | Cherche dans le nom, le chemin et l'extension. |
| **Filtre par source** | Limite aux fichiers d'un NAS ou dossier précis |
| **Filtre par extension** | PDF, MP4, DOCX, XLSX, ZIP… |
| **Filtre par tags** | Multi-select des tags existants |
| **Fichiers vides** | Affiche uniquement les fichiers de 0 octet |
| **Tri** | Par date de modification, taille ou nom |
| **Pagination** | 20 résultats par page |
| **Copie du chemin** | Bouton 📋 pour copier le chemin complet |
| **Ouvrir le fichier** | Bouton 🗂️ génère un lien `file://` pour ouvrir directement |
| **Tags éditables** | Pills colorées + popover inline pour ajouter/retirer des tags |
| **Export CSV** | Bouton visible dès qu'une recherche est active (jusqu'à 50 000 fichiers) |
| **Vignettes Thumbnail**| ⭐ Passez la souris sur une ligne ! L'app lira et générera une petite miniature si c'est un PDF, Image, ou Vidéo MP4 |

> ⚠️ Le lien **Ouvrir** (`file://`) ne fonctionne que si le navigateur s'exécute sur la même machine que les fichiers.

### Onglet ⚖️ Fichiers lourds

Affiche le top N des fichiers les plus volumineux.
- Filtrable par source NAS
- Choix entre Top 10, 20 ou 50
- Bouton ouvrir, tags éditables, export CSV

### Onglet 🧹 Nettoyage

1. Cliquez sur **"🔍 Analyser maintenant"** — lance `cleaner.py` via Flask (dry-run, aucune suppression automatique)
2. Les résultats apparaissent sous forme de **5 cartes cliquables** :
   - ❌ Fichiers vides
   - 📋 Doublons (même nom + même taille)
   - 🗑️ Extensions parasites (`.tmp`, `.log`, `.bak`, `.lnk`, etc.)
   - 🕰️ Fichiers anciens (non modifiés depuis > N ans, configurable)
   - 🔸 Fichiers très petits (< 1 Ko, hors whitelist d'extensions utiles)
3. Cliquez sur une carte pour voir la **liste détaillée** de cette catégorie
4. Cochez les fichiers à supprimer (ou **"Tout sélectionner"**)
5. Cliquez sur **"🗑 Supprimer la sélection"** — les fichiers sont supprimés du disque ET de l'index ES
6. Un lien vers le **rapport JSON** est affiché en bas pour consultation externe

> ⚠️ La suppression est **définitive** — une confirmation est demandée avant chaque suppression.

Pour exporter la liste des candidats en CSV (avec la colonne `categorie_detection`) :
```
Bouton "⬇️ Exporter CSV" dans l'onglet Nettoyage
```

### Onglet 📈 Évolution

Visualise l'évolution du catalogue dans le temps à partir des snapshots générés par `indexer.py`.

**Filtres disponibles :**
- **Métrique** : Nombre de fichiers ou Taille totale
- **Dimension** : Global / Par extension / Par source / Par tranche de taille
- **Plage de dates** : deux date pickers pour zoomer sur une période
- **Extensions** : multi-select pour comparer des extensions spécifiques
- **Tranches de taille** : 0-1KB, 1KB-1MB, 1MB-100MB, 100MB-1GB, 1GB+

Un **tableau de comparaison** sous le graphique affiche les deltas entre snapshots (+/- en rouge/vert).

> La courbe n'apparaît qu'après au moins **1 run de `indexer.py`** (qui génère le premier snapshot).

### Onglet 🔔 Alertes

1. **Tableau des règles** — affiche les 4 règles configurées dans `config.yml` avec leurs seuils modifiables et un toggle on/off
2. **"Tester les alertes maintenant"** — exécute `alerter.py`, affiche immédiatement les alertes déclenchées
3. **Historique** — liste les 20 derniers rapports d'alertes avec le détail des règles déclenchées
4. Les modifications de seuils/d'états sont **sauvegardées dans `config.yml`** automatiquement

**Configurer les alertes email** (optionnel) — remplissez la section `alerts.email` dans `config.yml` :
```yaml
alerts:
  email:
    smtp_host: "smtp.gmail.com"
    smtp_port: 587
    smtp_user: "votre@gmail.com"
    smtp_password: "votre_mot_de_passe_application"
    recipient: "destinataire@example.com"
```

---

## Étape 6 — Tags manuels sur les fichiers

Les tags permettent d'annoter les fichiers directement depuis l'interface (onglets Recherche et Fichiers lourds).

**Ajouter/modifier des tags :**
1. Repérez les pills colorées sur une ligne de résultat
2. Cliquez sur le bouton **＋** à côté des pills
3. Un popover s'ouvre : saisissez un tag (avec autocomplete) ou sélectionnez un tag suggéré
4. Cliquez sur **"Enregistrer"**

**Tags prédéfinis suggérés :** `à archiver`, `projet terminé`, `doublon probable`, `à vérifier`, `important`, `temporaire`

**Filtrer par tag :** dans l'onglet Recherche, utilisez le dropdown **"Tags"** pour filtrer les résultats.

---

## Étape 7 — Exploration avancée avec Kibana (optionnel)

Ouvrez : **http://localhost:5601**

### Créer une Data View

1. Menu **☰ → Management → Stack Management**
2. **Kibana → Data Views → Create data view**
3. Renseignez :
   - **Name** : `nas_catalog`
   - **Index pattern** : `nas_catalog`
   - **Timestamp field** : `date_indexation`
4. Cliquez sur **"Save data view to Kibana"**

### Filtres KQL utiles dans Discover

| Objectif | Filtre KQL |
|---|---|
| Tous les PDF | `extension : "pdf"` |
| Fichiers vides | `est_vide : true` |
| Fichiers d'une source | `nas_origine : "ecole_axel"` |
| Fichiers > 1 Go | `taille > 1073741824` |
| Fichiers modifiés cette année | `date_modification >= "2026-01-01"` |
| Fichiers avec un tag | `tags : "important"` |
| Fichiers d'un dossier | `chemin_complet : "C:/Users/axjui/Documents"` |

---

## Étape 8 — Arrêter les services

```powershell
# Arrêter les containers (données conservées dans le volume es_data)
docker compose stop

# Redémarrer ultérieurement
docker compose start

# Arrêter ET supprimer les containers (données conservées dans le volume)
docker compose down

# ⚠️ Arrêter ET tout supprimer (données PERDUES)
docker compose down -v
```

---

## Résolution de problèmes courants

| Symptôme | Cause probable | Solution |
|---|---|---|
| `docker compose up` échoue | Docker Desktop pas lancé | Démarrer Docker Desktop et patienter |
| `ConnectionError` dans le script | ES pas encore prêt | Attendre 30-40s après `docker compose up -d` |
| `status: red` sur ES | Mémoire insuffisante | Libérer de la RAM ou réduire `-Xms2g` à `1g` dans `docker-compose.yml` |
| Interface web inaccessible (:5000) | catalog-ui pas démarré | `docker compose up -d catalog-ui` |
| Interface affiche "Elasticsearch hors ligne" | ES pas encore prêt | Patienter 30s et rafraîchir |
| Erreur YAML `expected escape sequence` | Backslash `\` dans un chemin | Remplacer par `/` dans `config.yml` |
| Kibana inaccessible | Démarre après ES (~60s) | Patienter et rafraîchir |
| `elasticsearch.exceptions.RequestError` | Version client/serveur incompatible | `pip show elasticsearch` → doit être 8.x |
| NAS inaccessible (chemin UNC) | NAS éteint ou credentials manquants | Monter le partage réseau dans l'Explorateur Windows d'abord |
| `proprietaire: unknown` | `pywin32` non installé | `pip install pywin32` (optionnel) |
| Snapshot non généré | ES inaccessible à la fin de l'indexation | Vérifier l'état ES avant le run |
| Onglet Nettoyage — erreur scan | `cleaner.py` introuvable | Vérifier que les volumes sont montés dans `docker-compose.yml` |
| Export CSV vide | Aucun résultat pour les filtres actifs | Vérifier les filtres de recherche |
| Tags non sauvegardés | `migrate_add_tags.py` non exécuté | Lancer `python migrate_add_tags.py` |

---

## Commandes de référence rapide

```powershell
# ── Infrastructure ──────────────────────────────────────────
# Démarrer tout (ES + Kibana + Interface web)
docker compose up -d

# Vérifier l'état d'ES
Invoke-RestMethod "http://localhost:9200/_cluster/health?wait_for_status=yellow&timeout=60s"

# Voir les containers actifs
docker compose ps

# Redémarrer l'interface web après modification du code
docker compose restart catalog-ui

# ── Indexation ───────────────────────────────────────────────
# Lancer l'indexation + snapshot automatique
python indexer.py

# Migration du mapping tags (une seule fois si l'index existait déjà)
python migrate_add_tags.py

# ── Analyse & Nettoyage ──────────────────────────────────────
# Analyser les fichiers inutiles (dry-run)
python cleaner.py

# Analyser avec seuil d'ancienneté personnalisé (ex: 5 ans)
python cleaner.py --years 5

# ── Alertes ─────────────────────────────────────────────────
# Tester les alertes manuellement
python alerter.py

# ── Elasticsearch (API directe) ──────────────────────────────
# Voir les index existants
Invoke-RestMethod "http://localhost:9200/_cat/indices?v"

# Nombre exact de fichiers indexés
Invoke-RestMethod "http://localhost:9200/nas_catalog/_count"

# ── Interfaces ───────────────────────────────────────────────
Start-Process "http://localhost:5000"   # Interface catalogue
Start-Process "http://localhost:5601"   # Kibana

# ── Arrêt ────────────────────────────────────────────────────
docker compose stop
```
