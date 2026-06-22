# Rapport du Chantier 1 — Infrastructure & Déploiement

Le **Chantier 1** a été entièrement réalisé avec succès. L'infrastructure est maintenant prête pour le déploiement one-liner, et le pipeline CI/CD automatisé a été mis en place.

## Ce qui a été implémenté

1. **Dockerfile multi-stage (`app/Dockerfile`) :**
   - Stage 1 : Prêt pour le build React/Vite (Chantier 2).
   - Stage 2 : `python:3.11-slim`, sans privilèges root (`appuser`), utilisant `gunicorn` en production au lieu du serveur de dév Flask.
   - Ajout d'un système de *healthcheck* sur l'API (`/api/stats`).
   - Dépendances systèmes anticipées ajoutées : `poppler-utils` et `ffmpeg` pour la génération des vignettes du futur Chantier 4.

2. **Script `install.ps1` :**
   - Testé avec succès (0 erreur de syntaxe PowerShell). 
   - Crée l'arborescence, vérifie l'état de Docker, télécharge dynamiquement `docker-compose.yml` (avec un fallback en dur si le repo est inaccessible), instancie la config, lance et patiente intelligemment le démarrage d'Elasticsearch, et ouvre l'interface web automatiquement.

3. **CI/CD (`.github/workflows/docker-publish.yml`) :**
   - Création de la pipeline pour builder et pusher l'image de façon automatisée vers le Docker Hub sur les repos taggués (`v*.*.*`).
   - Supporte la compilation multi-architecture (PC classique `linux/amd64` et ARM NAS `linux/arm64`).

4. **Variables d'environnement & `.gitignore` :**
   - Mise en place de `docker-compose.yml` configurable avec le support explicite du Docker Hub (`image:` avec variables).
   - Création du `.env.example`.
   - Update du `.gitignore` pour ignorer le `.env` et anticiper les dossiers du Chantier 2 (React), Chantier 3 (SQLite DB) et Chantier 4 (Thumbnails).
   - Profil Docker Compose optionnel pour `kibana` afin de réduire l'usage RAM par défaut sur la machine hôte.

5. **`README.md` mis à jour** pour refléter la nouvelle méthode d'installation automatique et la CI.

> [!TIP]
> Vous pouvez tester tout le travail de l'infrastructure via le PowerShell: `.\install.ps1`

---

# Rapport du Chantier 2 (Session 1) — React & Vite (Dashboard)

La **première session** du Chantier 2 concernant le Frontend React moderne (SPA) a été accomplie :

## Ce qui a été effectué

> [!NOTE]
> La logique a été totalement découplée du backend Python en utilisant une stack de développement NodeJS (Vite).
> Flask se contente maintenant de servir le point d'entrée "statique" (`index.html`) produit par Vite en production, tout en servant d'API `REST` sous `/api/*`.

1. **Scaffold de la nouvelle API frontend (`app/frontend/`) :**
   - Utilisation de **React 18** avec **Vite**, **TypeScript** et **Tailwind CSS**.
   - Typage de données : Création du catalogue complet localisé dans `src/types/index.ts`.
   - Client HTTP : Base centralisée via `axios` (`src/api/client.ts`), qui proxyfie nativement les APIs locales sans encombre sur l'hôte en local avec Vite server: `proxy {'/api': 'http://localhost:5000'}`.
   - Cache de données & State : Implémentation du fetch avec `@tanstack/react-query` pour re-cacher et poller dynamiquement les stats de l'endpoint (`useStats`).

2. **Refonte de l'interface graphique unifiée (Layout/Navigation) :**
   - Reconstruction intégrale du look _Glassmorphism_, _Dark Mode_ & _Gradients dynamiques_ depuis la CSS locale en syntaxe **Tailwind**.
   - Composants d'interface (UI) fonctionnels (e.g., `Card`, `Spinner`).
   - Création du point d'entrée modulaire de l'application via les states d'onglets (Dashboard, Recherche, Fichiers Lourds...). (Les sous-onglets vacants indiquent l'état "🚧 En construction").

3. **Intégration du composant Dashboard :**
   - **Cartes de stat globales :** Extraction des informations clés du NAS.
   - Les sections Graphiques : Conception de graphiques avec `lucide-react` et CSS dynamique pour la "Top Extension" et "NAS Répartition". (Animés en CSS customisé).

4. **Architecture Flask Ajustée :**
   - Dans le `app.py`, remplacement de la méthode unitaire `@app.route("/") -> render_template("index.html")` par un routeur global capturant toutes les routes HTTP non-API grâce à `send_from_directory()`.

---

# Rapport du Chantier 2 (Session 2) — React & Vite (Onglets)

La **seconde session** du Chantier 2 est finalisée ! L'ancienne application Vanilla JS a été intégralement migrée vers la nouvelle architecture frontend ultra-réactive.

