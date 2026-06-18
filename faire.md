# ⚡ Démarrage Rapide — Catalogue Multi-NAS

## Option 1 : L'Installation Express (Recommandée)
Lancez simplement ce script depuis un terminal **PowerShell**. Il gère la création des dossiers, configure les sources, lance Docker, attend la base de données et ouvre directement votre navigateur :
```powershell
.\install.ps1
```

---

## Option 2 : L'Installation Classique (En 4 étapes)

**1. Démarrer l'infrastructure Docker**
```powershell
docker compose up -d
```

**2. Installer les paquets locaux**
*(L'interface tourne sous Docker, mais les indexeurs tournent sur votre PC)*
```powershell
pip install "elasticsearch>=8.0,<9.0" pyyaml
```

**3. Lancer l'indexation**
Ouvrez le fichier `config.yml` pour y définir vos dossiers à scanner (⚠️ *Utilisez des slash `/` et non des antislash `\`!*) puis lancez :
```powershell
python indexer.py
```
*(Grâce au nouveau cache intelligent, vous pouvez relancer cette commande à volonté, l'indexation ne scannera que les nouveaux fichiers).*

**👉 Ouvrez enfin l'interface web : [http://localhost:5000](http://localhost:5000)**
