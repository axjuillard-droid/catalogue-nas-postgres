"""
Catalogue NAS — Backend Flask
API légère faisant proxy vers Elasticsearch.
Évite les problèmes CORS et centralise la logique de requête ES.
"""
import os
import io
import csv
import json
import yaml
import subprocess
import hashlib
from datetime import datetime
from pathlib import Path
from flask import Flask, jsonify, request, render_template, abort, Response, stream_with_context, send_from_directory, send_file
from elasticsearch import Elasticsearch, exceptions as es_exceptions
import sys

try:
    from PIL import Image
    import pdf2image
    THUMBNAIL_LIBS_AVAILABLE = True
except ImportError:
    THUMBNAIL_LIBS_AVAILABLE = False


# ──────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────
# Répertoire racine du projet (parent du dossier app/)
PROJECT_ROOT = Path(__file__).parent.parent
# Chemin absolu vers config.yml — fonctionne quel que soit le CWD de lancement
CONFIG_PATH = os.environ.get("CONFIG_PATH", str(PROJECT_ROOT / "config.yml"))

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

app = Flask(__name__)

def get_es():
    es_url = os.environ.get("ES_URL")
    if not es_url:
        es_url = load_config()["elasticsearch"]["url"]
    return Elasticsearch(es_url, request_timeout=15)