## Ce qui a été implémenté

1. **La Recherche Globale (Zustand & React Query) :**
   - Un store global `searchStore.ts` stocke désormais en temps réel les critères (`q`, `tags`, `ordres de tries`, `pagination`), permettant de ne pas perdre de données de recherche si on change d'onglet.
   - Implémentation du `SearchBar` (sources dynamiques NAS, extensions, et système de tags multiples).
   - Intégration fine d'un composant popup (`TagEditor.tsx`) pour éditer, ajouter et recharger dynamiquement les tags locaux de chaque ligne.

2. **Fichiers Lourds & Nettoyage :**
   - Migration complète de l'onglet **Fichiers Lourds** avec conservation des options de filtres en `Top N` et copies dans le presse-papiers (`file://`).
   - L'onglet **Nettoyage** dispose de sa nouvelle interface asynchrone ; gère le "Select All" et affiche hiérarchiquement les doublons.

3. **Évolution (Recharts) :**
   - Abandon pur et dur de *Chart.js* historique au profit de **Recharts** intégré de manière native dans l'écosystème React (`<LineChart />`).
   - L'interface inclut maintenant des sélecteurs de dimension performants (Taille, Fichiers et NAS).
   - Construction d'un tableau delta `DeltaTable` répertoriant les (+ / -) % d'évolution.

4. **Alertes :**
   - Tableau dynamique respectant l'UI Glassmorphism reprenant le monitoring (statuts, règles asynchrones (`/api/alerts/history`), CRONs manuels).

> [!CAUTION]
> L'ancien fichier historique **`app/templates/index.html` a été formellement supprimé**, certifiant la transition officielle vers une architecture 100% découplée. Le Frontend Vite remplace tout le travail historique.

---

# Rapport du Chantier 3 — Scan Incrémental Intelligent

Le **Chantier 3** a été accompli avec succès. Le backend de scan (`indexer.py`) est maintenant considérablement plus rapide au quotidien grâce à une gestion logicielle optimisée avec SQLite.

## Ce qui a été implémenté

1. **Mécanisme de Cache SQLite (`scan_cache.db`) :**
   - Implémentation d'une base de données locale traçant l'intégrité des fichiers avec la validation stricte via un hashing `MD5` des chemins de fichiers.
   - Les indicateurs de modifications (`st_mtime` et `st_size`) pré-détectent tout comportement de la source, inhibant les appels d'indexations redondants Elasticsearch.
   - Utilisation du `PRAGMA journal_mode=WAL` pour tolérer un maximum de contiguïté transactionnelle (multi-threading et parallélisme).

2. **Arguments en Ligne de Commande :**
   - Mise en place d'un parsing d'arguments ergonomique avec le module natif `argparse` permettant de bypasser ou contourner le scan incrémental via `--full-rescan`, `--dry-run` ou de focaliser un seul paramètre NAS via `--source`.

3. **Purge Intelligente :**
   - Les fichiers résiduels qui ont physiquement disparu de la source NAS (`deleted_count`) sont désormais automatiquement retirés de l'index ES à la fin du scan de chaque NAS grâce à un mécanisme de vérification du temps d'apparition (`last_seen < now_iso`).

4. **API Endpoint & Paramétrages :**
   - Exposition du résumé de l'état du Cache au sein de l'API Flask de l'UI (`/api/cache/stats`). L'interface peut lire sans complexité ces analytiques (Total, Tailles, Dates des Derniers Scans) encapsulés par NAS Source.
   - Ajout global non destructif des options du Chantier 3 au sein de la `config.yml` (rubrique `incremental` avec support fallback par défaut).

5. **Tests :**
   - Une suite de tests (`tests/test_incremental.py`) a été rajoutée démontrant l'initialisation isolée de l'index interne par SQlite sans interférométrie sur la version de production.

---

# Rapport du Chantier 4 — Vignettes / Aperçu Inline

Le **Chantier 4** est terminé ! Le catalogue est désormais visuel, permettant d'identifier rapidement le contenu des fichiers multimédias sans les ouvrir.

## Ce qui a été implémenté

1. **Backend Flask (Endpoint `/api/thumbnail`) :**
   - Support des images (Pillow), PDFs (pdf2image/poppler) et vidéos (ffmpeg).
   - Système de cache persistant sur disque (`reports/thumbnails/`) basé sur le hash MD5 du chemin.
   - Sécurités robustes : Vérification de l'indexation ES (anti path-traversal), limite de taille de fichier (500 Mo par défaut) et timeout de génération.

