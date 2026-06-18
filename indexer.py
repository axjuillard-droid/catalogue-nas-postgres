import os
import sys
import json
import yaml
import hashlib
import logging
import sqlite3
import argparse
import time
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from elasticsearch import Elasticsearch, helpers

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("NAS_CATALOG")

def get_file_owner(full_path: str, stats) -> str:
    """
    Récupère le propriétaire du fichier de manière cross-platform.
    """
    if sys.platform == "win32":
        try:
            import win32security
            sd = win32security.GetFileSecurity(
                full_path, win32security.OWNER_SECURITY_INFORMATION
            )
            owner_sid = sd.GetSecurityDescriptorOwner()
            name, domain, _ = win32security.LookupAccountSid(None, owner_sid)
            return f"{domain}\\{name}"
        except Exception:
            return "unknown"
    else:
        try:
            import pwd
            return pwd.getpwuid(stats.st_uid).pw_name
        except Exception:
            return str(stats.st_uid)

class DataCataloger:
    def __init__(self, config_path="config.yml", args=None):
        self.args = args or argparse.Namespace(full_rescan=False, source=None, dry_run=False, recreate_index=False)
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = yaml.safe_load(f)

        self.validate_sources()

        es_cfg = self.config['elasticsearch']
        self.es = Elasticsearch(
            es_cfg['url'],
            max_retries=10,
            retry_on_timeout=True,
            request_timeout=30
        )
        self.index_name = es_cfg['index_name']
        self.chunk_size = es_cfg.get('chunk_size', 2000)
        self.options = self.config.get('options', {})
        self.scan_threads = self.options.get('scan_threads', 1)
        
        self.incremental_cfg = self.config.get('incremental', {
            'enabled': True,
            'cache_path': "reports/scan_cache.db",
            'cleanup_deleted': True
        })
        self.use_cache = self.incremental_cfg.get('enabled', True) and not self.args.full_rescan
        self.cleanup_deleted = self.incremental_cfg.get('cleanup_deleted', True) and not self.args.dry_run

        if self.use_cache or self.cleanup_deleted:
            self._init_cache()

    def validate_sources(self):
        sources = self.config.get('nas_sources', [])
        if not sources:
            return

        labels = []
        paths = []

        for src in sources:
            label = src.get('label')
            path = src.get('path')

            if not label or not path:
                raise ValueError("Chaque source doit avoir un 'label' et un 'path' définis.")

            # Normaliser le chemin
            norm_path = os.path.abspath(os.path.normpath(path))

            # 1. Vérifier les doublons de labels
            if label in labels:
                raise ValueError(
                    f"Erreur de configuration : Le label '{label}' est configuré plusieurs fois. "
                    f"Chaque source doit posséder un label unique pour éviter les conflits de nettoyage du cache."
                )
            labels.append(label)

            # 2. Vérifier les doublons de chemins
            if norm_path in paths:
                raise ValueError(
                    f"Erreur de configuration : Le chemin '{path}' (résolu en '{norm_path}') "
                    f"est configuré plusieurs fois dans nas_sources."
                )
            paths.append(norm_path)

        # 3. Vérifier les chemins imbriqués / inclus
        for i, path1 in enumerate(paths):
            p1 = Path(path1)
            for j, path2 in enumerate(paths):
                if i == j:
                    continue
                p2 = Path(path2)
                is_nested = False
                try:
                    # Si p2 est un sous-dossier de p1, p2.relative_to(p1) réussira
                    p2.relative_to(p1)
                    is_nested = True
                except ValueError:
                    # Les chemins ne sont pas imbriqués dans ce sens
                    pass
                
                if is_nested:
                    raise ValueError(
                        f"Erreur de configuration : Le chemin '{sources[j]['path']}' est un sous-dossier de "
                        f"'{sources[i]['path']}'. L'imbrication de sources n'est pas autorisée pour éviter les conflits d'indexation."
                    )

    def _init_cache(self):
        script_dir = Path(__file__).parent
        self.cache_db_path = script_dir / self.incremental_cfg.get('cache_path', 'reports/scan_cache.db')
        self.cache_db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_db_conn() as conn:
            conn.execute("""
            CREATE TABLE IF NOT EXISTS file_cache (
                path_hash TEXT PRIMARY KEY,
                full_path TEXT NOT NULL,
                mtime REAL NOT NULL,
                size INTEGER NOT NULL,
                last_seen TEXT NOT NULL,
                source_label TEXT NOT NULL
            )
            """)
            conn.commit()

    def _get_db_conn(self):
        conn = sqlite3.connect(self.cache_db_path, timeout=60.0)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def create_index(self):
        """
        Crée l'index ES avec le mapping optimisé.
        Idempotent : ne fait rien si l'index existe déjà (sauf si --recreate-index).
        """
        if getattr(self.args, "recreate_index", False):
            if self.es.indices.exists(index=self.index_name):
                logger.info(f"Suppression de l'index existant '{self.index_name}' (--recreate-index)...")
                self.es.indices.delete(index=self.index_name, ignore_unavailable=True)
            if self.use_cache:
                logger.info("Vidage du cache SQLite pour forcer une réindexation complète...")
                try:
                    with self._get_db_conn() as conn:
                        conn.execute("DELETE FROM file_cache")
                        conn.commit()
                except Exception as e:
                    logger.warning(f"Impossible de vider le cache SQLite : {e}")

        settings = {
            "index.max_ngram_diff": 8,
            "analysis": {
                "char_filter": {
                    "backslash_to_slash": {
                        "type": "pattern_replace",
                        "pattern": "\\\\",
                        "replacement": "/"
                    }
                },
                "tokenizer": {
                    "path_hierarchy_tokenizer": {
                        "type": "path_hierarchy",
                        "delimiter": "/"
                    },
                    "custom_words_tokenizer": {
                        "type": "pattern",
                        "pattern": "[/\\\\\\s\\-_.;:]+"
                    }
                },
                "filter": {
                    "infix_filter": {
                        "type": "ngram",
                        "min_gram": 2,
                        "max_gram": 10
                    }
                },
                "analyzer": {
                    "path_hierarchy_analyzer": {
                        "type": "custom",
                        "char_filter": ["backslash_to_slash"],
                        "tokenizer": "path_hierarchy_tokenizer"
                    },
                    "infix_analyzer": {
                        "type": "custom",
                        "tokenizer": "custom_words_tokenizer",
                        "filter": ["lowercase", "infix_filter"]
                    },
                    "search_words_analyzer": {
                        "type": "custom",
                        "tokenizer": "custom_words_tokenizer",
                        "filter": ["lowercase"]
                    }
                }
            }
        }
        mappings = {
            "properties": {
                "nom_fichier": {
                    "type": "text",
                    "analyzer": "infix_analyzer",
                    "search_analyzer": "search_words_analyzer",
                    "fields": {"keyword": {"type": "keyword"}}
                },
                "chemin_complet": {
                    "type": "text",
                    "analyzer": "infix_analyzer",
                    "search_analyzer": "search_words_analyzer",
                    "fields": {
                        "keyword": {"type": "keyword", "ignore_above": 1024},
                        "hierarchy": {
                            "type": "text",
                            "analyzer": "path_hierarchy_analyzer"
                        }
                    }
                },
                "taille": {"type": "long"},
                "extension": {"type": "keyword"},
                "date_modification": {"type": "date"},
                "date_indexation": {"type": "date"},
                "proprietaire": {"type": "keyword"},
                "nas_origine": {"type": "keyword"},
                "est_vide": {"type": "boolean"},
                "tags": {"type": "keyword"}
            }
        }

        if not self.es.indices.exists(index=self.index_name):
            self.es.indices.create(
                index=self.index_name,
                settings=settings,
                mappings=mappings
            )
            logger.info(f"Index '{self.index_name}' créé avec succès.")
        else:
            logger.info(f"Index '{self.index_name}' existe déjà — création ignorée.")

    def _fast_scan(self, root_path: str):
        """
        Parcours itératif avec os.scandir via une pile (stack).
        """
        stack = [root_path]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as it:
                    for entry in it:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            yield entry
            except PermissionError:
                logger.warning(f"Permission refusée : {current}")
            except OSError as e:
                logger.error(f"Erreur OS sur {current} : {e}")

    def generate_actions(self, source: dict, run_stats: dict, conn: sqlite3.Connection, now_iso: str):
        """
        Générateur de documents pour helpers.bulk.
        Maintient l'état du cache SQLite pour chaque fichier.
        """
        root_path = source['path']
        nas_label = source['label']

        if not os.path.exists(root_path):
            logger.error(f"Chemin inaccessible ou inexistant : '{root_path}'")
            return

        cache_updates = []

        for entry in self._fast_scan(root_path):
            full_path = entry.path
            try:
                stats = entry.stat(follow_symlinks=False)
                _, ext = os.path.splitext(entry.name)

                norm_path = os.path.normpath(full_path)
                doc_id = hashlib.md5(norm_path.encode('utf-8', errors='replace')).hexdigest()

                if self.use_cache and conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT mtime, size FROM file_cache WHERE path_hash=?", (doc_id,))
                    row = cursor.fetchone()
                    
                    if row and row[0] == stats.st_mtime and row[1] == stats.st_size:
                        run_stats['cached_hit'] += 1
                        if not self.args.dry_run:
                            cache_updates.append((now_iso, doc_id))
                            if len(cache_updates) >= 1000:
                                conn.executemany("UPDATE file_cache SET last_seen=? WHERE path_hash=?", cache_updates)
                                conn.commit()
                                cache_updates.clear()
                        continue
                    elif row:
                        run_stats['modified'] += 1
                    else:
                        run_stats['new'] += 1
                else:
                    run_stats['processed_no_cache'] += 1

                # Génération du document ES
                if not self.args.dry_run:
                    yield {
                        "_index": self.index_name,
                        "_id": doc_id,
                        "_source": {
                            "nom_fichier": entry.name,
                            "chemin_complet": full_path,
                            "taille": stats.st_size,
                            "extension": ext.lower().lstrip('.'),
                            "date_modification": datetime.fromtimestamp(stats.st_mtime).isoformat(),
                            "date_indexation": now_iso,
                            "proprietaire": get_file_owner(full_path, stats),
                            "nas_origine": nas_label,
                            "est_vide": stats.st_size == 0
                        }
                    }

                # Insertion/Mise à jour en cache
                if self.use_cache and not self.args.dry_run and conn:
                    conn.execute("""
                    INSERT INTO file_cache (path_hash, full_path, mtime, size, last_seen, source_label) 
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(path_hash) DO UPDATE SET 
                        mtime=excluded.mtime, 
                        size=excluded.size, 
                        last_seen=excluded.last_seen
                    """, (doc_id, full_path, stats.st_mtime, stats.st_size, now_iso, nas_label))

            except (PermissionError, OSError) as e:
                logger.warning(f"Impossible de lire '{full_path}' : {e}")
                continue

        # Sauvegarde finale des timers last_seen
        if self.use_cache and not self.args.dry_run and conn:
            if cache_updates:
                conn.executemany("UPDATE file_cache SET last_seen=? WHERE path_hash=?", cache_updates)
            conn.commit()

    def _index_source(self, source: dict):
        """
        Indexe une source NAS via helpers.bulk avec cache incrémental.
        """
        label = source['label']
        
        # Filtrer si l'argument --source a été passé
        if self.args.source and self.args.source != label:
            return
            
        logger.info(f"[{label}] Démarrage du scan...")
        t0 = time.time()
        
        now = datetime.now()
        now_iso = now.isoformat()
        
        run_stats = {'new': 0, 'modified': 0, 'cached_hit': 0, 'processed_no_cache': 0}
        
        conn = self._get_db_conn() if self.use_cache or self.cleanup_deleted else None
        
        try:
            if conn and self.use_cache:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM file_cache WHERE source_label=?", (label,))
                cached_count = cur.fetchone()[0]
                logger.info(f"[{label}] Scan incrémental : {cached_count} fichiers en cache")
            elif self.args.full_rescan:
                logger.info(f"[{label}] Scan complet forcé (cache ignoré)")
            
            success = 0
            if self.args.dry_run:
                # Mode simulation, on consomme juste le générateur sans l'envoyer à ES
                for _ in self.generate_actions(source, run_stats, conn, now_iso):
                    success += 1
            else:
                success, failed = helpers.bulk(
                    self.es,
                    self.generate_actions(source, run_stats, conn, now_iso),
                    chunk_size=self.chunk_size,
                    raise_on_error=False
                )
                if failed:
                    logger.warning(f"[{label}] {len(failed)} document(s) en erreur lors du bulk.")
                    for err in failed[:5]:
                        logger.warning(f"  └─ {err}")
                    if len(failed) > 5:
                        logger.warning(f"  └─ ... et {len(failed) - 5} autres erreurs.")

            duration = time.time() - t0
            
            # Phase 2 : Nettoyage des fichiers supprimés du disque
            deleted_count = 0
            if self.cleanup_deleted and conn and not self.args.dry_run:
                cur = conn.cursor()
                cur.execute("SELECT path_hash FROM file_cache WHERE source_label=? AND last_seen < ?", (label, now_iso))
                deleted_docs = cur.fetchall()
                if deleted_docs:
                    bulk_deletes = []
                    for row in deleted_docs:
                        bulk_deletes.append({
                            "_op_type": "delete",
                            "_index": self.index_name,
                            "_id": row[0]
                        })
                    es_deleted, _ = helpers.bulk(self.es, bulk_deletes, raise_on_error=False)
                    deleted_count = es_deleted
                    cur.execute("DELETE FROM file_cache WHERE source_label=? AND last_seen < ?", (label, now_iso))
                    conn.commit()

            # Logs synthétiques finaux
            if self.use_cache:
                logger.info(f"[{label}] Deltas : {run_stats['new']} nouveaux, {run_stats['modified']} modifiés, {deleted_count} supprimés")
            if self.args.dry_run:
                logger.info(f"[{label}] ✓ DRY RUN - {success} documents générés en {duration:.1f}s")
            else:
                logger.info(f"[{label}] ✓ {success} documents ES mis à jour, {deleted_count} supprimés.")
                logger.info(f"[{label}] Durée : {duration:.1f}s")
                
        except Exception as e:
            logger.critical(f"[{label}] Erreur critique durant le bulk : {e}")
        finally:
            if conn:
                conn.close()

    def save_snapshot(self):
        try:
            idx = self.index_name
            total_docs = self.es.count(index=idx)["count"]
            agg_resp = self.es.search(index=idx, body={
                "size": 0,
                "track_total_hits": True,
                "aggs": {
                    "total_size": {"sum": {"field": "taille"}},
                    "by_extension": {
                        "terms": {"field": "extension", "size": 200},
                        "aggs": {"size": {"sum": {"field": "taille"}}}
                    },
                    "by_source": {
                        "terms": {"field": "nas_origine", "size": 50},
                        "aggs": {"size": {"sum": {"field": "taille"}}}
                    },
                    "by_size_range": {
                        "range": {
                            "field": "taille",
                            "ranges": [
                                {"key": "0-1KB",      "from": 0,         "to": 1024},
                                {"key": "1KB-1MB",    "from": 1024,      "to": 1048576},
                                {"key": "1MB-100MB",  "from": 1048576,   "to": 104857600},
                                {"key": "100MB-1GB",  "from": 104857600, "to": 1073741824},
                                {"key": "1GB+",       "from": 1073741824}
                            ]
                        },
                        "aggs": {"size": {"sum": {"field": "taille"}}}
                    }
                }
            })
            aggs = agg_resp["aggregations"]

            by_ext = {
                b["key"]: {"count": b["doc_count"], "size": int(b["size"]["value"])}
                for b in aggs["by_extension"]["buckets"]
            }
            by_source = {
                b["key"]: {"count": b["doc_count"], "size": int(b["size"]["value"])}
                for b in aggs["by_source"]["buckets"]
            }
            by_size_range = {
                b["key"]: {"count": b["doc_count"], "size": int(b["size"]["value"])}
                for b in aggs["by_size_range"]["buckets"]
            }

            snapshot = {
                "timestamp": datetime.now().isoformat(),
                "total_files": total_docs,
                "total_size_bytes": int(aggs["total_size"]["value"]),
                "by_extension": by_ext,
                "by_source": by_source,
                "by_size_range": by_size_range
            }

            script_dir = Path(__file__).parent
            snap_dir = script_dir / "reports" / "snapshots"
            snap_dir.mkdir(parents=True, exist_ok=True)

            filename = snap_dir / f"snapshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            if not self.args.dry_run:
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump(snapshot, f, ensure_ascii=False, indent=2)
                logger.info(f"✓ Snapshot sauvegardé : {filename}")
            else:
                logger.info("✓ DRY RUN - Snapshot non sauvegardé")
        except Exception as e:
            logger.warning(f"Impossible de sauvegarder le snapshot : {e}")

    def run(self):
        if not self.args.dry_run:
            self.create_index()
            
        sources = self.config.get('nas_sources', [])

        if not sources:
            logger.warning("Aucune source NAS définie dans config.yml — rien à faire.")
            return

        if self.scan_threads > 1 and len(sources) > 1:
            logger.info(
                f"Mode parallèle activé : {self.scan_threads} thread(s) "
                f"pour {len(sources)} source(s)."
            )
            with ThreadPoolExecutor(max_workers=self.scan_threads) as executor:
                futures = {
                    executor.submit(self._index_source, src): src['label']
                    for src in sources
                }
                for future in as_completed(futures):
                    label = futures[future]
                    try:
                        future.result()
                    except Exception as e:
                        logger.error(f"[{label}] Thread terminé en erreur : {e}")
        else:
            for source in sources:
                self._index_source(source)

        logger.info("=== Catalogage terminé. ===")
        self.save_snapshot()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Catalogue NAS indexer avec mode incrémental.")
    parser.add_argument('--full-rescan', action='store_true', help='Ignorer le cache et re-scanner tous les fichiers')
    parser.add_argument('--recreate-index', action='store_true', help='Supprimer et recréer l\'index (vide aussi le cache)')
    parser.add_argument('--source', type=str, help='Limiter le scan à une source spécifique (label)')
    parser.add_argument('--dry-run', action='store_true', help='Simuler sans écrire dans ES ni le cache')
    args = parser.parse_args()

    cataloger = DataCataloger(args=args)
    cataloger.run()