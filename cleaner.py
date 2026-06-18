"""
cleaner.py
----------
Script de détection de fichiers inutiles — MODE DRY-RUN (aucune suppression).
Génère un rapport JSON structuré par catégorie dans reports/cleanup_YYYYMMDD_HHMMSS.json.

Catégories détectées :
  1. fichiers_vides        : taille = 0 octet
  2. doublons              : même nom + même taille, chemins différents
  3. extensions_parasites  : .tmp, .log, .bak, .old, .temp, ~$*, .DS_Store, Thumbs.db, desktop.ini, .lnk
  4. non_modifies_anciens  : date_modification < now - N ans (défaut: 3)
  5. tres_petits           : 0 < taille < 1024 et extension hors whitelist

Usage:
    python cleaner.py
    python cleaner.py --years 5 --config path/to/config.yml
"""
import sys
import json
import yaml
import logging
import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from elasticsearch import Elasticsearch, exceptions as es_exceptions

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("CLEANER")

# Extensions parasites
JUNK_EXTENSIONS = {"tmp", "log", "bak", "old", "temp", "lnk"}
JUNK_FILENAMES  = {"Thumbs.db", "desktop.ini", ".DS_Store"}

# Whitelist pour la détection "très petits"
SMALL_FILE_WHITELIST = {
    "pdf", "docx", "xlsx", "py", "js", "html", "css", "md", "txt",
    "json", "yaml", "yml", "xml", "jpg", "png", "mp4", "mp3", "zip"
}

# Nombre max de fichiers à retourner par catégorie (pour éviter des rapports géants)
MAX_FILES_PER_CATEGORY = 5000


def _file_entry(hit) -> dict:
    """Convertit un hit ES en entrée de rapport."""
    src = hit.get("_source", {})
    return {
        "id": hit["_id"],
        "chemin": src.get("chemin_complet", ""),
        "taille": src.get("taille", 0),
        "extension": src.get("extension", ""),
        "date_modification": src.get("date_modification", ""),
        "nas_origine": src.get("nas_origine", "")
    }


def detect_fichiers_vides(es, index: str) -> dict:
    """Catégorie 1 : fichiers vides (taille = 0)."""
    logger.info("Détection : fichiers vides...")
    resp = es.search(index=index, body={
        "size": MAX_FILES_PER_CATEGORY,
        "query": {"term": {"est_vide": True}},
        "_source": ["chemin_complet", "taille", "extension", "date_modification", "nas_origine"]
    })
    hits = resp["hits"]["hits"]
    files = [_file_entry(h) for h in hits]
    total_size = sum(f["taille"] for f in files)
    total_count = resp["hits"]["total"]["value"]
    logger.info(f"  → {total_count} fichiers vides trouvés")
    return {"count": total_count, "total_size_bytes": total_size, "files": files}


def detect_doublons(es, index: str) -> dict:
    """
    Catégorie 2 : doublons par nom_fichier + taille.
    Utilise une agrégation composite pour paginer les buckets > 1 doc.
    """
    logger.info("Détection : doublons (nom + taille)...")
    groups = []
    total_count = 0
    total_size = 0
    after = None

    while True:
        agg_body = {
            "size": 0,
            "aggs": {
                "dup_groups": {
                    "composite": {
                        "size": 500,
                        "sources": [
                            {"nom": {"terms": {"field": "nom_fichier.keyword"}}},
                            {"taille": {"terms": {"field": "taille"}}}
                        ]
                    },
                    "aggs": {
                        "top_files": {
                            "top_hits": {
                                "size": 10,
                                "_source": ["chemin_complet", "taille", "extension", "date_modification", "nas_origine"]
                            }
                        },
                        "min_bucket_filter": {
                            "bucket_selector": {
                                "buckets_path": {"count": "_count"},
                                "script": "params.count > 1"
                            }
                        }
                    }
                }
            }
        }
        if after:
            agg_body["aggs"]["dup_groups"]["composite"]["after"] = after

        resp = es.search(index=index, body=agg_body)
        buckets = resp["aggregations"]["dup_groups"]["buckets"]

        if not buckets:
            break

        for b in buckets:
            files = [_file_entry(h) for h in b["top_files"]["hits"]["hits"]]
            size_per_file = b["key"]["taille"]
            # Taille récupérable = taille * (nb doublons - 1) car on garde 1 exemplaire
            recoverable = size_per_file * (b["doc_count"] - 1)
            total_size += recoverable
            total_count += b["doc_count"] - 1
            key = f"{b['key']['nom']} ({size_per_file} o)"
            groups.append({"key": key, "count": b["doc_count"], "files": files})

        after_key = resp["aggregations"]["dup_groups"].get("after_key")
        if not after_key or len(buckets) < 500:
            break
        after = after_key

    logger.info(f"  → {len(groups)} groupes de doublons, {total_count} fichiers excédentaires")
    return {"count": total_count, "total_size_bytes": total_size, "groups": groups}