2. **Composant React `ThumbnailPreview.tsx` :**
   - Affichage d'une icône dynamique selon le type de fichier dans la liste.
   - Popover intelligent au survol : se positionne automatiquement pour rester visible à l'écran.
   - Chargement "Lazy" : les vignettes ne sont chargées que lors du survol de la ligne pour optimiser la bande passante.
   - Fallbacks visuels élégants en cas d'erreur ou d'extension non supportée.

3. **Intégration et Configuration :**
   - Mise à jour de la `FileRecord` pour une intégration fluide.
   - Nouvelle section `thumbnails` dans `config.yml` pour piloter le cache, la qualité et les limites de taille.
   - Endpoint de purge (`DELETE /api/thumbnail/cache`) mis à disposition.

4. **Tests :**
   - Test unitaire `tests/test_thumbnails.py` validant la chaîne de traitement Pillow.

---

---

# Rapport de la Phase 1 — Migration PostgreSQL (Pivot)

La **Phase 1** du pivot architectural de l'application a été réalisée avec succès. Le backend et l'indexeur ont été entièrement migrés d'Elasticsearch vers PostgreSQL.

## Ce qui a été implémenté

1. **Module centralisé de Base de Données (`db.py`) :**
   - Création du script de connexion et d'initialisation automatique du schéma SQL.
   - Table `files` créée avec des index optimisés sur le chemin complet (`chemin_complet`), la recherche textuelle (`nom_fichier`, `extension`, `nas_origine`), et les étiquettes (`tags` de type array avec index GIN).

2. **Indexeur PostgreSQL Haute Performance (`indexer.py`) :**
   - Chargement du cache du NAS cible en mémoire vive (RAM) au démarrage du scan pour minimiser les requêtes SQL individuelles.
   - Utilisation de la clause SQL standard `INSERT ... ON CONFLICT (id) DO UPDATE` pour la gestion native du scan incrémental.
   - Purge automatique des miniatures orphelines du disque dur (`reports/thumbnails/*.jpg`) à la fin du scan pour les fichiers physiques ayant disparu.
   - Élimination complète de la base de cache SQLite intermédiaire.

3. **Backend Flask (`app/app.py`) :**
   - Traduction des requêtes Elasticsearch en SQL natif optimisé (recherche floue, comptages, tris).
   - Utilisation de **curseurs serveurs PostgreSQL** via `fetchmany` pour le streaming à mémoire constante de l'export CSV (jusqu'à 50 000 lignes) sans surcharger la RAM du serveur Flask.
   - **Génération de vignettes asynchrone** : Implémentation d'un `ThreadPoolExecutor` (max 2 workers) avec locks par fichier pour traiter Pillow et pdf2image de manière asynchrone sans bloquer les workers Flask/Gunicorn.
   - **Suppression définitive du support vidéo** : Suppression de FFmpeg et désactivation complète des tentatives d'aperçu de vidéos.

4. **Détections et Alertes (`cleaner.py` & `alerter.py`) :**
   - Réécriture des scripts d'analyse pour exécuter leurs calculs sur PostgreSQL.
   - Utilisation de fonctions de fenêtrage SQL (`COUNT(*) OVER(PARTITION BY...)`) dans `cleaner.py` pour détecter instantanément les doublons en une seule requête.

5. **Dépendances (`app/requirements.txt`) :**
   - Remplacement de la dépendance `elasticsearch` par `psycopg2-binary`.

---

# Rapport de la Phase 2 — Injection CSV & Scan Interactif (Pivot)

La **Phase 2** a été réalisée avec succès. L'application intègre désormais des fonctionnalités dynamiques pour alimenter la base de données en direct depuis l'interface web.

## Ce qui a été implémenté

1. **Scan interactif en tâche de fond (`POST /api/scan/run` & `GET /api/scan/status`) :**
   - L'indexeur Python (`indexer.py`) a été doté d'une interface de rappel (callback de progression).
   - Flask peut maintenant lancer le catalogage d'une source NAS/PC dans un thread en arrière-plan.
   - Les modifications sont écrites en temps réel dans le fichier `config.yml` pour persister la source configurée.
   - L'état d'avancement du scan (nombre de fichiers traités, statut courant, erreurs éventuelles) est stocké globalement et exposé via un endpoint de statut interrogé par polling.

2. **Importation de données CSV (`POST /api/import/csv`) :**
   - Nouvel endpoint Flask capable de recevoir un fichier CSV structuré contenant des inventaires de fichiers.
   - Hachage et dédoublonnage automatique en SQL à la volée (`ON CONFLICT DO UPDATE`) avec gestion de lot (batchs de 1 000 lignes) pour des performances d'insertion maximales.
   - Détection automatique de l'extension de fichier si non fournie.

3. **Intégration d'API frontend (`app/frontend/src/api/scan.ts`) :**
   - Wrapper d'API typé en TypeScript pour appeler les nouveaux endpoints et gérer le téléversement de fichiers multipart (`FormData`).

