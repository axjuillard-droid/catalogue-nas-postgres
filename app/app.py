"""
Catalogue NAS — Backend Flask (Version PostgreSQL)
Refactorisé pour déploiement Windows 10 — Aéronavale
Suppressions SSI : thumbnails, cleanup physique, alertes, email SMTP
"""
import os
import io
import csv
import json
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, jsonify, request, Response, stream_with_context, send_from_directory, send_file
import sys
import psycopg2
from psycopg2.extras import execute_values
from concurrent.futures import ThreadPoolExecutor
import threading

# Répertoire racine du projet (parent du dossier app/)
PROJECT_ROOT_RAW = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT_RAW))

# Importer le gestionnaire de base de données PostgreSQL
from db import get_project_root, get_db_connection, init_db, get_db_url
PROJECT_ROOT = get_project_root()


app = Flask(__name__)


# ──────────────────────────────────────────────
# Routes UI
# ──────────────────────────────────────────────
@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_react(path):
    if path.startswith('api/'):
        return {'error': 'Not found'}, 404
    dist_dir = os.path.join(os.path.dirname(__file__), 'static', 'dist')
    if os.path.exists(os.path.join(dist_dir, path)) and path != "":
        return send_from_directory(dist_dir, path)
    return send_from_directory(dist_dir, 'index.html')


# ──────────────────────────────────────────────
# Utilitaires de sécurité
# ──────────────────────────────────────────────
def _check_api_token():
    """
    Réseau fermé de confiance : retour automatique de True.
    """
    return True

def _is_path_allowed(path_str: str) -> bool:
    """
    Réseau fermé de confiance : retour automatique de True.
    """
    return True


# ──────────────────────────────────────────────
# API – Connexion Base de Données (Gate Page)
# ──────────────────────────────────────────────
import db

@app.route("/api/db/status", methods=["GET"])
def api_db_status():
    url = get_db_url()
    if not url:
        return jsonify({"connected": False, "message": "Aucune URL de base de données configurée"})

    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()

        # Obscurcir l'URL pour la sécurité
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            obfuscated = f"{parsed.scheme}://{parsed.username}:******@{parsed.hostname}:{parsed.port}{parsed.path}"
        except Exception:
            obfuscated = "postgresql://******"

        return jsonify({"connected": True, "url": obfuscated})
    except Exception as e:
        return jsonify({"connected": False, "error": str(e), "message": "Impossible de se connecter à la base de données"})

@app.route("/api/db/connect", methods=["POST"])
def api_db_connect():
    """
    Connexion à une base de données PostgreSQL.
    """
    data = request.get_json(force=True) or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "URL de base de données requise"}), 400

    try:
        conn = psycopg2.connect(url)
        conn.autocommit = False
        init_db(conn)
        conn.close()

        db.set_db_url(url)
        return jsonify({"ok": True, "message": "Liaison de données établie avec succès"})
    except Exception as e:
        return jsonify({"error": f"Échec de connexion : {str(e)}"}), 400


