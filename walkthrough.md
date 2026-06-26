# Rapport Architectural — Catalogue de Données NAS (PostgreSQL Aéronavale)

Ce document présente l'historique technique, les choix d'architecture et la structure finale du projet suite à son évolution et à sa migration de l'ancien modèle Elasticsearch vers une infrastructure PostgreSQL centralisée et durcie.

---

## 🏛️ Historique des Evolutions & Pivots Techniques

### 1. La Migration vers PostgreSQL (Pivot Central)
Historiquement, l'application reposait sur un serveur Elasticsearch pour la recherche plein texte et le stockage des données. Pour simplifier le déploiement sur les postes de travail (réduction de la consommation mémoire RAM de 4 Go à moins de 100 Mo) et centraliser les données de manière robuste, l'architecture a été entièrement migrée vers **PostgreSQL**.
* **Base de données centralisée** : Toutes les informations d'indexation, la configuration, et l'historique d'évolution sont stockés de manière relationnelle.
* **Optimisation SQL** : Les requêtes d'agrégation complexes et de recherche floue (*fuzzy search*) ont été traduites d'Elasticsearch en requêtes SQL performantes utilisant des index spécifiques (index GIN sur les tags, index de recherche sur les noms et extensions de fichiers).

### 2. Suppression du Cache SQLite
Dans la version Elasticsearch intermédiaire, un cache de scan local sous SQLite (`scan_cache.db`) était utilisé par l'indexeur. Pour permettre une architecture purement centralisée (sans état local), ce cache intermédiaire a été supprimé. Le suivi de l'état des fichiers (scan incrémental) s'effectue désormais en comparant directement les fichiers physiques aux enregistrements existants de la table `files` de PostgreSQL.

### 3. Durcissement pour Conformité SSI (Aéronavale)
Afin de pouvoir déployer l'application en réseau fermé sécurisé, toutes les fonctionnalités présentant des risques de sécurité ou des écritures disque superflues ont été volontairement **supprimées ou désactivées** dans le code backend :
* **Suppression de la prévisualisation / Vignettes (Thumbnails)** : Retrait de Pillow, pdf2image/poppler, et FFmpeg pour éviter de lire ou de stocker des aperçus de fichiers locaux.
* **Suppression de la suppression physique** : L'outil de nettoyage repère et efface les données du catalogue en base de données, mais ne supprime aucun fichier physiquement du disque dur de l'utilisateur (zéro risque d'effacement accidentel de données critiques).
* **Désactivation des alertes emails SMTP** : Suppression des modules réseau sortants.
* **Exécution In-Process** : Les scripts de nettoyage et d'analyse ne sont plus lancés via des processus séparés (`subprocess.run`), mais directement importés et exécutés en mémoire par le processus Python principal, éliminant ainsi les failles d'injection système.

---

## 🏗️ Structure de l'Architecture Applicative

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Poste Utilisateur (Client)                      │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                     nas_catalog.exe (Exécutable)                 │  │
│  │                                                                  │  │
│  │  ┌──────────────────────────────┐    ┌────────────────────────┐  │  │
│  │  │   Serveur Flask Local        │◄───│  Frontend React Build  │  │  │
│  │  │   (Thread arrière-plan)      │    │  (Interface Web)       │  │  │
│  │  └──────────────┬───────────────┘    └────────────────────────┘  │  │
│  └─────────────────┼────────────────────────────────────────────────┘  │
│                    │ Connexion TCP (psycopg2)                          │
│ ┌──────────────────┼─────────────────────────────────────────────────┐ │
│ │                  ▼                                                 │ │
│ │        ┌───────────────────────────┐                               │ │
│ │        │  Base de données          │                               │ │
│ │        │  PostgreSQL (Réseau)      │                               │ │
│ │        └───────────────────────────┘                               │ │
│ │                                                                    │ │
│ │                  Base de Données Centralisée                       │ │
│ └────────────────────────────────────────────────────────────────────┘ │
```

### 1. Le Frontend (React & Vite SPA)
* **Framework** : React 18 en TypeScript pour une interface robuste.
* **Style** : Tailwind CSS avec des styles customs pour un thème Glassmorphism élégant et un mode sombre par défaut.
* **State Management** : Store global **Zustand** (`searchStore.ts`) qui mémorise la pagination et les critères de recherche pour ne pas les perdre en changeant d'onglet.
* **Cache et Requêtes** : **React Query** (`@tanstack/react-query`) pour optimiser les appels serveurs et actualiser le statut de progression du scanneur en tâche de fond.

### 2. Le Backend (Flask & Gunicorn)
* **Rôle** : Fournit les APIs REST (`/api/*`) pour la recherche, l'alimentation CSV, les statistiques et le pilotage du scan.
* **Intégration du Scan** : Lance l'indexeur `indexer.py` dans un thread de fond asynchrone pour ne pas bloquer l'interface web de l'utilisateur.
* **Hébergement statique** : Flask capture toutes les requêtes d'URL non-API et sert directement les fichiers statiques de production de React depuis le répertoire `app/static/dist/`.

### 3. Le Packaging (PyInstaller & `nas_catalog.spec`)
* **Autonomie complète** : L'exécutable généré (`nas_catalog.exe`) intègre à la fois le serveur Flask, le moteur Python et les fichiers statiques React compilés.
* **Résolution dynamique des chemins** : Au démarrage, l'application détecte si elle tourne depuis le package (`sys.frozen`) et configure le répertoire de travail dans le dossier contenant le `.exe` (pour y écrire les journaux et lire la configuration).
* **Console compatible ASCII** : Tous les logs de la console ont été nettoyés pour n'afficher que des caractères ASCII standard afin d'éviter tout crash lié à l'encodage par défaut des terminaux Windows (`cp1252`).

---

## 📊 Structure de la Base de Données (PostgreSQL)

Le schéma défini dans `db.py` s'initialise automatiquement à la première connexion de l'utilisateur :

1. **Table `files`** : Stocke la liste globale des fichiers indexés.
   * `id` : Hash MD5 unique du chemin de fichier pour éviter les doublons.
   * `tags` : Tableau de chaînes de caractères (`text[]`) supportant l'indexation de mots-clés multiples.
   * `last_seen` : Horodatage du dernier scan actif, permettant d'identifier et de purger les fichiers ayant disparu.
   * *Indexation* : Un index GIN (`idx_files_tags`) est appliqué sur la colonne `tags` pour des recherches instantanées, associé à des index traditionnels sur le chemin et le nom des fichiers.
2. **Table `nas_sources`** : Répertorie les dossiers configurés pour les scans avec leurs statistiques globales.
3. **Table `app_config`** : Centralise la configuration globale (nombre de threads, activation du rescan incrémental).
4. **Table `snapshots`** : Conserve l'historique temporel de la volumétrie sous forme de documents JSON binaires (`JSONB`) pour alimenter les graphiques d'évolution historiques.