4. **Onglet de configuration et de contrôle React (`ConfigTab.tsx`) :**
   - **Formulaire de scan** : Permet de saisir le chemin absolu et le label de la source, avec option de rescan complet. Affiche une vue de chargement interactive en temps réel pendant que le scanneur tourne.
   - **Formulaire d'import CSV** : Zone de glisser-déposer de fichier CSV soignée avec vérification des colonnes requises et affichage des messages de confirmation du nombre de fichiers injectés.
   - **Mise à jour du Layout** : Ajout de l'onglet de Configuration (`⚙️ Scan & Import`) et mise à jour de l'indicateur d'état vers "PostgreSQL connecté".

---

# Rapport de la Phase 3 — Compilation en Exécutable (.exe)

La **Phase 3** (dernière phase du chantier) a été menée à bien. L'application est maintenant entièrement packagée dans un unique fichier exécutable Windows autonome (`dist/nas_catalog.exe`) capable de se connecter à votre base de données PostgreSQL réseau et d'être configuré directement depuis son interface web.

## Ce qui a été implémenté

1. **Compilation autonome avec PyInstaller (`nas_catalog.exe`) :**
   - Création du fichier `app/__init__.py` pour transformer le répertoire de l'application en un véritable package Python, permettant à PyInstaller de mapper correctement la structure d'imports.
   - Résolution automatique des dépendances DLL en forçant la recherche de DLL critiques d'Anaconda (comme `ffi.dll` et les librairies OpenSSL) en modifiant temporairement la variable d'environnement `PATH` lors de la compilation.
   - Intégration de la structure React buildée (`app/static/dist/`) directement à l'intérieur du fichier exécutable unique via l'argument `--add-data`.

2. **Refactorisation In-Process (Sans Python requis sur la machine cible) :**
   - Réécriture de l'exécution du nettoyage (`cleaner.py`). Auparavant lancé comme sous-processus via `subprocess.run(["python", ...])`, la logique a été restructurée dans un module réutilisable `run_cleaner` et directement importée et exécutée en interne par Flask.
   - Cela supprime tout besoin d'avoir un interpréteur Python configuré sur la machine de destination.

3. **Résolution Dynamique des Chemins au Runtime :**
   - Mise à jour de `app/start.py` pour détecter s'il s'exécute de façon autonome (`sys.frozen`).
   - Si l'application tourne dans l'exécutable, le répertoire racine (`PROJECT_ROOT`) est configuré pour être le répertoire contenant le fichier `.exe` lui-même. Cela garantit que les rapports, les fichiers d'historique de scan, les snapshots et le fichier `config.yml` sont écrits de manière persistante à côté du programme, et non dans le dossier d'extraction temporaire de PyInstaller (`_MEIPASS`).

4. **Robustesse et Gestion Automatique de la Config :**
   - Si le fichier `config.yml` n'existe pas lors du démarrage de `nas_catalog.exe`, un fichier par défaut sain est automatiquement généré à côté du fichier exécutable.
   - Remplacement de tous les caractères Unicode et icônes (comme `✓` ou `⚠️`) par des équivalents ASCII (comme `[OK]` ou `[WARNING]`) dans les impressions consoles pour éviter les crashs de démarrage liés aux limitations d'encodage par défaut des terminaux Windows (`cp1252`).

## Plan de vérification et Tests effectués

Nous avons simulé un environnement utilisateur réel de bout en bout :
1. **Initialisation de la base** : Démarrage d'un conteneur PostgreSQL (`postgis/postgis:16-3.4`) sur le port local `5432` avec la base `nas_catalog`.
2. **Lancement de l'exécutable** : Démarrage en tâche de fond de `dist/nas_catalog.exe`.
   - L'exécutable a créé son fichier `config.yml` automatiquement.
   - Il a établi la connexion avec PostgreSQL et a généré avec succès toutes les tables (schéma SQL de la table `files`, index textuels et GIN).
   - Le serveur local s'est lancé sur le port `5000`.
3. **Validation de l'interface** : Utilisation d'un subagent de navigation web automatisé.
   - Accès à `http://localhost:5000` (interface React chargée et affichage des statistiques à `0`).
   - Navigation vers l'onglet **Scan & Import**.
   - Lancement d'un scan du sous-dossier `tests/` sous le label `local-test`.
   - Le scan a calculé les deltas (4 nouveaux fichiers) et les a insérés dans PostgreSQL.
   - Les statistiques du tableau de bord se sont mises à jour en direct (4 fichiers, 10 Ko).
   - Les fichiers scannés (`test_thumbnails.py`, `test_incremental.py`, etc.) ont été recherchés et trouvés avec succès dans l'onglet **Recherche**.
   - Le snapshot de scan s'est écrit correctement dans le dossier de rapports à côté de l'exécutable.
