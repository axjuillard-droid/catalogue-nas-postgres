# ✅ Installation — Catalogue NAS

## 1. Pré-requis
- Installer **Docker Desktop** (avec WSL2 activé)
- Installer **Python 3.9+**
- Cloner / copier ce dossier sur la machine

## 2. Dépendances Python
```powershell
pip install "elasticsearch>=8.0,<9.0" pyyaml
```

## 3. Configurer les sources
Ouvrir `config.yml` et renseigner les dossiers à scanner :
```yaml
nas_sources:
  - path: "C:/Users/VotreNom/Documents"
    label: "PC_LOCAL"
```
> ⚠️ Utiliser `/` dans les chemins, jamais `\`
> **Remplacer le chemin par vos propres dossiers avant de lancer l'indexation.**

## 4. Démarrer Docker
```powershell
docker compose up -d
```
Attendre ~30 secondes qu'Elasticsearch soit prêt (statut `yellow` ou `green`).

## 5. Indexer les fichiers
```powershell
python indexer.py
```

## 6. (Première fois uniquement) Migrer le mapping
```powershell
python migrate_add_tags.py
```

## 7. Ouvrir l'interface
👉 **http://localhost:5000**
