# 🗂️ Catalogue de Données Multi-NAS (Version Bureau & PostgreSQL)

Système d'indexation massive de métadonnées de fichiers pour disques réseau (NAS) et locaux, stockées sur une base de données **PostgreSQL** réseau et pilotables depuis une **application exécutable autonome** avec interface web moderne.

---

## 🏗️ Nouvelle Architecture Technique (Desktop App)

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Machine Utilisateur (PC)                        │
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
└────────────────────┼───────────────────────────────────────────────────┘
                     ▼
       ┌───────────────────────────┐      Navigateur Web
       │  Base de données          │ ◄─── http://localhost:5000
       │  PostgreSQL (Réseau/Docker)│
       └───────────────────────────┘
```

Le système repose sur quatre piliers :

1. **Application de bureau autonome (`nas_catalog.exe`)** : Compilée via PyInstaller, regroupant le backend Python (Flask) et le frontend React de façon transparente.
2. **Base de données PostgreSQL externe** : Stocke toutes les métadonnées de manière ultra-rapide (les index et requêtes Elasticsearch ont été migrés vers du SQL optimisé).
3. **Scan interactif depuis l'interface** : Plus besoin de terminal pour indexer ! Vous configurez vos sources et lancez l'indexation directement depuis la page web.
4. **Importation de données CSV** : Permet d'injecter facilement des listes de fichiers existantes sous format CSV pour enrichir le catalogue.

---

## 📄 Description des fonctionnalités clés

### Recherche & Analyse multicritères
- Recherche floue instantanée sur les noms de fichiers et dossiers.
- Filtres avancés par NAS d'origine, par extension de fichier et par étiquettes (tags).
- Visualisation de l'évolution de la volumétrie globale et des répartitions d'extensions via des graphiques interactifs.

### Outils de Tri
- Repérage des fichiers lourds pour identifier l'utilisation de l'espace.
- Tri des résultats par date, taille, et nom de fichier.

### Scan intelligent
- Lancement de l'indexation d'un dossier directement en fournissant son chemin d'accès.
- Détection des conflits et doublons de dossiers (identiques, parents ou enfants) pour éviter la sur-indexation.

---

## 🚀 Démarrage Rapide

### 1. Prérequis base de données
L'application nécessite une base de données **PostgreSQL** accessible. Vous pouvez démarrer une instance locale pour test via Docker :
```bash
docker run --name pg-catalog -e POSTGRES_DB=nas_catalog -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d postgres
```

### 2. Lancement
1. Double-cliquez sur `nas_catalog.exe` (ou lancez `python app/start.py` en mode développement).
2. Votre navigateur s'ouvre automatiquement sur : **[http://localhost:5000](http://localhost:5000)**.
3. Saisissez l'URL de votre base de données PostgreSQL sur la page de liaison de données (ex: `postgresql://postgres:postgres@localhost:5432/nas_catalog`).
4. Lancez vos scans directement depuis l'interface web !