import os
import sys
import json
import hashlib
import logging
import argparse
import time
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import psycopg2
from psycopg2.extras import execute_values

# Importer le module de connexion db
from db import (
    get_db_connection, init_db, get_project_root,
    get_all_sources, upsert_source, update_source_stats,
    get_app_config
)

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("NAS_CATALOG")


def get_file_owner(full_path: str, stats) -> str:
    """
    Récupère le propriétaire réel du fichier via l'API Windows Security (ctypes).
    - Windows 10 : GetFileSecurity + LookupAccountSid — appel direct sans pywin32 ni subprocess.
    - Linux/macOS : résolution via pwd + st_uid.
    - Fallback silencieux sur toute erreur (accès refusé, fichier réseau, SID inconnu).
    """
    if sys.platform == "win32":
        return _get_owner_windows(full_path)
    else:
        try:
            import pwd
            return pwd.getpwuid(stats.st_uid).pw_name
        except Exception:
            return str(stats.st_uid)


def _get_owner_windows(full_path: str) -> str:
    """
    Résolution du propriétaire fichier via ctypes + Windows Security API.
    Equivalent à win32security sans la dépendance pywin32.
    """
    try:
        import ctypes
        import ctypes.wintypes as wintypes

        advapi32 = ctypes.windll.advapi32

        OWNER_SECURITY_INFORMATION = 0x00000001

        # Étape 1 : déterminer la taille du Security Descriptor
        needed = wintypes.DWORD(0)
        advapi32.GetFileSecurityW(
            ctypes.c_wchar_p(full_path),
            OWNER_SECURITY_INFORMATION,
            None,
            0,
            ctypes.byref(needed)
        )
        if needed.value == 0:
            return _owner_fallback()

        # Étape 2 : récupérer le Security Descriptor
        sd_buffer = ctypes.create_string_buffer(needed.value)
        ok = advapi32.GetFileSecurityW(
            ctypes.c_wchar_p(full_path),
            OWNER_SECURITY_INFORMATION,
            sd_buffer,
            needed,
            ctypes.byref(needed)
        )
        if not ok:
            return _owner_fallback()

        # Étape 3 : extraire le SID du propriétaire
        owner_sid = ctypes.c_void_p()
        defaulted = wintypes.BOOL()
        ok = advapi32.GetSecurityDescriptorOwner(
            sd_buffer,
            ctypes.byref(owner_sid),
            ctypes.byref(defaulted)
        )
        if not ok or not owner_sid:
            return _owner_fallback()

        # Étape 4 : résoudre le SID en nom DOMAINE\utilisateur
        name = ctypes.create_unicode_buffer(256)
        domain = ctypes.create_unicode_buffer(256)
        name_size = wintypes.DWORD(256)
        domain_size = wintypes.DWORD(256)
        sid_type = wintypes.DWORD()

        ok = advapi32.LookupAccountSidW(
            None,
            owner_sid,
            name,
            ctypes.byref(name_size),
            domain,
            ctypes.byref(domain_size),
            ctypes.byref(sid_type)
        )
        if ok:
            user = name.value
            dom = domain.value
            return f"{dom}\\{user}" if dom else user

        return _owner_fallback()

    except Exception:
        return _owner_fallback()


def _owner_fallback() -> str:
    """Retourne l'utilisateur Windows courant en cas d'échec de résolution."""
    try:
        domain = os.environ.get("USERDOMAIN", "")
        username = os.environ.get("USERNAME", "unknown")
        return f"{domain}\\{username}" if domain else username
    except Exception:
        return "unknown"




