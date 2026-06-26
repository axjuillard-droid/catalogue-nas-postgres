# 📖 Guide d'utilisation — Catalogue de Données NAS (Version PostgreSQL Aéronavale)

Ce guide documente **étape par étape** comment configurer, lancer, développer et exploiter le système de catalogue. 

> [!NOTE]
> **Sécurité (Conformité SSI Aéronavale)** :
> Cette version du catalogue a été durcie pour respecter des normes strictes de sécurité. Les fonctionnalités d'écritures locales superflues (vignettes de prévisualisation, snapshots au format JSON, rapports locaux) et les liaisons réseau sortantes (alertes e-mails SMTP, exécution de scripts externes via subprocess) ont été retirées ou centralisées de manière sécurisée en base de données.

---

## 🏗️ Architecture du Projet

* **Frontend** : Application mono-page (SPA) moderne construite en **React 18**, **TypeScript**, et **Tailwind CSS**. Elle est gérée en développement par **Vite**.
* **Backend** : API REST développée en **Python** avec le framework **Flask**. En production, l'application est servie de manière stable par le serveur WSGI **Gunicorn**.
* **Base de données (Centralisée)** : **PostgreSQL** stocke l'intégralité des métadonnées des fichiers, le cache d'indexation incrémental, l'historique d'évolution (snapshots) et la configuration applicative. Aucun stockage ou cache local n'est utilisé sur la machine de l'utilisateur.

---

## 🛠️ Mode Développement (Live Reload & Flexibilité)

C'est le mode recommandé pendant les phases de modification du code. Il permet d'avoir le rafraîchissement automatique à chaud de l'interface et du serveur.

### Étape 1 : Démarrer la base de données de test (PostgreSQL)
Si vous utilisez Docker localement pour vos tests, lancez l'instance PostgreSQL avec Docker Compose :
```powershell
docker compose -f docker-compose.dev.yml up -d
```
*La base de données PostgreSQL sera disponible sur `localhost:5432` avec les identifiants configurés dans votre fichier `.env.dev`.*

### Étape 2 : Configurer les variables d'environnement
Faites une copie du fichier d'exemple pour créer votre configuration locale :
```powershell
Copy-Item .env.example .env
```
Ajustez les valeurs de connexion PostgreSQL si nécessaire dans votre fichier `.env` ou `.env.dev`.

### Étape 3 : Lancer le Backend Python (Flask)
Depuis la racine du projet :
```powershell
python app/start.py
```
*Le backend Flask démarre et se met à l'écoute des requêtes API sur [http://localhost:5000](http://localhost:5000).*

