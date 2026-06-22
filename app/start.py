import os
import sys
import time
import webbrowser
import threading
from pathlib import Path

# Ajouter le répertoire parent au PATH de recherche Python
if getattr(sys, 'frozen', False):
    PROJECT_ROOT = Path(sys.executable).parent
else:
    PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Charger l'application Flask
from app.app import app
from db import get_db_connection, init_db, get_db_url

def open_browser():
    time.sleep(1.5)
    print("Ouverture du navigateur vers http://localhost:5000 ...")
    webbrowser.open("http://localhost:5000")

def main():
    # Créer les répertoires nécessaires
    (PROJECT_ROOT / "reports" / "snapshots").mkdir(parents=True, exist_ok=True)

    # Tentative de connexion auto si DATABASE_URL est définie (mode test/CI)
    db_url = get_db_url()
    if db_url:
        try:
            conn = get_db_connection()
            init_db(conn)
            conn.close()
            print("[OK] Connexion PostgreSQL établie et schéma vérifié.")
        except Exception as e:
            print(f"[WARNING] Connexion PostgreSQL impossible au démarrage : {e}")
            print("Utilisez la page 'Liaison de données' pour vous connecter.")
    else:
        print("[INFO] Aucune URL de base de données configurée.")
        print("[INFO] Utilisez la page 'Liaison de données' pour vous connecter au serveur PostgreSQL.")

    # Démarrer l'ouverture du navigateur
    t = threading.Thread(target=open_browser)
    t.daemon = True
    t.start()

    # Démarrer le serveur Flask (localhost uniquement)
    port = int(os.environ.get("PORT", 5000))
    print(f"Démarrage du Catalogue NAS sur le port {port}...")
    app.run(host="127.0.0.1", port=port, debug=False)

if __name__ == "__main__":
    main()
