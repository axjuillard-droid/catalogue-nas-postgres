# 📖 Guide d'utilisation — Catalogue de Données NAS (Version PostgreSQL Exécutable)

Ce guide documente **étape par étape** comment configurer, lancer et exploiter le système de catalogue en version application de bureau autonome (.exe) connectée à une base de données PostgreSQL.

---

## Architecture de l'Application

L'application est packagée sous forme d'exécutable autonome pour Windows (`nas_catalog.exe`).
- **Serveur web intégré** : Flask tourne en tâche de fond sur `http://localhost:5000`.
- **Base de données** : Connexion réseau directe à **PostgreSQL** (aucun moteur Elasticsearch ou Kibana n'est requis).
- **Zéro installation Python** : L'exécutable intègre toutes les librairies requises (incluant l'indexeur, le nettoyeur, la gestion des images Pillow, et le driver PostgreSQL).

---

## Étape 1 — Préparer la Base de Données PostgreSQL

L'application requiert une base de données PostgreSQL accessible sur le réseau.

### Option A : Lancer rapidement via Docker (Recommandé pour test)
Si vous disposez de Docker Desktop, exécutez la commande suivante pour démarrer une instance locale :

```powershell
docker run --name nas-postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=nas_catalog -p 5432:5432 -d postgres
```

### Option B : Utiliser un serveur PostgreSQL existant
Il vous suffit de créer une base de données vide (ex: `nas_catalog`) sur votre serveur PostgreSQL. L'exécutable se chargera d'initialiser automatiquement le schéma (tables, index) au premier démarrage.
  
---

## Étape 2 — Démarrer le Catalogue

1. Téléchargez ou copiez le fichier `nas_catalog.exe` dans le dossier de votre choix.
2. Double-cliquez sur `nas_catalog.exe` (ou lancez-le depuis un terminal).

### Comportement au premier démarrage :
- Un fichier `config.yml` par défaut est automatiquement généré à côté du fichier `.exe`.
- Un dossier `reports/` (contenant les snapshots et les vignettes de cache) est créé.
- Votre navigateur par défaut s'ouvre automatiquement sur : **http://localhost:5000**.

---

## Étape 3 — Configurer la Connexion et les Dossiers

Ouvrez le fichier `config.yml` généré à côté de l'exécutable pour ajuster les paramètres :

```yaml
database:
  # Renseignez ici l'URL de connexion à votre base PostgreSQL
  url: "postgresql://postgres:postgres@localhost:5432/nas_catalog"

nas_sources: []  # Vous pouvez ajouter vos dossiers ici ou directement depuis l'interface web !

options:
  calculate_hash: false # Activer à true si vous souhaitez calculer l'empreinte MD5 (plus lent)
  scan_threads: 4

incremental:
  enabled: true
  cleanup_deleted: true

thumbnails:
  enabled: false # Activer à true pour générer des miniatures (images/PDF)
  cache_dir: "reports/thumbnails"
  max_file_size_mb: 500
  pdf_dpi: 72
```

> [!NOTE]
> Après avoir modifié la configuration de la base de données dans le fichier `config.yml`, fermez la console du programme et relancez `nas_catalog.exe` pour appliquer les nouveaux paramètres de connexion.

---

## Étape 4 — Indexation et Alimentation des Données

Vous disposez de deux méthodes interactives pour injecter des métadonnées dans votre catalogue directement depuis l'interface web (onglet **⚙️ Scan & Import**) :

### Méthode 1 : Lancer un scan en direct
1. Saisissez le **Chemin absolu** du dossier local ou réseau à indexer (ex: `D:/Partage/Photos` ou `\\ServeurNAS\Documents`).
2. Saisissez un **Nom de source (Label)** (ex: `nas_photo`).
3. Cochez **Forcer un scan complet** si vous souhaitez ignorer le cache incrémental.
4. Cliquez sur **Démarrer le scan**. Un indicateur visuel affiche la progression en temps réel.

### Méthode 2 : Importer un inventaire CSV
Si vous disposez déjà d'un fichier CSV listant des fichiers, vous pouvez l'importer en un clic :
1. Faites glisser votre fichier CSV dans la zone d'import.
2. Le CSV doit posséder au minimum les colonnes suivantes :
   - `chemin_complet` (chemin absolu du fichier)
   - `taille` (en octets)
   - `nas_origine` (nom du NAS / de la source)
   - *Optionnel* : `nom_fichier`, `extension`, `date_modification`, `tags` (séparés par des virgules)
3. Cliquez sur **Importer le CSV**.

---

## Étape 5 — Rechercher et Naviguer dans le Catalogue

Ouvrez l'interface sur **http://localhost:5000** :

### 📊 Tableau de bord
Affiche la synthèse de vos volumes : volume total indexé, nombre total de fichiers, proportion de fichiers vides, top des extensions de fichiers et répartition par source d'origine.

### 🔍 Recherche multicritères
- Recherche plein texte instantanée dans les noms et chemins de fichiers.
- Filtres avancés par extension, source d'origine, présence de tags, ou fichiers vides (taille 0).
- Tri instantané par taille, date de modification ou nom.
- **Gestion des tags** : Cliquez sur le bouton `+` à côté d'une ligne pour associer des étiquettes personnalisées (`important`, `projet_termine`, `a_verifier`).
- **Export CSV** : Exportez vos résultats de recherche filtrés (jusqu'à 50 000 lignes) au format CSV lisible sous Excel.

### ⚖️ Fichiers lourds
Affiche les 10, 20 ou 50 fichiers les plus volumineux du catalogue pour identifier rapidement les cibles de nettoyage, filtrables par NAS.

### 🧹 Nettoyage intelligent
Cliquez sur **Analyser maintenant** pour détecter 5 catégories de fichiers inutiles en une seule passe :
- **Fichiers vides** : Fichiers de 0 octet.
- **Doublons** : Fichiers ayant exactement les mêmes noms et tailles.
- **Extensions parasites** : Fichiers temporaires ou résiduels (`.tmp`, `.log`, `.bak`, `.lnk`).
- **Fichiers anciens** : Non modifiés depuis plus de N ans (seuil personnalisable).
- **Fichiers très petits** : Fichiers de moins de 1 Ko hors extensions utiles.

*Suppression* : Cochez les lignes suspectes et cliquez sur **Supprimer la sélection** pour les effacer physiquement du disque et mettre à jour la base PostgreSQL en une seule opération.

---

## Résolution des Problèmes Courants

| Symptôme | Cause probable | Solution |
|---|---|---|
| **L'exécutable se ferme tout de suite au lancement** | Port 5000 déjà utilisé | Libérez le port 5000 ou définissez la variable d'environnement `PORT` à une autre valeur avant de lancer l'exécutable. |
| **"Impossible d'initialiser PostgreSQL" au démarrage** | Le serveur PostgreSQL est éteint ou l'URL est erronée | Assurez-vous que le serveur PostgreSQL est démarré. Vérifiez l'URL dans `config.yml`. |
| **Erreur d'encodage Unicode au lancement** | Console Windows non compatible UTF-8 | L'exécutable a été corrigé pour n'afficher que des caractères ASCII standard sur la console Windows. Relancez l'exécutable. |
| **Le scan de dossier échoue** | Permissions d'accès insuffisantes sur le dossier cible | Lancez `nas_catalog.exe` avec des privilèges suffisants ou assurez-vous que les partages réseau sont montés sur Windows. |
| **La suppression de doublons échoue** | Fichiers en cours d'utilisation ou en lecture seule | Fermez l'application qui utilise le fichier cible et réessayez. |