class DataCataloger:
    def __init__(self, source: dict, args=None, progress_callback=None):
        """
        source : dict avec 'label' et 'path' (lu depuis la table nas_sources en DB).
        args   : argparse.Namespace optionnel.
        progress_callback : fonction(count, message, finished=False) pour l'UI.
        """
        self.source = source
        self.args = args or argparse.Namespace(
            full_rescan=False, dry_run=False, recreate_index=False
        )
        self.progress_callback = progress_callback

        # Lire les options depuis la DB (avec fallback si pas encore connecté)
        try:
            conn = get_db_connection()
            self.scan_threads  = int(get_app_config(conn, 'scan_threads',  '4'))
            self.use_cache     = (get_app_config(conn, 'cleanup_deleted', 'true') == 'true') \
                                  and not self.args.full_rescan
            self.cleanup_deleted = (get_app_config(conn, 'cleanup_deleted', 'true') == 'true') \
                                    and not self.args.dry_run
            conn.close()
        except Exception:
            self.scan_threads    = 4
            self.use_cache       = not self.args.full_rescan
            self.cleanup_deleted = not self.args.dry_run

    def _fast_scan(self, root_path: str):
        """
        Parcours itératif avec os.scandir via une pile (stack).
        Gère les erreurs Windows spécifiques (WinError 5, WinError 1920, etc.)
        """
        stack = [root_path]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as it:
                    for entry in it:
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                stack.append(entry.path)
                            else:
                                yield entry
                        except (PermissionError, OSError) as e:
                            logger.warning(f"Impossible d'accéder à l'entrée '{entry.path}' : {e}")
            except PermissionError:
                logger.warning(f"Permission refusée : {current}")
            except OSError as e:
                # WinError 5 = Accès refusé, WinError 1920 = Fichier inaccessible (lien brisé, etc.)
                err_code = getattr(e, 'winerror', None)
                if err_code in (5, 1920, 32, 53):
                    logger.warning(f"Accès Windows refusé ({err_code}) : {current}")
                else:
                    logger.error(f"Erreur OS sur {current} : {e}")

    def _notify_interrupt(self, label: str, cause: str, t0: float):
        """Notifie l'UI et les logs de l'interruption d'un scan avec sa cause."""
        duration = time.time() - t0
        message = (
            f"⚠ Scan '{label}' interrompu après {duration:.1f}s — "
            f"Cause : {cause}"
        )
        logger.error(f"[{label}] {message}")
        if self.progress_callback:
            self.progress_callback(0, message, finished=True, error=True)

    def _index_source(self, source: dict):
        """
        Indexe une source NAS dans PostgreSQL.
        Notifie l'UI en cas d'interruption avec la cause précise.
        """
        label = source['label']
        root_path = source['path']

        logger.info(f"[{label}] Démarrage du scan...")
        t0 = time.time()
        now = datetime.now()

        if not os.path.exists(root_path):
            cause = f"Chemin inaccessible ou inexistant : '{root_path}'"
            self._notify_interrupt(label, cause, t0)
            raise FileNotFoundError(cause)

        run_stats = {'new': 0, 'modified': 0, 'cached_hit': 0}

        try:
            conn = get_db_connection()

            # Charger le cache PostgreSQL en mémoire pour ce NAS
            db_cache = {}
            if self.use_cache:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, date_modification, taille FROM files WHERE nas_origine=%s", (label,))
                    for row in cur.fetchall():
                        db_cache[row[0]] = (row[1], row[2])
                logger.info(f"[{label}] Scan incrémental : {len(db_cache)} fichiers en cache mémoire")

            insert_list = []
            hit_ids = []

            def flush_batches(cur):
                if insert_list:
                    query = """
                    INSERT INTO files (id, nom_fichier, chemin_complet, taille, extension, date_modification, date_creation, date_indexation, proprietaire, nas_origine, est_vide, last_seen)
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
                        last_seen = EXCLUDED.last_seen
                    """
                    execute_values(cur, query, insert_list)
                    insert_list.clear()

                if hit_ids:
                    cur.execute("UPDATE files SET last_seen = %s WHERE id = ANY(%s)", (now, hit_ids))
                    hit_ids.clear()

            with conn.cursor() as cur:
                for entry in self._fast_scan(root_path):
                    full_path = entry.path
                    try:
                        stats = entry.stat(follow_symlinks=False)
                        _, ext = os.path.splitext(entry.name)

                        norm_path = os.path.normpath(full_path)
                        doc_id = hashlib.md5(norm_path.encode('utf-8', errors='replace')).hexdigest()

                        stats_mtime_dt = datetime.fromtimestamp(int(stats.st_mtime))

                        # Extraction de la date de création (birthtime) avec fallback sur mtime (Option A)
                        try:
                            if sys.platform == "win32":
                                birth_time = stats.st_ctime
                            else:
                                birth_time = getattr(stats, "st_birthtime", stats.st_mtime)
                            stats_ctime_dt = datetime.fromtimestamp(int(birth_time))
                        except Exception:
                            stats_ctime_dt = stats_mtime_dt

                        if self.use_cache and doc_id in db_cache:
                            row_mtime, row_size = db_cache[doc_id]
                            if row_mtime == stats_mtime_dt and row_size == stats.st_size:
                                run_stats['cached_hit'] += 1
                                if not self.args.dry_run:
                                    hit_ids.append(doc_id)
                                    if len(hit_ids) >= 1000:
                                        flush_batches(cur)
                                total_processed = run_stats['new'] + run_stats['modified'] + run_stats['cached_hit']
                                if self.progress_callback and total_processed % 1000 == 0:
                                    self.progress_callback(total_processed, f"Scan en cours ({label}) : {total_processed} fichiers traités...")
                                continue
                            else:
                                run_stats['modified'] += 1
                        else:
                            run_stats['new'] += 1

                        if not self.args.dry_run:
                            insert_list.append((
                                doc_id,
                                entry.name,
                                full_path,
                                stats.st_size,
                                ext.lower().lstrip('.'),
                                stats_mtime_dt,
                                stats_ctime_dt,
                                now,
                                get_file_owner(full_path, stats),
                                label,
                                stats.st_size == 0,
                                now
                            ))
                            if len(insert_list) >= 1000:
                                flush_batches(cur)

                        total_processed = run_stats['new'] + run_stats['modified'] + run_stats['cached_hit']
                        if self.progress_callback and total_processed % 1000 == 0:
                            self.progress_callback(total_processed, f"Scan en cours ({label}) : {total_processed} fichiers traités...")

                    except (PermissionError, OSError) as e:
                        # Gérer les erreurs Windows spécifiques sans interrompre le scan
                        err_code = getattr(e, 'winerror', None)
                        if err_code in (5, 1920, 32, 53):
                            logger.warning(f"[{label}] Accès Windows refusé ({err_code}) sur '{full_path}'")
                        else:
                            logger.warning(f"[{label}] Impossible de lire '{full_path}' : {e}")
                        continue

                # Final flush
                if not self.args.dry_run:
                    flush_batches(cur)
                    conn.commit()

            # Phase 2 : Nettoyage des fichiers supprimés
            deleted_count = 0
            if self.cleanup_deleted and not self.args.dry_run:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM files WHERE nas_origine=%s AND last_seen < %s RETURNING id", (label, now))
                    deleted_count = cur.rowcount
                    conn.commit()

            duration = time.time() - t0
            logger.info(f"[{label}] Deltas : {run_stats['new']} nouveaux, {run_stats['modified']} modifiés, {deleted_count} supprimés")
            logger.info(f"[{label}] ✓ Indexation terminée en {duration:.1f}s.")

            if self.progress_callback:
                total_processed = run_stats['new'] + run_stats['modified'] + run_stats['cached_hit']
                self.progress_callback(
                    total_processed,
                    f"✓ Scan terminé pour {label} en {duration:.1f}s. "
                    f"{run_stats['new']} nouveaux, {run_stats['modified']} modifiés, {deleted_count} supprimés.",
                    finished=True
                )

            # Mettre à jour les stats de la source dans la DB
            try:
                total_indexed = run_stats['new'] + run_stats['modified'] + run_stats['cached_hit']
                update_source_stats(conn, label, total_indexed)
            except Exception:
                pass

            conn.close()
        except psycopg2.OperationalError as e:
            cause = f"Connexion PostgreSQL perdue : {e}"
            self._notify_interrupt(label, cause, t0)
            raise
        except FileNotFoundError:
            raise  # déjà notifié
        except Exception as e:
            cause = f"{type(e).__name__} : {e}"
            self._notify_interrupt(label, cause, t0)
            raise

    def save_snapshot(self):
        try:
            conn = get_db_connection()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*), COALESCE(SUM(taille), 0) FROM files")
                total_files, total_size = cur.fetchone()

                cur.execute("""
                    SELECT extension, COUNT(*), COALESCE(SUM(taille), 0)
                    FROM files
                    GROUP BY extension
                    ORDER BY COUNT(*) DESC
                    LIMIT 200
                """)
                by_ext = {
                    row[0] if row[0] else "sans_extension": {"count": row[1], "size": int(row[2])}
                    for row in cur.fetchall()
                }

                cur.execute("""
                    SELECT nas_origine, COUNT(*), COALESCE(SUM(taille), 0)
                    FROM files
                    GROUP BY nas_origine
                """)
                by_source = {
                    row[0]: {"count": row[1], "size": int(row[2])}
                    for row in cur.fetchall()
                }

                cur.execute("""
                    SELECT
                        COALESCE(SUM(CASE WHEN taille < 1024 THEN 1 ELSE 0 END), 0) as c1,
                        COALESCE(SUM(CASE WHEN taille < 1024 THEN taille ELSE 0 END), 0) as s1,
                        COALESCE(SUM(CASE WHEN taille >= 1024 AND taille < 1048576 THEN 1 ELSE 0 END), 0) as c2,
                        COALESCE(SUM(CASE WHEN taille >= 1024 AND taille < 1048576 THEN taille ELSE 0 END), 0) as s2,
                        COALESCE(SUM(CASE WHEN taille >= 1048576 AND taille < 104857600 THEN 1 ELSE 0 END), 0) as c3,
                        COALESCE(SUM(CASE WHEN taille >= 1048576 AND taille < 104857600 THEN taille ELSE 0 END), 0) as s3,
                        COALESCE(SUM(CASE WHEN taille >= 104857600 AND taille < 1073741824 THEN 1 ELSE 0 END), 0) as c4,
                        COALESCE(SUM(CASE WHEN taille >= 104857600 AND taille < 1073741824 THEN taille ELSE 0 END), 0) as s4,
                        COALESCE(SUM(CASE WHEN taille >= 1073741824 THEN 1 ELSE 0 END), 0) as c5,
                        COALESCE(SUM(CASE WHEN taille >= 1073741824 THEN taille ELSE 0 END), 0) as s5
                    FROM files
                """)
                r = cur.fetchone()
                by_size_range = {
                    "0-1KB":     {"count": r[0], "size": int(r[1])},
                    "1KB-1MB":   {"count": r[2], "size": int(r[3])},
                    "1MB-100MB": {"count": r[4], "size": int(r[5])},
                    "100MB-1GB": {"count": r[6], "size": int(r[7])},
                    "1GB+":      {"count": r[8], "size": int(r[9])}
                }

            conn.close()

            snapshot = {
                "timestamp": datetime.now().isoformat(),
                "total_files": total_files,
                "total_size_bytes": int(total_size),
                "by_extension": by_ext,
                "by_source": by_source,
                "by_size_range": by_size_range
            }

            if not self.args.dry_run:
                from psycopg2.extras import Json
                conn = get_db_connection()
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO snapshots (timestamp, data) VALUES (NOW(), %s)",
                        (Json(snapshot),)
                    )
                    conn.commit()
                conn.close()
                logger.info("✓ Snapshot historique sauvegardé en BDD (table snapshots).")
            else:
                logger.info("✓ DRY RUN - Snapshot non sauvegardé")
        except Exception as e:
            logger.warning(f"Impossible de sauvegarder le snapshot : {e}")

    def run(self):
        conn = get_db_connection()
        if getattr(self.args, "recreate_index", False):
            logger.info("Recréation de la base de données (purge de la table files)...")
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE files;")
                conn.commit()

        # S'assurer que le schéma est initialisé (crée nas_sources, app_config si absent)
        init_db(conn)
        conn.close()

        # Lancer le scan de la source unique
        self._index_source(self.source)

        logger.info("=== Catalogage terminé. ===")
        self.save_snapshot()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Catalogue NAS indexer avec PostgreSQL.")
    parser.add_argument('--full-rescan',    action='store_true', help='Ignorer le cache et tout re-scanner')
    parser.add_argument('--recreate-index', action='store_true', help='Vider la table files (rescan complet)')
    parser.add_argument('--dry-run',        action='store_true', help='Simuler sans écrire en base')
    parser.add_argument('--label', type=str, required=True, help='Label de la source NAS')
    parser.add_argument('--path',  type=str, required=True, help='Chemin de la source NAS')
    args = parser.parse_args()

    cataloger = DataCataloger(
        source={'label': args.label, 'path': args.path},
        args=args
    )
    cataloger.run()