def detect_extensions_parasites(es, index: str) -> dict:
    """Catégorie 3 : extensions parasites + noms de fichiers connus."""
    logger.info("Détection : extensions parasites...")
    query = {
        "bool": {
            "should": [
                {"terms": {"extension": list(JUNK_EXTENSIONS)}},
                {"terms": {"nom_fichier.keyword": list(JUNK_FILENAMES)}},
                {"wildcard": {"nom_fichier.keyword": {"value": "~$*"}}}
            ],
            "minimum_should_match": 1
        }
    }
    resp = es.search(index=index, body={
        "size": MAX_FILES_PER_CATEGORY,
        "query": query,
        "_source": ["chemin_complet", "taille", "extension", "date_modification", "nas_origine"]
    })
    hits = resp["hits"]["hits"]
    files = [_file_entry(h) for h in hits]
    total_size = sum(f["taille"] for f in files)
    total_count = resp["hits"]["total"]["value"]
    logger.info(f"  → {total_count} fichiers parasites trouvés")
    return {"count": total_count, "total_size_bytes": total_size, "files": files}


def detect_non_modifies_anciens(es, index: str, years: int) -> dict:
    """Catégorie 4 : fichiers non modifiés depuis plus de N ans."""
    logger.info(f"Détection : fichiers non modifiés depuis > {years} an(s)...")
    cutoff = f"now-{years}y/d"
    resp = es.search(index=index, body={
        "size": MAX_FILES_PER_CATEGORY,
        "query": {
            "range": {
                "date_modification": {"lt": cutoff}
            }
        },
        "_source": ["chemin_complet", "taille", "extension", "date_modification", "nas_origine"]
    })
    hits = resp["hits"]["hits"]
    files = [_file_entry(h) for h in hits]
    total_size = sum(f["taille"] for f in files)
    total_count = resp["hits"]["total"]["value"]
    logger.info(f"  → {total_count} fichiers anciens trouvés (> {years} ans sans modification)")
    return {"count": total_count, "total_size_bytes": total_size, "files": files}


def detect_tres_petits(es, index: str) -> dict:
    """Catégorie 5 : fichiers > 0 et < 1024 octets hors whitelist d'extensions utiles."""
    logger.info("Détection : fichiers très petits hors extensions utiles...")
    query = {
        "bool": {
            "must": [
                {"range": {"taille": {"gt": 0, "lt": 1024}}}
            ],
            "must_not": [
                {"terms": {"extension": list(SMALL_FILE_WHITELIST)}}
            ]
        }
    }
    resp = es.search(index=index, body={
        "size": MAX_FILES_PER_CATEGORY,
        "query": query,
        "_source": ["chemin_complet", "taille", "extension", "date_modification", "nas_origine"]
    })
    hits = resp["hits"]["hits"]
    files = [_file_entry(h) for h in hits]
    total_size = sum(f["taille"] for f in files)
    total_count = resp["hits"]["total"]["value"]
    logger.info(f"  → {total_count} fichiers très petits trouvés")
    return {"count": total_count, "total_size_bytes": total_size, "files": files}


def main():
    parser = argparse.ArgumentParser(description="Détection de fichiers inutiles (dry-run)")
    parser.add_argument("--config", default="config.yml", help="Chemin vers config.yml")
    parser.add_argument("--years", type=int, default=3,
                        help="Seuil pour 'non modifiés anciens' en années (défaut: 3)")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        logger.error(f"Fichier de config introuvable : {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    import os
    es_url = os.environ.get("ES_URL", config["elasticsearch"]["url"])
    index_name = config["elasticsearch"]["index_name"]

    logger.info(f"Connexion à Elasticsearch : {es_url}")
    try:
        es = Elasticsearch(es_url, request_timeout=30)
        if not es.ping():
            raise ConnectionError("ES ne répond pas")
    except Exception as e:
        logger.error(f"Impossible de contacter Elasticsearch : {e}")
        sys.exit(1)

    if not es.indices.exists(index=index_name):
        logger.error(f"Index '{index_name}' introuvable. Lancez indexer.py d'abord.")
        sys.exit(1)

    # ── Détections ──
    vides          = detect_fichiers_vides(es, index_name)
    doublons       = detect_doublons(es, index_name)
    parasites      = detect_extensions_parasites(es, index_name)
    anciens        = detect_non_modifies_anciens(es, index_name, args.years)
    tres_petits    = detect_tres_petits(es, index_name)

    # ── Rapport ──
    total_candidates = (
        vides["count"] + doublons["count"] +
        parasites["count"] + anciens["count"] + tres_petits["count"]
    )
    total_recoverable = (
        vides["total_size_bytes"] + doublons["total_size_bytes"] +
        parasites["total_size_bytes"] + anciens["total_size_bytes"] +
        tres_petits["total_size_bytes"]
    )

    report = {
        "generated_at": datetime.now().isoformat(),
        "years_threshold": args.years,
        "categories": {
            "fichiers_vides":       vides,
            "doublons":             doublons,
            "extensions_parasites": parasites,
            "non_modifies_anciens": anciens,
            "tres_petits":          tres_petits
        },
        "summary": {
            "total_candidates": total_candidates,
            "total_recoverable_bytes": total_recoverable
        }
    }

    # Sauvegarder le rapport
    script_dir = Path(__file__).parent
    report_dir = script_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    filename = report_dir / f"cleanup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    logger.info(f"✓ Rapport sauvegardé : {filename}")
    logger.info(
        f"✓ Résumé : {total_candidates} candidats à la suppression, "
        f"{total_recoverable / (1024**2):.1f} Mo récupérables"
    )

    # Retourner le chemin du rapport sur stdout (pour que Flask le lise facilement)
    print(str(filename))
    return report


if __name__ == "__main__":
    main()