### Étape 4 : Lancer le Frontend React (Vite)
Dans un autre terminal :
```powershell
cd app/frontend
npm install      # Lors de la première installation
npm run dev
```
*Vite démarre son serveur de développement sur [http://localhost:5173](http://localhost:5173).*

👉 **Utilisation** : Ouvrez votre navigateur sur **[http://localhost:5173](http://localhost:5173)**. Toute modification apportée au code frontend sera immédiatement visible à l'écran sans rafraîchir manuellement la page.

---

## 🚀 Mode Production & Compilation (.exe autonome)

Ce mode est utilisé pour le déploiement final. Il compile le frontend et le backend dans un exécutable Windows unique et indépendant, ne nécessitant aucune installation de Python ou Node.js sur le poste cible.

### Étape 1 : Compiler le Frontend React
Pour intégrer la version finale de l'interface au package, compilez le code frontend :
```powershell
cd app/frontend
npm run build
```
*Vite génère les fichiers statiques de production dans le répertoire `app/static/dist/`.*

### Étape 2 : Packager l'application avec PyInstaller
Revenez à la racine du projet et compilez l'application en utilisant le fichier de configuration de packaging :
```powershell
pyinstaller nas_catalog.spec --clean
```
*Cette commande produit l'exécutable autonome final dans le dossier `dist/nas_catalog.exe`.*

### Étape 3 : Lancer l'application de bureau
Double-cliquez sur `dist/nas_catalog.exe` (ou exécutez-le dans votre terminal) :
```powershell
./dist/nas_catalog.exe
```
* Le serveur Flask intégré démarre en tâche de fond sur le port `5000`.
* Votre navigateur par défaut s'ouvre automatiquement sur **[http://localhost:5000](http://localhost:5000)**.
* **Liaison de données** : Lors du premier démarrage de la session, saisissez l'URL de votre base PostgreSQL centralisée dans la page de garde (ex. : `postgresql://postgres:postgres@localhost:5432/nas_catalog`). L'application se connecte, valide la structure de la base et ouvre l'interface complète.

---

## 🔍 Exploration des Fonctionnalités

### 📊 Tableau de bord (Dashboard)
Affiche les indicateurs globaux du volume indexé (nombre de fichiers scannés, volume total cumulé en To/Go, fichiers vides, répartition par extension et par source).

### ⚙️ Scan & Import (Alimentation)
Vous disposez de deux méthodes pour ajouter des fichiers dans votre catalogue centralisé :
1. **Lancement d'un Scan en direct** : Saisissez le chemin absolu d'un dossier local ou réseau (ex: `D:/Partage/Documents` ou `\\ServeurNAS\Archives`) et attribuez-lui un label. Cliquez sur "Démarrer".
   * *Indexation incrémentale* : L'indexeur détecte les fichiers modifiés et évite de réindexer les fichiers intacts en comparant leurs métadonnées avec la base de données.
   * *Nettoyage intelligent* : Les fichiers physiquement retirés d'un dossier sont automatiquement supprimés du catalogue en base de données en fin de scan.
   * *Sécurité des chemins* : Le système bloque automatiquement les scans de chemins imbriqués ou parents d'une source existante pour éviter les doublons.
2. **Import de données CSV** : Téléversez un fichier CSV listant des inventaires de fichiers pour peupler rapidement le catalogue de métadonnées.

### 🔎 Recherche & Tags
* Recherche textuelle floue instantanée sur les noms et chemins de fichiers.
* Filtres multicritères par source d'origine, par extension et par étiquettes (tags).
* **Gestion des tags** : Cliquez sur le bouton `+` à côté d'une ligne pour associer des mots-clés (`important`, `projet_termine`, `a_verifier`). Les tags sont persistés sous forme de tableaux SQL dans PostgreSQL pour une indexation ultra-rapide.
* **Export CSV** : Exportez vos résultats filtrés (jusqu'à 50 000 lignes) dans un fichier CSV lisible sous Excel.

### ⚖️ Fichiers lourds & Nettoyage
* Identifiez les 10, 20 ou 50 fichiers les plus volumineux par source NAS pour cibler les nettoyages.
* Lancez des requêtes d'analyse SQL pour repérer en un clic les doublons (même nom et même taille), les fichiers vides (0 octet) et les extensions temporaires parasites.

---

## 🛠️ Résolution des problèmes courants

| Symptôme | Cause probable | Solution |
|---|---|---|
| **L'exécutable ou start.py se ferme aussitôt** | Le port `5000` est déjà utilisé sur le PC. | Définissez une variable d'environnement `PORT` différente (ex: `set PORT=8080`) avant de lancer l'application. |
| **Erreur de connexion PostgreSQL** | Le serveur PostgreSQL est éteint ou l'URL de connexion est incorrecte. | Vérifiez que le conteneur PostgreSQL est bien actif (`docker ps`). Assurez-vous d'avoir saisi la bonne URL sur la page de liaison. |
| **"ModuleNotFoundError" au lancement de start.py** | Les dépendances Python ne sont pas installées dans votre environnement de dev. | Exécutez `pip install -r app/requirements.txt` ou relancez le script d'installation automatique `./install.ps1`. |
| **Les modifications du frontend React ne s'affichent pas sur le port 5000** | Vous n'avez pas re-compilé le frontend en production. | Lancez `npm run build` dans le dossier frontend pour mettre à jour les fichiers statiques de production. En développement, utilisez le port `5173` lancé via `npm run dev`. |
