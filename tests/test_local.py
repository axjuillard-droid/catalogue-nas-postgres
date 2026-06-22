"""
test_local.py
─────────────
Script de validation de l'environnement de test local.
Vérifie : connexion PostgreSQL, schéma BDD, indexation, endpoints Flask.

Usage :
    python tests/test_local.py
    python tests/test_local.py --url postgresql://postgres:postgres@localhost:5432/nas_catalog
"""
import sys
import os
import json
import argparse
import traceback
from pathlib import Path
from datetime import datetime

# Ajouter le dossier racine au PATH
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def print_ok(msg):
    print(f"  [OK]  {msg}")

def print_fail(msg):
    print(f"  [FAIL] {msg}")

def print_step(msg):
    print(f"\n{'─' * 60}")
    print(f"  {msg}")
    print(f"{'─' * 60}")


# ────────────────────────────────────────────────
# Test 1 : Connexion PostgreSQL
# ────────────────────────────────────────────────
def test_connexion(db_url: str) -> bool:
    print_step("Test 1 : Connexion PostgreSQL")
    try:
        import psycopg2
        conn = psycopg2.connect(db_url)
        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            version = cur.fetchone()[0]
        conn.close()
        print_ok(f"Connexion établie : {version[:60]}...")
        return True
    except Exception as e:
        print_fail(f"Connexion impossible : {e}")
        print("  → Vérifiez que le container Docker est démarré :")
        print("    docker compose -f docker-compose.dev.yml up -d")
        return False


# ────────────────────────────────────────────────
# Test 2 : Initialisation du schéma
# ────────────────────────────────────────────────
def test_schema(db_url: str) -> bool:
    print_step("Test 2 : Initialisation du schéma PostgreSQL")
    try:
        import psycopg2
        from db import init_db
        conn = psycopg2.connect(db_url)
        conn.autocommit = False
        init_db(conn)
        conn.close()
        print_ok("Schéma initialisé (table 'files' + index)")
        return True
    except Exception as e:
        print_fail(f"Erreur schéma : {e}")
        return False


# ────────────────────────────────────────────────
# Test 3 : Scan d'un dossier de test
# ────────────────────────────────────────────────
def test_scan(db_url: str) -> bool:
    print_step("Test 3 : Scan du dossier tests/data/")
    data_dir = PROJECT_ROOT / "tests" / "data"
    if not data_dir.exists():
        print_fail(f"Dossier de test introuvable : {data_dir}")
        return False

    try:
        import psycopg2
        import db
        from indexer import DataCataloger
        import argparse as _argparse

        # Définir l'URL de BDD dans l'environnement et en mémoire
        os.environ["DATABASE_URL"] = db_url
        db.set_db_url(db_url)

        # Enregistrer la source de test dans la base
        conn = psycopg2.connect(db_url)
        db.upsert_source(conn, "TEST_DATA", str(data_dir))
        conn.close()

        args = _argparse.Namespace(
            full_rescan=True, dry_run=False, recreate_index=False
        )
        cataloger = DataCataloger(
            source={"label": "TEST_DATA", "path": str(data_dir)},
            args=args
        )
        cataloger.run()

        # Vérifier le résultat
        conn = psycopg2.connect(db_url)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM files WHERE nas_origine = 'TEST_DATA'")
            count = cur.fetchone()[0]
        conn.close()

        print_ok(f"{count} fichier(s) indexé(s) depuis tests/data/")
        return count > 0

    except Exception as e:
        print_fail(f"Erreur scan : {e}")
        traceback.print_exc()
        return False


# ────────────────────────────────────────────────
# Test 4 : Endpoints Flask
# ────────────────────────────────────────────────
def test_endpoints(base_url: str = "http://localhost:5000") -> bool:
    print_step(f"Test 4 : Endpoints Flask ({base_url})")
    try:
        import urllib.request
        import urllib.error

        endpoints = [
            ("/api/stats",        "Statistiques globales"),
            ("/api/sources",      "Liste des sources"),
            ("/api/search?q=&size=5", "Recherche (vide)"),
            ("/api/cache/stats",  "Stats cache"),
            ("/api/stats/age-distribution", "Distribution par âge"),
        ]

        all_ok = True
        for path, label in endpoints:
            url = f"{base_url}{path}"
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    data = json.loads(resp.read().decode())
                    print_ok(f"{label} ({path}) → HTTP {resp.status}")
            except urllib.error.HTTPError as e:
                print_fail(f"{label} ({path}) → HTTP {e.code}")
                all_ok = False
            except Exception as e:
                print_fail(f"{label} ({path}) → {e}")
                all_ok = False

        # Test connexion avec URL invalide: doit retourner 400 Bad Request
        try:
            import urllib.request
            req = urllib.request.Request(
                f"{base_url}/api/db/connect",
                data=b'{"url": "postgresql://test_invalid_host_xyz:5432/db"}',
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            try:
                urllib.request.urlopen(req, timeout=5)
                print_fail("/api/db/connect avec URL invalide → aurait dû échouer !")
                all_ok = False
            except urllib.error.HTTPError as e:
                if e.code == 400:
                    print_ok("Connexion échouée avec 400 Bad Request (correct car hôte invalide)")
                else:
                    print_fail(f"Connexion invalide → HTTP {e.code} (attendu 400)")
        except Exception as e:
            print_fail(f"Test connexion invalide : {e}")

        return all_ok

    except Exception as e:
        print_fail(f"Erreur endpoints : {e}")
        print("  → Vérifiez que l'application Flask est démarrée : python app/start.py")
        return False


# ────────────────────────────────────────────────
# Main
# ────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Validation de l'environnement de test local")
    parser.add_argument(
        "--url",
        default=os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/nas_catalog"),
        help="URL PostgreSQL de test"
    )
    parser.add_argument(
        "--app-url",
        default="http://localhost:5000",
        help="URL de base de l'application Flask"
    )
    parser.add_argument(
        "--skip-flask",
        action="store_true",
        help="Ignorer les tests Flask (si l'app n'est pas démarrée)"
    )
    args = parser.parse_args()

    print(f"\n{'═' * 60}")
    print(f"  Catalogue NAS — Tests locaux")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'═' * 60}")
    print(f"  DB  : {args.url.replace(args.url.split('@')[0].split('//')[1], '***:***')}")
    print(f"  App : {args.app_url}")

    results = []
    results.append(test_connexion(args.url))
    if results[-1]:
        results.append(test_schema(args.url))
        results.append(test_scan(args.url))

    if not args.skip_flask:
        results.append(test_endpoints(args.app_url))

    passed = sum(results)
    total = len(results)

    print(f"\n{'═' * 60}")
    status = "SUCCÈS" if passed == total else "ÉCHEC PARTIEL"
    print(f"  Résultat : {passed}/{total} tests passés — {status}")
    print(f"{'═' * 60}\n")

    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