def get_index():
    idx = os.environ.get("ES_INDEX")
    if not idx:
        idx = load_config()["elasticsearch"]["index_name"]
    return idx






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
    # Tags : accepte ?tags=a&tags=b ou ?tags=a,b
    tags_raw = request.args.getlist("tags")
    tags = []
    for t in tags_raw:
        tags.extend([x.strip() for x in t.split(",") if x.strip()])

    must_clauses = []
    if q:
        must_clauses.append({
            "multi_match": {
                "query": q,
                "fields": ["nom_fichier^3", "chemin_complet", "chemin_complet.hierarchy", "extension"],
                "type": "best_fields",
                "fuzziness": "AUTO"
            }
        })
    else:
        must_clauses.append({"match_all": {}})

    filter_clauses = []
    if source:
        filter_clauses.append({"term": {"nas_origine": source}})
    if ext:
        filter_clauses.append({"term": {"extension": ext.lower().lstrip(".")}})
    if empty:
        filter_clauses.append({"term": {"est_vide": True}})
    if tags:
        filter_clauses.append({"terms": {"tags": tags}})

    if date_mode and (date_start or date_end):
        range_query = {}
        if date_mode == "after" and date_start:
            range_query["gte"] = date_start
        elif date_mode == "before" and date_end:
            range_query["lte"] = date_end
        elif date_mode == "between":
            if date_start:
                range_query["gte"] = date_start
            if date_end:
                range_query["lte"] = date_end
        
        if range_query:
            filter_clauses.append({"range": {"date_modification": range_query}})

    es_query = {
        "track_total_hits": True,
        "query": {
            "bool": {
                "must": must_clauses,
                "filter": filter_clauses
            }
        },
        "sort": [{sort_by: {"order": order}}],
        "from": from_,
        "size": size,
        "_source": [
            "nom_fichier", "chemin_complet", "taille",
            "extension", "date_modification", "nas_origine", "est_vide",
            "date_indexation", "proprietaire", "tags"
        ]
    }

    try:
        es = get_es()
        resp = es.search(index=get_index(), body=es_query)
        hits = resp["hits"]
        results = [
            {"id": h["_id"], **h["_source"]}
            for h in hits["hits"]
        ]
        return jsonify({
            "total": hits["total"]["value"],
            "results": results,
            "from": from_,
            "size": size
        })
    except es_exceptions.ConnectionError:
        return jsonify({"error": "Impossible de contacter Elasticsearch. Est-il bien démarré ?"}), 503
    except es_exceptions.NotFoundError:
        return jsonify({"error": "Index introuvable. Avez-vous lancé indexer.py ?"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Statistiques globales
# ──────────────────────────────────────────────
@app.route("/api/stats")
def api_stats():
    agg_query = {
        "size": 0,
        "track_total_hits": True,
        "aggs": {
            "total_size": {"sum": {"field": "taille"}},
            "empty_files": {"filter": {"term": {"est_vide": True}}},
            "by_extension": {
                "terms": {"field": "extension", "size": 10},
                "aggs": {"total_size": {"sum": {"field": "taille"}}}
            },
            "by_nas": {
                "terms": {"field": "nas_origine", "size": 20},
                "aggs": {"total_size": {"sum": {"field": "taille"}}}
            },
            "latest_file": {
                "top_hits": {
                    "size": 1,
                    "sort": [{"date_modification": {"order": "desc"}}],
                    "_source": ["nom_fichier", "date_modification", "nas_origine"]
                }
            }
        }
    }

    try:
        es = get_es()
        idx = get_index()
        total_docs = es.count(index=idx)["count"]
        resp = es.search(index=idx, body=agg_query)
        aggs = resp["aggregations"]

        extensions = [
            {"key": b["key"], "count": b["doc_count"], "size": b["total_size"]["value"]}
            for b in aggs["by_extension"]["buckets"]
        ]
        nas_sources = [
            {"key": b["key"], "count": b["doc_count"], "size": b["total_size"]["value"]}
            for b in aggs["by_nas"]["buckets"]
        ]
        latest = None
        hits = aggs["latest_file"]["hits"]["hits"]
        if hits:
            latest = hits[0]["_source"]

        return jsonify({
            "total_files": total_docs,
            "total_size": aggs["total_size"]["value"],
            "empty_files": aggs["empty_files"]["doc_count"],
            "top_extensions": extensions,
            "by_nas": nas_sources,
            "latest_file": latest
        })
    except es_exceptions.ConnectionError:
        return jsonify({"error": "Elasticsearch inaccessible"}), 503
    except es_exceptions.NotFoundError:
        return jsonify({"error": "Index introuvable"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Cache (Scan Incrémental)
# ──────────────────────────────────────────────
@app.route("/api/cache/stats")
def api_cache_stats():
    import sqlite3
    config = load_config()
    cache_path = config.get("incremental", {}).get("cache_path", "reports/scan_cache.db")
    db_file = PROJECT_ROOT / cache_path
    
    if not db_file.exists():
        return jsonify({"total_cached": 0, "db_size_bytes": 0, "last_run": None, "sources": {}})
        
    try:
        conn = sqlite3.connect(str(db_file), timeout=5.0)
        cur = conn.cursor()
        
        cur.execute("SELECT COUNT(*) FROM file_cache")
        total_cached = cur.fetchone()[0]
        
        cur.execute("SELECT MAX(last_seen) FROM file_cache")
        last_run = cur.fetchone()[0]
        
        cur.execute("SELECT source_label, COUNT(*), MAX(last_seen) FROM file_cache GROUP BY source_label")
        sources_data = cur.fetchall()
        
        sources = {}
        for row in sources_data:
            sources[row[0]] = {"cached": row[1], "last_seen": row[2]}
            
        conn.close()
        
        return jsonify({
            "total_cached": total_cached,
            "db_size_bytes": db_file.stat().st_size,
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
        es = get_es()
        resp = es.search(
            index=get_index(),
            body={
                "size": 0,
                "aggs": {"sources": {"terms": {"field": "nas_origine", "size": 50}}}
            }
        )
        sources = [b["key"] for b in resp["aggregations"]["sources"]["buckets"]]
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
    if source:
        filter_clauses.append({"term": {"nas_origine": source}})

    query = {
        "query": {"bool": {"filter": filter_clauses}} if filter_clauses else {"match_all": {}},
        "sort": [{"taille": {"order": "desc"}}],
        "size": n,
        "_source": [
            "nom_fichier", "chemin_complet", "taille", "extension",
            "nas_origine", "date_modification", "tags"
        ]
    }

    try:
        es = get_es()
        resp = es.search(index=get_index(), body=query)
        results = [{"id": h["_id"], **h["_source"]} for h in resp["hits"]["hits"]]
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
    """
    Export CSV de tous les fichiers correspondant aux filtres (jusqu'à 50 000).
    Mêmes paramètres que /api/search mais sans pagination.
    Paramètre supplémentaire : categorie (pour l'export nettoyage)
    """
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
    # Pour l'onglet Nettoyage — liste de chemins spécifiques
    paths_json = request.args.get("paths", "")
    include_category = request.args.get("include_category", "false") == "true"

    must_clauses = [{"multi_match": {"query": q, "fields": ["nom_fichier^3", "chemin_complet", "chemin_complet.hierarchy"], "fuzziness": "AUTO"}}] if q else [{"match_all": {}}]
    filter_clauses = []
    if source:
        filter_clauses.append({"term": {"nas_origine": source}})
    if ext:
        filter_clauses.append({"term": {"extension": ext.lower().lstrip(".")}})
    if empty:
        filter_clauses.append({"term": {"est_vide": True}})
    if tags:
        filter_clauses.append({"terms": {"tags": tags}})

    if date_mode and (date_start or date_end):
        range_query = {}
        if date_mode == "after" and date_start:
            range_query["gte"] = date_start
        elif date_mode == "before" and date_end:
            range_query["lte"] = date_end
        elif date_mode == "between":
            if date_start:
                range_query["gte"] = date_start
            if date_end:
                range_query["lte"] = date_end
        
        if range_query:
            filter_clauses.append({"range": {"date_modification": range_query}})

    base_query = {
        "query": {"bool": {"must": must_clauses, "filter": filter_clauses}},
        "sort": [{sort_by: {"order": order}}],
        "_source": [
            "nom_fichier", "chemin_complet", "taille", "extension",
            "date_modification", "date_indexation", "nas_origine",
            "proprietaire", "tags", "est_vide"
        ]
    }

    try:
        es = get_es()
        idx = get_index()

        def generate_csv():
            output = io.StringIO()
            writer = csv.writer(output)

            # En-tête
            headers = [
                "nom_fichier", "chemin_complet", "taille_octets", "taille_lisible",
                "extension", "date_modification", "date_indexation",
                "nas_origine", "proprietaire", "tags", "est_vide"
            ]
            if include_category:
                headers.append("categorie_detection")
            writer.writerow(headers)
            yield output.getvalue()
            output.truncate(0)
            output.seek(0)

            # Pagination via search_after
            search_after = None
            count = 0
            MAX = 50000
            while count < MAX:
                body = {**base_query, "size": min(1000, MAX - count)}
                if search_after:
                    body["search_after"] = search_after
                resp = es.search(index=idx, body=body)
                hits = resp["hits"]["hits"]
                if not hits:
                    break
                for h in hits:
                    s = h.get("_source", {})
                    tags_val = ", ".join(s.get("tags") or [])
                    row = [
                        s.get("nom_fichier", ""),
                        s.get("chemin_complet", ""),
                        s.get("taille", 0),
                        _human_size(s.get("taille", 0)),
                        s.get("extension", ""),
                        s.get("date_modification", ""),
                        s.get("date_indexation", ""),
                        s.get("nas_origine", ""),
                        s.get("proprietaire", ""),
                        tags_val,
                        s.get("est_vide", False)
                    ]
                    if include_category:
                        row.append("")  # Catégorie vide par défaut
                    writer.writerow(row)
                    count += 1
                yield output.getvalue()
                output.truncate(0)
                output.seek(0)
                search_after = hits[-1]["sort"] if hits[-1].get("sort") else None
                if not search_after or len(hits) < 1000:
                    break

        filename = f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            stream_with_context(generate_csv()),
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Evolution (snapshots)
# ──────────────────────────────────────────────
@app.route("/api/evolution")
def api_evolution():
    """Retourne tous les snapshots triés par timestamp."""
    snap_dir = PROJECT_ROOT / "reports" / "snapshots"
    if not snap_dir.exists():
        return jsonify({"snapshots": []})

    snapshots = []
    for f in sorted(snap_dir.glob("snapshot_*.json")):
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                data["_filename"] = f.name
                snapshots.append(data)
        except Exception:
            continue

    # Tri par timestamp
    snapshots.sort(key=lambda x: x.get("timestamp", ""))
    return jsonify({"snapshots": snapshots})


# ──────────────────────────────────────────────
# API – Tags
# ──────────────────────────────────────────────
@app.route("/api/tags", methods=["POST"])
def api_tags_update():
    """Met à jour les tags d'un document ES."""
    data = request.get_json(force=True)
    file_id = data.get("file_id")
    tags    = data.get("tags", [])
    if not file_id:
        return jsonify({"error": "file_id requis"}), 400

    try:
        es = get_es()
        es.update(index=get_index(), id=file_id, body={"doc": {"tags": tags}})
        return jsonify({"ok": True, "file_id": file_id, "tags": tags})
    except es_exceptions.NotFoundError:
        return jsonify({"error": "Document introuvable"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/tags/list")
def api_tags_list():
    """Retourne tous les tags distincts présents dans l'index."""
    try:
        es = get_es()
        resp = es.search(index=get_index(), body={
            "size": 0,
            "aggs": {"all_tags": {"terms": {"field": "tags", "size": 200}}}
        })
        tags = [b["key"] for b in resp["aggregations"]["all_tags"]["buckets"]]
        return jsonify({"tags": tags})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ──────────────────────────────────────────────
# API – Cleanup
# ──────────────────────────────────────────────
def _get_script_path(script_name: str) -> str:
    """Retourne le chemin absolu d'un script Python à la racine du projet."""
    return str(PROJECT_ROOT / script_name)


@app.route("/api/cleanup/scan", methods=["POST"])
def api_cleanup_scan():
    """Lance cleaner.py en subprocess et retourne le rapport JSON."""
    config_path = CONFIG_PATH
    args_data = request.get_json(force=True) or {}
    years = str(args_data.get("years", 3))

    try:
        result = subprocess.run(
            ["python", _get_script_path("cleaner.py"),
             "--config", config_path, "--years", years],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(PROJECT_ROOT)
        )

        if result.returncode != 0:
            return jsonify({
                "error": "cleaner.py a échoué",
                "stderr": result.stderr[-2000:]
            }), 500

        # La dernière ligne stdout est le chemin du rapport
        lines = [l for l in result.stdout.strip().splitlines() if l.strip()]
        if not lines:
            return jsonify({"error": "Aucun rapport généré"}), 500

        report_path = Path(lines[-1].strip())
        if not report_path.exists():
            return jsonify({"error": f"Fichier rapport introuvable : {report_path}"}), 500

        with open(report_path, "r", encoding="utf-8") as f:
            report = json.load(f)

        report["_report_file"] = report_path.name
        return jsonify(report)

    except subprocess.TimeoutExpired:
        return jsonify({"error": "Le scan a dépassé le délai de 120 secondes"}), 504
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/cleanup/delete", methods=["POST"])
def api_cleanup_delete():
    """
    Supprime les fichiers sélectionnés.
    Body JSON : { "paths": ["chemin1", "chemin2", ...] }
    Après suppression physique, retire aussi les entrées :
      - de l'index Elasticsearch
      - du cache SQLite incrémental (reports/scan_cache.db)
    """
    import sqlite3 as _sqlite3
    data = request.get_json(force=True)
    paths = data.get("paths", [])
    if not paths:
        return jsonify({"error": "Liste de chemins vide"}), 400

    deleted = []
    errors  = []
    total_size_freed = 0

    for path_str in paths:
        p = Path(path_str)
        try:
            size = p.stat().st_size if p.exists() else 0
            p.unlink()
            deleted.append(path_str)
            total_size_freed += size
        except Exception as e:
            errors.append({"path": path_str, "error": str(e)})

    if deleted:
        doc_ids = [
            hashlib.md5(os.path.normpath(p).encode("utf-8", errors="replace")).hexdigest()
            for p in deleted
        ]

        # Bulk-delete ES des documents correspondants
        try:
            es = get_es()
            idx = get_index()
            bulk_body = [
                {"delete": {"_index": idx, "_id": doc_id}}
                for doc_id in doc_ids
            ]
            es.bulk(body=bulk_body)
        except Exception as e:
            errors.append({"path": "_elasticsearch_bulk_delete", "error": str(e)})

        # Suppression du cache SQLite incrémental
        try:
            config = load_config()
            cache_path = config.get("incremental", {}).get("cache_path", "reports/scan_cache.db")
            db_file = PROJECT_ROOT / cache_path
            if db_file.exists():
                conn = _sqlite3.connect(str(db_file), timeout=10.0)
                conn.executemany(
                    "DELETE FROM file_cache WHERE path_hash = ?",
                    [(doc_id,) for doc_id in doc_ids]
                )
                conn.commit()
                conn.close()
        except Exception as e:
            errors.append({"path": "_sqlite_cache_delete", "error": str(e)})

    return jsonify({
        "deleted_count": len(deleted),
        "total_size_freed_bytes": total_size_freed,
        "total_size_freed_human": _human_size(total_size_freed),
        "errors": errors
    })


# Routes /api/alerts supprimées (fonctionnalité retirée)


# ──────────────────────────────────────────────
# API – Vignettes (Thumbnails)
# ──────────────────────────────────────────────
SUPPORTED_EXTENSIONS = {
    'images': {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff'},
    'pdfs': {'.pdf'},
    'videos': {'.mp4', '.avi', '.mkv', '.mov', '.wmv'}
}
THUMBNAIL_SIZE = (200, 200)

@app.route("/api/thumbnail")
def api_thumbnail():
    if not THUMBNAIL_LIBS_AVAILABLE:
        return jsonify({"error": "Bibliothèques de vignettes non installées"}), 501
    
    path_str = request.args.get("path")
    if not path_str:
        return jsonify({"error": "Paramètre 'path' manquant"}), 400
    
    config = load_config()
    thumb_cfg = config.get("thumbnails", {})
    if not thumb_cfg.get("enabled", True):
        return jsonify({"error": "Service de vignettes désactivé"}), 503

    p = Path(path_str)
    ext = p.suffix.lower()
    
    # Sécurité : Vérifier l'extension
    is_supported = False
    for cat in SUPPORTED_EXTENSIONS.values():
        if ext in cat:
            is_supported = True
            break
    if not is_supported:
        return jsonify({"error": f"Extension non supportée : {ext}"}), 400

    # Sécurité : Vérifier l'existence physique et la taille
    if not p.exists():
        return jsonify({"error": "Fichier introuvable sur le disque"}), 404
        
    max_size_mb = thumb_cfg.get("max_file_size_mb", 500)
    if p.stat().st_size > max_size_mb * 1024 * 1024:
        return jsonify({"error": f"Fichier trop volumineux (> {max_size_mb} Mo)"}), 413

    # Sécurité : Anti path-traversal / Vérification ES
    try:
        es = get_es()
        doc_id = hashlib.md5(os.path.normpath(path_str).encode("utf-8", errors="replace")).hexdigest()
        if not es.exists(index=get_index(), id=doc_id):
            return jsonify({"error": "Accès refusé : fichier non indexé"}), 403
    except Exception as e:
        return jsonify({"error": f"Erreur validation ES : {str(e)}"}), 500

    # Gestion du cache
    cache_dir = PROJECT_ROOT / thumb_cfg.get("cache_dir", "reports/thumbnails")
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_key = hashlib.md5(path_str.encode()).hexdigest() + ".jpg"
    cache_path = cache_dir / cache_key

    if cache_path.exists():
        return send_file(str(cache_path), mimetype='image/jpeg')

    # Génération
    try:
        success = False
        if ext in SUPPORTED_EXTENSIONS['images']:
            with Image.open(path_str) as img:
                img.thumbnail(THUMBNAIL_SIZE)
                # Conversion en RGB pour le JPEG (cas des PNG/GIF avec transparence)
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                img.save(str(cache_path), "JPEG", quality=85)
                success = True
        
        elif ext in SUPPORTED_EXTENSIONS['pdfs']:
            dpi = thumb_cfg.get("pdf_dpi", 72)
            pages = pdf2image.convert_from_path(path_str, first_page=1, last_page=1, dpi=dpi)
            if pages:
                pages[0].thumbnail(THUMBNAIL_SIZE)
                pages[0].save(str(cache_path), "JPEG")
                success = True
                
        elif ext in SUPPORTED_EXTENSIONS['videos']:
            ss = thumb_cfg.get("video_frame_second", 5)
            # ffmpeg -i path -ss 5 -vframes 1 -vf scale=200:200 cache_path
            cmd = [
                "ffmpeg", "-y", "-i", path_str, 
                "-ss", str(ss), "-vframes", "1", 
                "-vf", f"scale={THUMBNAIL_SIZE[0]}:{THUMBNAIL_SIZE[1]}:force_original_aspect_ratio=decrease",
                str(cache_path)
            ]
            # On cherche ffmpeg dans le PATH
            result = subprocess.run(cmd, capture_output=True, timeout=15)
            if result.returncode == 0:
                success = True

        if success:
            return send_file(str(cache_path), mimetype='image/jpeg')
        else:
            return jsonify({"error": "Échec de la génération"}), 500

    except Exception as e:
        return jsonify({"error": f"Erreur génération : {str(e)}"}), 500


@app.route("/api/thumbnail/cache", methods=["DELETE"])
def api_thumbnail_cache_purge():
    config = load_config()
    cache_dir = PROJECT_ROOT / config.get("thumbnails", {}).get("cache_dir", "reports/thumbnails")
    if not cache_dir.exists():
        return jsonify({"count": 0})
    
    count = 0
    for f in cache_dir.glob("*.jpg"):
        try:
            f.unlink()
            count += 1
        except:
            continue
    return jsonify({"count": count})








# Route /api/config/alerts supprimée (fonctionnalité retirée)


# ──────────────────────────────────────────────
# Entrée
# ──────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
