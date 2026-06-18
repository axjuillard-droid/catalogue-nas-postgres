import os
import sys
import json
import yaml
import hashlib
import logging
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
    - Windows : utilise win32security (pip install pywin32) si dispo, sinon 'unknown'
    - Linux/Mac : utilise le module pwd standard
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
            # pywin32 non installé ou fichier réseau — on retourne une valeur neutre
            return "unknown"
    else:
        try:
            import pwd
            return pwd.getpwuid(stats.st_uid).pw_name
        except Exception:
            return str(stats.st_uid)


class DataCataloger:
    def __init__(self, config_path="config.yml"):
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = yaml.safe_load(f)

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

    def create_index(self):
        """
        Crée l'index ES avec le mapping optimisé.
        Idempotent : ne fait rien si l'index existe déjà.
        Utilise l'API ES 8.x (settings= et mappings= séparés, pas body=).
        """
        settings = {
            "analysis": {
                "analyzer": {
                    "path_analyzer": {"tokenizer": "path_tokenizer"}
                },
                "tokenizer": {
                    "path_tokenizer": {
                        "type": "path_hierarchy",
                        "delimiter": "/"
                    }
                }
            }
        }
        mappings = {
            "properties": {
                "nom_fichier": {
                    "type": "text",
                    "fields": {"keyword": {"type": "keyword"}}
                },
                "chemin_complet": {
                    "type": "text",
                    "analyzer": "path_analyzer",
                    "fields": {
                        "keyword": {"type": "keyword", "ignore_above": 1024}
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
            # API ES 8.x : paramètres séparés, plus de body=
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
        Avantages vs os.walk :
          - 2-5x plus rapide : réutilise le DirEntry (évite un stat() supplémentaire)
          - Évite la RecursionError sur les arborescences très profondes
          - Contrôle fin sur les symlinks (follow_symlinks=False)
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

    def generate_actions(self, source: dict):
        """
        Générateur de documents pour helpers.bulk.
        Chaque document a un _id stable basé sur le chemin normalisé
        → relancer le script ne crée pas de doublons (opération idempotente).
        """
        root_path = source['path']
        nas_label = source['label']
        now = datetime.now().isoformat()

        if not os.path.exists(root_path):
            logger.error(f"Chemin inaccessible ou inexistant : '{root_path}'")
            return

        for entry in self._fast_scan(root_path):
            full_path = entry.path
            try:
                # entry.stat() réutilise le cache DirEntry — pas de syscall supplémentaire
                stats = entry.stat(follow_symlinks=False)
                _, ext = os.path.splitext(entry.name)

                # ID stable : MD5 du chemin normalisé (idempotence anti-doublons)
                doc_id = hashlib.md5(
                    os.path.normpath(full_path).encode('utf-8', errors='replace')
                ).hexdigest()

                yield {
                    "_index": self.index_name,
                    "_id": doc_id,
                    "_source": {
                        "nom_fichier": entry.name,
                        "chemin_complet": full_path,
                        "taille": stats.st_size,
                        "extension": ext.lower().lstrip('.'),
                        "date_modification": datetime.fromtimestamp(stats.st_mtime).isoformat(),
                        "date_indexation": now,
                        "proprietaire": get_file_owner(full_path, stats),
                        "nas_origine": nas_label,
                        "est_vide": stats.st_size == 0
                    }
                }
            except (PermissionError, OSError) as e:
                logger.warning(f"Impossible de lire '{full_path}' : {e}")
                continue

    def _index_source(self, source: dict):
        """
        Indexe une source NAS via helpers.bulk.
        Conçu pour être appelé directement ou depuis un thread.
        Les erreurs partielles de bulk sont loggées (pas silencieusement ignorées).
        """
        label = source['label']
        logger.info(f"[{label}] Démarrage du scan...")
        try:
            success, failed = helpers.bulk(
                self.es,
                self.generate_actions(source),
                chunk_size=self.chunk_size,
                raise_on_error=False  # On gère les erreurs manuellement ci-dessous
            )
            if failed:
                logger.warning(f"[{label}] {len(failed)} document(s) en erreur lors du bulk.")
                # Affiche les 5 premières erreurs pour ne pas saturer les logs
                for err in failed[:5]:
                    logger.warning(f"  └─ {err}")
                if len(failed) > 5:
                    logger.warning(f"  └─ ... et {len(failed) - 5} autres erreurs.")
            logger.info(f"[{label}] ✓ {success} fichier(s) indexés/mis à jour.")
        except Exception as e:
            logger.critical(f"[{label}] Erreur critique durant le bulk : {e}")

    def save_snapshot(self):
        """
        Sauvegarde un snapshot JSON de l'état actuel de l'index dans reports/snapshots/.
        Appelé automatiquement à la fin de chaque run d'indexation.
        """
        try:
            idx = self.index_name
            # 1. Compte total et taille totale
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

            # Déterminer le dossier de sortie (relatif au répertoire du script)
            script_dir = Path(__file__).parent
            snap_dir = script_dir / "reports" / "snapshots"
            snap_dir.mkdir(parents=True, exist_ok=True)

            filename = snap_dir / f"snapshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, ensure_ascii=False, indent=2)
            logger.info(f"✓ Snapshot sauvegardé : {filename}")
        except Exception as e:
            logger.warning(f"Impossible de sauvegarder le snapshot : {e}")

    def run(self):
        """
        Point d'entrée principal.
        - Si scan_threads > 1 : les sources NAS sont scannées en parallèle
        - Sinon : traitement séquentiel
        - Sauvegarde un snapshot JSON à la fin du run
        """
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
    cataloger = DataCataloger()
    cataloger.run()