# ──────────────────────────────────────────────
# API – Recherche
# ──────────────────────────────────────────────
@app.route("/api/search")
def api_search():
    """
    Paramètres GET :
      q        : texte libre (défaut: *)
      source   : label NAS exact
      ext      : extension (ex: pdf)
      empty    : "true" pour fichiers vides seulement
      tags     : liste de tags (param répété ou virgule-séparé)
      sort     : champ de tri (date_modification | taille | nom_fichier.keyword)
      order    : asc | desc
      from     : offset pagination (défaut: 0)
      size     : nb résultats (défaut: 20, max: 100)
    """
    q          = request.args.get("q", "").strip()
    source     = request.args.get("source", "")
    ext        = request.args.get("ext", "")
    empty      = request.args.get("empty", "") == "true"
    sort_by    = request.args.get("sort", "date_modification")
    order      = request.args.get("order", "desc")
    from_      = max(0, int(request.args.get("from", 0)))
    size       = min(100, max(1, int(request.args.get("size", 20))))
    date_mode  = request.args.get("date_mode", "")
    date_start = request.args.get("date_start", "")
    date_end   = request.args.get("date_end", "")

    # Tags
    tags_raw = request.args.getlist("tags")
    tags = []
    for t in tags_raw:
        tags.extend([x.strip() for x in t.split(",") if x.strip()])

    where_clauses = []
    query_params = []

    if q:
        q_pattern = f"%{q}%"
        where_clauses.append("(nom_fichier ILIKE %s OR chemin_complet ILIKE %s OR extension ILIKE %s)")
        query_params.extend([q_pattern, q_pattern, q_pattern])

    if source:
        where_clauses.append("nas_origine = %s")
        query_params.append(source)

    if ext:
        where_clauses.append("extension = %s")
        query_params.append(ext.lower().lstrip("."))

    if empty:
        where_clauses.append("est_vide = TRUE")

    if tags:
        where_clauses.append("tags && %s")
        query_params.append(tags)

    if date_mode and (date_start or date_end):
        if date_mode == "after" and date_start:
            where_clauses.append("date_modification >= %s")
            query_params.append(date_start)
        elif date_mode == "before" and date_end:
            where_clauses.append("date_modification <= %s")
            query_params.append(date_end)
        elif date_mode == "between":
            if date_start:
                where_clauses.append("date_modification >= %s")
                query_params.append(date_start)
            if date_end:
                where_clauses.append("date_modification <= %s")
                query_params.append(date_end)

    sort_map = {
        "date_modification": "date_modification",
        "taille": "taille",
        "nom_fichier.keyword": "nom_fichier",
        "nom_fichier": "nom_fichier"
    }
    sort_field = sort_map.get(sort_by, "date_modification")
    sort_order = "DESC" if order.lower() == "desc" else "ASC"

    where_sql = " AND ".join(where_clauses) if where_clauses else "TRUE"

    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM files WHERE {where_sql}", query_params)
            total = cur.fetchone()[0]

            records_query = f"""
                SELECT id, nom_fichier, chemin_complet, taille, extension, date_modification, nas_origine, est_vide, date_indexation, proprietaire, tags
                FROM files
                WHERE {where_sql}
                ORDER BY {sort_field} {sort_order}
                LIMIT %s OFFSET %s
            """
            cur.execute(records_query, query_params + [size, from_])

            results = []
            for row in cur.fetchall():
                results.append({
                    "id": row[0],
                    "nom_fichier": row[1],
                    "chemin_complet": row[2],
                    "taille": row[3],
                    "extension": row[4],
                    "date_modification": row[5].isoformat() if row[5] else None,
                    "nas_origine": row[6],
                    "est_vide": row[7],
                    "date_indexation": row[8].isoformat() if row[8] else None,
                    "proprietaire": row[9],
                    "tags": row[10] or []
                })

        conn.close()
        return jsonify({
            "total": total,
            "results": results,
            "from": from_,
            "size": size
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Statistiques globales
# ──────────────────────────────────────────────
@app.route("/api/stats")
def api_stats():
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), COALESCE(SUM(taille), 0) FROM files")
            total_files, total_size = cur.fetchone()

            cur.execute("SELECT COUNT(*) FROM files WHERE est_vide = TRUE")
            empty_files = cur.fetchone()[0]

            cur.execute("""
                SELECT extension, COUNT(*), COALESCE(SUM(taille), 0)
                FROM files
                GROUP BY extension
                ORDER BY COUNT(*) DESC
                LIMIT 10
            """)
            extensions = [
                {"key": r[0] if r[0] else "sans_extension", "count": r[1], "size": int(r[2])}
                for r in cur.fetchall()
            ]

            cur.execute("""
                SELECT nas_origine, COUNT(*), COALESCE(SUM(taille), 0)
                FROM files
                GROUP BY nas_origine
                ORDER BY COUNT(*) DESC
                LIMIT 20
            """)
            nas_sources = [
                {"key": r[0], "count": r[1], "size": int(r[2])}
                for r in cur.fetchall()
            ]

            cur.execute("""
                SELECT nom_fichier, date_modification, nas_origine
                FROM files
                ORDER BY date_modification DESC
                LIMIT 1
            """)
            latest_row = cur.fetchone()
            latest = None
            if latest_row:
                latest = {
                    "nom_fichier": latest_row[0],
                    "date_modification": latest_row[1].isoformat(),
                    "nas_origine": latest_row[2]
                }

        conn.close()
        return jsonify({
            "total_files": total_files,
            "total_size": int(total_size),
            "empty_files": empty_files,
            "top_extensions": extensions,
            "by_nas": nas_sources,
            "latest_file": latest
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Cache (Scan Incrémental)
# ──────────────────────────────────────────────
@app.route("/api/cache/stats")
def api_cache_stats():
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM files")
            total_cached = cur.fetchone()[0]

            cur.execute("SELECT MAX(last_seen) FROM files")
            last_run_dt = cur.fetchone()[0]
            last_run = last_run_dt.isoformat() if last_run_dt else None

            cur.execute("SELECT nas_origine, COUNT(*), MAX(last_seen) FROM files GROUP BY nas_origine")
            sources = {}
            for row in cur.fetchall():
                sources[row[0]] = {
                    "cached": row[1],
                    "last_seen": row[2].isoformat() if row[2] else None
                }
        conn.close()

        return jsonify({
            "total_cached": total_cached,
            "db_size_bytes": 0,
            "last_run": last_run,
            "sources": sources
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Sources disponibles
# ──────────────────────────────────────────────
@app.route("/api/sources")
def api_sources():
    try:
        conn = get_db_connection()
        # Lire les sources depuis la table nas_sources
        sources_list = db.get_all_sources(conn)
        sources = [src["label"] for src in sources_list]
        conn.close()
        return jsonify({"sources": sources})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Top fichiers les plus lourds
# ──────────────────────────────────────────────
@app.route("/api/heaviest")
def api_heaviest():
    n = min(50, max(1, int(request.args.get("n", 10))))
    source = request.args.get("source", "")

    filter_clauses = []
    query_params = []
    if source:
        filter_clauses.append("nas_origine = %s")
        query_params.append(source)

    where_sql = " AND ".join(filter_clauses) if filter_clauses else "TRUE"

    query = f"""
        SELECT id, nom_fichier, chemin_complet, taille, extension, nas_origine, date_modification, tags
        FROM files
        WHERE {where_sql}
        ORDER BY taille DESC
        LIMIT %s
    """

    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(query, query_params + [n])
            results = []
            for row in cur.fetchall():
                results.append({
                    "id": row[0],
                    "nom_fichier": row[1],
                    "chemin_complet": row[2],
                    "taille": row[3],
                    "extension": row[4],
                    "nas_origine": row[5],
                    "date_modification": row[6].isoformat() if row[6] else None,
                    "tags": row[7] or []
                })
        conn.close()
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Export CSV
# ──────────────────────────────────────────────
def _human_size(n):
    """Convertit des octets en taille lisible."""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ""
    if n >= 1e12: return f"{n/1e12:.2f} To"
    if n >= 1e9:  return f"{n/1e9:.2f} Go"
    if n >= 1e6:  return f"{n/1e6:.1f} Mo"
    if n >= 1e3:  return f"{n/1e3:.0f} Ko"
    return f"{n:.0f} o"


@app.route("/api/export/csv")
def api_export_csv():
    q          = request.args.get("q", "").strip()
    source     = request.args.get("source", "")
    ext        = request.args.get("ext", "")
    empty      = request.args.get("empty", "") == "true"
    sort_by    = request.args.get("sort", "date_modification")
    order      = request.args.get("order", "desc")
    date_mode  = request.args.get("date_mode", "")
    date_start = request.args.get("date_start", "")
    date_end   = request.args.get("date_end", "")

    tags_raw = request.args.getlist("tags")
    tags = []
    for t in tags_raw:
        tags.extend([x.strip() for x in t.split(",") if x.strip()])

    where_clauses = []
    query_params = []

    if q:
        q_pattern = f"%{q}%"
        where_clauses.append("(nom_fichier ILIKE %s OR chemin_complet ILIKE %s OR extension ILIKE %s)")
        query_params.extend([q_pattern, q_pattern, q_pattern])
    if source:
        where_clauses.append("nas_origine = %s")
        query_params.append(source)
    if ext:
        where_clauses.append("extension = %s")
        query_params.append(ext.lower().lstrip("."))
    if empty:
        where_clauses.append("est_vide = TRUE")
    if tags:
        where_clauses.append("tags && %s")
        query_params.append(tags)

    if date_mode and (date_start or date_end):
        if date_mode == "after" and date_start:
            where_clauses.append("date_modification >= %s")
            query_params.append(date_start)
        elif date_mode == "before" and date_end:
            where_clauses.append("date_modification <= %s")
            query_params.append(date_end)
        elif date_mode == "between":
            if date_start:
                where_clauses.append("date_modification >= %s")
                query_params.append(date_start)
            if date_end:
                where_clauses.append("date_modification <= %s")
                query_params.append(date_end)

    sort_map = {
        "date_modification": "date_modification",
        "taille": "taille",
        "nom_fichier.keyword": "nom_fichier",
        "nom_fichier": "nom_fichier"
    }
    sort_field = sort_map.get(sort_by, "date_modification")
    sort_order = "DESC" if order.lower() == "desc" else "ASC"

    where_sql = " AND ".join(where_clauses) if where_clauses else "TRUE"

    query = f"""
        SELECT nom_fichier, chemin_complet, taille, extension, date_modification, date_indexation, nas_origine, proprietaire, tags, est_vide
        FROM files
        WHERE {where_sql}
        ORDER BY {sort_field} {sort_order}
        LIMIT 50000
    """

    try:
        def generate_csv():
            output = io.StringIO()
            writer = csv.writer(output)

            headers = [
                "nom_fichier", "chemin_complet", "taille_octets", "taille_lisible",
                "extension", "date_modification", "date_indexation",
                "nas_origine", "proprietaire", "tags", "est_vide"
            ]
            writer.writerow(headers)
            yield output.getvalue()
            output.truncate(0)
            output.seek(0)

            conn = get_db_connection()
            with conn.cursor(name="csv_stream_cursor") as cur:
                cur.execute(query, query_params)
                while True:
                    rows = cur.fetchmany(1000)
                    if not rows:
                        break
                    output = io.StringIO()
                    writer = csv.writer(output)
                    for r in rows:
                        tags_val = ", ".join(r[8] or [])
                        row = [
                            r[0], r[1], r[2], _human_size(r[2]),
                            r[3],
                            r[4].isoformat() if r[4] else "",
                            r[5].isoformat() if r[5] else "",
                            r[6], r[7], tags_val, r[9]
                        ]
                        writer.writerow(row)
                    yield output.getvalue()
            conn.close()

        filename = f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            stream_with_context(generate_csv()),
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Evolution (snapshots) & Distribution par Âge
# ──────────────────────────────────────────────
@app.route("/api/evolution")
def api_evolution():
    try:
        conn = get_db_connection()
        snapshots = []
        with conn.cursor() as cur:
            cur.execute("SELECT timestamp, data FROM snapshots ORDER BY timestamp ASC")
            for row in cur.fetchall():
                ts, data = row
                if "timestamp" not in data:
                    data["timestamp"] = ts.isoformat()
                snapshots.append(data)
        conn.close()
        return jsonify({"snapshots": snapshots})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/stats/age-distribution")
def api_age_distribution():
    try:
        conn = get_db_connection()
        modifications = []
        creations = []

        with conn.cursor() as cur:
            # Agrégation par mois de modification
            cur.execute("""
                SELECT TO_CHAR(date_modification, 'YYYY-MM') AS month_str, COUNT(*), COALESCE(SUM(taille), 0)
                FROM files
                GROUP BY month_str
                ORDER BY month_str
            """)
            for row in cur.fetchall():
                modifications.append({
                    "date": row[0],
                    "count": row[1],
                    "size": int(row[2])
                })

            # Agrégation par mois de création (repli sur modification si création était NULL)
            cur.execute("""
                SELECT TO_CHAR(COALESCE(date_creation, date_modification), 'YYYY-MM') AS month_str, COUNT(*), COALESCE(SUM(taille), 0)
                FROM files
                GROUP BY month_str
                ORDER BY month_str
            """)
            for row in cur.fetchall():
                creations.append({
                    "date": row[0],
                    "count": row[1],
                    "size": int(row[2])
                })

        conn.close()
        return jsonify({
            "modifications": modifications,
            "creations": creations
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Tags
# ──────────────────────────────────────────────
@app.route("/api/tags", methods=["POST"])
def api_tags_update():
    data = request.get_json(force=True)
    file_id = data.get("file_id")
    tags    = data.get("tags", [])
    if not file_id:
        return jsonify({"error": "file_id requis"}), 400

    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("UPDATE files SET tags = %s WHERE id = %s", (tags, file_id))
            conn.commit()
        conn.close()
        return jsonify({"ok": True, "file_id": file_id, "tags": tags})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/tags/list")
def api_tags_list():
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT unnest(tags) as tag FROM files ORDER BY tag")
            tags = [row[0] for row in cur.fetchall()]
        conn.close()
        return jsonify({"tags": tags})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Scan Interactif & Import CSV
# ──────────────────────────────────────────────
from indexer import DataCataloger
import argparse

# État global du scan en tâche de fond
scan_status = {
    "status": "idle",  # "idle", "running", "success", "error"
    "progress": "Aucun scan en cours",
    "scanned_files": 0,
    "last_run": None,
    "error": None
}
scan_lock = threading.Lock()

def progress_callback(scanned_count, message, finished=False):
    global scan_status
    with scan_lock:
        scan_status["scanned_files"] = scanned_count
        scan_status["progress"] = message
        if finished:
            scan_status["status"] = "success"
            scan_status["last_run"] = datetime.now().isoformat()

def run_scan_in_background(path, label, recreate_index=False):
    global scan_status
    try:
        args = argparse.Namespace(full_rescan=recreate_index, source=label, dry_run=False, recreate_index=recreate_index)

        # Mettre à jour la source dans PostgreSQL au lieu de config.yml
        conn = get_db_connection()
        db.upsert_source(conn, label, path)
        conn.close()

        # Lancer le catalogage avec la source sous forme de dict
        cataloger = DataCataloger(source={"label": label, "path": path}, args=args, progress_callback=progress_callback)
        cataloger.run()

    except Exception as e:
        import traceback
        traceback.print_exc()
        with scan_lock:
            scan_status["status"] = "error"
            scan_status["error"] = str(e)
            scan_status["progress"] = f"Erreur critique : {str(e)}"

@app.route("/api/scan/run", methods=["POST"])
def api_scan_run():
    """
    Lance un scan d'indexation sur un dossier.
    Sécurisé : Détecte les conflits de chemins (identiques, parents, enfants).
    """
    global scan_status
    data = request.get_json(force=True) or {}
    path = data.get("path")
    label = data.get("label")
    recreate_index = data.get("recreate_index", False)

    if not path or not label:
        return jsonify({"error": "Paramètres 'path' et 'label' requis"}), 400

    path = os.path.normpath(path)

    # Vérification des conflits de chemins
    try:
        conn = get_db_connection()
        conflict = db.check_path_conflict(conn, path, label)
        conn.close()
    except Exception as e:
        return jsonify({"error": f"Erreur de base de données : {str(e)}"}), 500

    actual_label = label
    actual_path = path

    if conflict:
        conflict_type = conflict["conflict_type"]
        existing_label = conflict["existing_label"]
        existing_path = conflict["existing_path"]

        if conflict_type == "identical":
            # Même chemin exact : on met à jour la source existante (fusion/merge)
            actual_label = existing_label
            actual_path = existing_path
            app.logger.info(f"Scan fusionné : le chemin {path} correspond exactement à la source existante '{existing_label}'")
        elif conflict_type in ("nested", "parent"):
            # Conflit d'imbrication ou d'englobement : on bloque pour éviter les doublons
            return jsonify({
                "error": conflict["message"],
                "conflict": True,
                "conflict_type": conflict_type,
                "existing_source": {
                    "label": existing_label,
                    "path": existing_path
                }
            }), 409

    with scan_lock:
        if scan_status["status"] == "running":
            return jsonify({"error": "Un scan est déjà en cours d'exécution"}), 409

        scan_status["status"] = "running"
        scan_status["progress"] = f"Initialisation du scan pour {actual_label}..."
        scan_status["scanned_files"] = 0
        scan_status["error"] = None

    t = threading.Thread(target=run_scan_in_background, args=(actual_path, actual_label, recreate_index))
    t.daemon = True
    t.start()

    if conflict and conflict_type == "identical":
        return jsonify({
            "ok": True,
            "message": conflict["message"],
            "conflict": True,
            "conflict_type": "identical",
            "action_taken": "merged_into_existing",
            "merged_label": existing_label
        })

    return jsonify({"ok": True, "message": "Scan démarré en arrière-plan"})

@app.route("/api/scan/status")
def api_scan_status():
    with scan_lock:
        return jsonify(scan_status)

@app.route("/api/import/csv", methods=["POST"])
def api_import_csv():
    if 'file' not in request.files:
        return jsonify({"error": "Fichier CSV requis (clé 'file')"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Fichier CSV vide"}), 400

    try:
        stream = io.StringIO(file.stream.read().decode("utf-8"), newline="")
        reader = csv.DictReader(stream)

        required = {"nom_fichier", "chemin_complet", "taille", "nas_origine"}
        headers = set(reader.fieldnames or [])
        missing = required - headers
        if missing:
            return jsonify({"error": f"Colonnes requises manquantes dans le CSV : {list(missing)}"}), 400

        now = datetime.now()
        insert_list = []
        imported_count = 0
        imported_nas_names = set()

        conn = get_db_connection()
        with conn.cursor() as cur:
            for row in reader:
                nom = row.get("nom_fichier")
                chemin = row.get("chemin_complet")
                taille_str = row.get("taille", "0")
                nas = row.get("nas_origine")
                if nas:
                    imported_nas_names.add(nas)
                ext = row.get("extension", "")
                if not ext and nom:
                    _, ext = os.path.splitext(nom)
                ext = ext.lower().lstrip(".")

                try:
                    taille = int(taille_str)
                except ValueError:
                    taille = 0

                mtime_str = row.get("date_modification")
                mtime_dt = now
                if mtime_str:
                    try:
                        mtime_dt = datetime.fromisoformat(mtime_str)
                    except ValueError:
                        try:
                            mtime_dt = datetime.strptime(mtime_str, "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            pass

                ctime_str = row.get("date_creation")
                ctime_dt = mtime_dt
                if ctime_str:
                    try:
                        ctime_dt = datetime.fromisoformat(ctime_str)
                    except ValueError:
                        try:
                            ctime_dt = datetime.strptime(ctime_str, "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            pass

                owner = row.get("proprietaire", "imported")
                tags_str = row.get("tags", "")
                tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []

                norm_path = os.path.normpath(chemin)
                doc_id = hashlib.md5(norm_path.encode('utf-8', errors='replace')).hexdigest()

                insert_list.append((
                    doc_id, nom, chemin, taille, ext, mtime_dt, ctime_dt, now,
                    owner, nas, taille == 0, tags, now
                ))
                imported_count += 1

                if len(insert_list) >= 1000:
                    query = """
                    INSERT INTO files (id, nom_fichier, chemin_complet, taille, extension, date_modification, date_creation, date_indexation, proprietaire, nas_origine, est_vide, tags, last_seen)
                    VALUES %s
                    ON CONFLICT (id) DO UPDATE SET
                        nom_fichier = EXCLUDED.nom_fichier,
                        chemin_complet = EXCLUDED.chemin_complet,
                        taille = EXCLUDED.taille,
                        extension = EXCLUDED.extension,
                        date_modification = EXCLUDED.date_modification,
                        date_creation = EXCLUDED.date_creation,
                        date_indexation = EXCLUDED.date_indexation,
                        proprietaire = EXCLUDED.proprietaire,
                        est_vide = EXCLUDED.est_vide,
                        tags = EXCLUDED.tags,
                        last_seen = EXCLUDED.last_seen
                    """
                    execute_values(cur, query, insert_list)
                    insert_list.clear()

            if insert_list:
                query = """
                INSERT INTO files (id, nom_fichier, chemin_complet, taille, extension, date_modification, date_creation, date_indexation, proprietaire, nas_origine, est_vide, tags, last_seen)
                VALUES %s
                ON CONFLICT (id) DO UPDATE SET
                    nom_fichier = EXCLUDED.nom_fichier,
                    chemin_complet = EXCLUDED.chemin_complet,
                    taille = EXCLUDED.taille,
                    extension = EXCLUDED.extension,
                    date_modification = EXCLUDED.date_modification,
                    date_creation = EXCLUDED.date_creation,
                    date_indexation = EXCLUDED.date_indexation,
                    proprietaire = EXCLUDED.proprietaire,
                    est_vide = EXCLUDED.est_vide,
                    tags = EXCLUDED.tags,
                    last_seen = EXCLUDED.last_seen
                """
                execute_values(cur, query, insert_list)

            # Enregistrer les sources importées et mettre à jour leurs statistiques
            for nas_name in imported_nas_names:
                cur.execute("SELECT COUNT(*) FROM files WHERE nas_origine = %s", (nas_name,))
                cnt = cur.fetchone()[0]
                cur.execute("""
                    INSERT INTO nas_sources (label, path, last_scan, file_count, updated_at)
                    VALUES (%s, 'Import CSV', NOW(), %s, NOW())
                    ON CONFLICT (label) DO UPDATE SET
                        file_count = EXCLUDED.file_count,
                        updated_at = NOW()
                """, (nas_name, cnt))

            conn.commit()
        conn.close()

        return jsonify({"ok": True, "imported_count": imported_count})

    except Exception as e:
        return jsonify({"error": f"Erreur lors de l'import CSV : {str(e)}"}), 500


# ──────────────────────────────────────────────
# API – Mode Nettoyage (Cleanup Scan)
# ──────────────────────────────────────────────
@app.route("/api/cleanup/scan", methods=["POST"])
def api_cleanup_scan():
    try:
        data = request.get_json(force=True) or {}
        years = int(data.get("years", 2))
        nas = data.get("nas", [])
        if not isinstance(nas, list):
            nas = []
    except Exception:
        years = 2
        nas = []

    cutoff_date = datetime.now() - timedelta(days=years * 365)

    nas_clause = ""
    nas_params = []
    if nas:
        nas_clause = " AND nas_origine = ANY(%s)"
        nas_params = [nas]

    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            # 1. Fichiers vides
            vides_query = f"""
                SELECT chemin_complet, taille, extension, date_modification, nas_origine
                FROM files
                WHERE taille = 0 {nas_clause}
                ORDER BY date_modification DESC
                LIMIT 1000
            """
            cur.execute(vides_query, nas_params)
            vides_files = []
            for row in cur.fetchall():
                vides_files.append({
                    "chemin": row[0],
                    "taille": row[1],
                    "extension": row[2],
                    "date_modification": row[3].isoformat() if row[3] else None,
                    "nas_origine": row[4]
                })

            # 2. Doublons (Regroupement taille + nom de fichier)
            doublons_query = f"""
                WITH dups AS (
                    SELECT nom_fichier, taille
                    FROM files
                    WHERE taille > 0 {nas_clause}
                    GROUP BY nom_fichier, taille
                    HAVING COUNT(*) > 1
                    ORDER BY taille DESC
                    LIMIT 100
                )
                SELECT f.chemin_complet, f.taille, f.extension, f.date_modification, f.nas_origine, f.nom_fichier
                FROM files f
                JOIN dups d ON f.nom_fichier = d.nom_fichier AND f.taille = d.taille
                WHERE 1=1 {nas_clause.replace("nas_origine", "f.nas_origine")}
                ORDER BY f.taille DESC, f.nom_fichier, f.chemin_complet
            """
            cur.execute(doublons_query, nas_params + nas_params)
            
            doublons_groups = {}
            total_dup_files = 0
            total_dup_size = 0
            for row in cur.fetchall():
                chemin, size, ext, mtime, nas_name, name = row
                key = f"{name} ({_human_size(size)})"
                if key not in doublons_groups:
                    doublons_groups[key] = {
                        "key": key,
                        "count": 0,
                        "files": []
                    }
                doublons_groups[key]["count"] += 1
                doublons_groups[key]["files"].append({
                    "chemin": chemin,
                    "taille": size,
                    "extension": ext,
                    "date_modification": mtime.isoformat() if mtime else None,
                    "nas_origine": nas_name
                })
                total_dup_files += 1

            # Espace récupérable = somme des (tailles * (nombre de copies - 1))
            for g in doublons_groups.values():
                if g["count"] > 1:
                    group_size = g["files"][0]["taille"]
                    total_dup_size += group_size * (g["count"] - 1)

            # 3. Extensions parasites
            parasite_exts = ('tmp', 'temp', 'bak', 'log', 'old', 'db', 'ds_store')
            parasites_query = f"""
                SELECT chemin_complet, taille, extension, date_modification, nas_origine
                FROM files
                WHERE LOWER(extension) IN %s {nas_clause}
                ORDER BY taille DESC
                LIMIT 1000
            """
            cur.execute(parasites_query, (parasite_exts,) + tuple(nas_params))
            parasites_files = []
            parasites_size = 0
            for row in cur.fetchall():
                parasites_files.append({
                    "chemin": row[0],
                    "taille": row[1],
                    "extension": row[2],
                    "date_modification": row[3].isoformat() if row[3] else None,
                    "nas_origine": row[4]
                })
                parasites_size += row[1]

            # 4. Fichiers anciens
            anciens_query = f"""
                SELECT chemin_complet, taille, extension, date_modification, nas_origine
                FROM files
                WHERE date_modification < %s {nas_clause}
                ORDER BY date_modification ASC
                LIMIT 1000
            """
            cur.execute(anciens_query, (cutoff_date,) + tuple(nas_params))
            anciens_files = []
            anciens_size = 0
            for row in cur.fetchall():
                anciens_files.append({
                    "chemin": row[0],
                    "taille": row[1],
                    "extension": row[2],
                    "date_modification": row[3].isoformat() if row[3] else None,
                    "nas_origine": row[4]
                })
                anciens_size += row[1]

            # 5. Très petits fichiers (1 à 100 o)
            petits_query = f"""
                SELECT chemin_complet, taille, extension, date_modification, nas_origine
                FROM files
                WHERE taille > 0 AND taille <= 100 {nas_clause}
                ORDER BY taille ASC
                LIMIT 1000
            """
            cur.execute(petits_query, nas_params)
            petits_files = []
            petits_size = 0
            for row in cur.fetchall():
                petits_files.append({
                    "chemin": row[0],
                    "taille": row[1],
                    "extension": row[2],
                    "date_modification": row[3].isoformat() if row[3] else None,
                    "nas_origine": row[4]
                })
                petits_size += row[1]

        conn.close()

        total_candidates = len(vides_files) + total_dup_files + len(parasites_files) + len(anciens_files) + len(petits_files)

        response_data = {
            "summary": {
                "total_candidates": total_candidates
            },
            "categories": {
                "fichiers_vides": {
                    "count": len(vides_files),
                    "total_size_bytes": 0,
                    "files": vides_files
                },
                "doublons": {
                    "count": total_dup_files,
                    "total_size_bytes": total_dup_size,
                    "groups": list(doublons_groups.values())
                },
                "extensions_parasites": {
                    "count": len(parasites_files),
                    "total_size_bytes": parasites_size,
                    "files": parasites_files
                },
                "non_modifies_anciens": {
                    "count": len(anciens_files),
                    "total_size_bytes": anciens_size,
                    "files": anciens_files
                },
                "tres_petits": {
                    "count": len(petits_files),
                    "total_size_bytes": petits_size,
                    "files": petits_files
                }
            }
        }
        return jsonify(response_data)

    except Exception as e:
        return jsonify({"error": f"Erreur d'analyse de nettoyage : {str(e)}"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=False)
