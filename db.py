"""
db.py — Gestionnaire de connexion et schéma PostgreSQL
Catalogue NAS — Aéronavale Windows 10

Pas de config.yml : l'URL est fournie par l'UI à chaque session.
Tout le reste (sources NAS, configuration) est stocké dans PostgreSQL.
"""
import os
import logging
import psycopg2
from psycopg2.extras import execute_values
from pathlib import Path

logger = logging.getLogger("DB_MANAGER")


def get_project_root():
    import sys
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).parent.absolute()


# ──────────────────────────────────────────────────────────
# URL active (en mémoire uniquement — saisie à chaque session)
# ──────────────────────────────────────────────────────────
ACTIVE_DB_URL = None


def get_db_url():
    """
    Retourne l'URL PostgreSQL active.
    Ordre de priorité :
      1. ACTIVE_DB_URL (défini via l'UI)
      2. Variable d'environnement DATABASE_URL (utile pour les tests)
    Aucun fichier YAML n'est lu.
    """
    global ACTIVE_DB_URL
    if ACTIVE_DB_URL:
        return ACTIVE_DB_URL
    return os.environ.get("DATABASE_URL")


def set_db_url(url: str):
    """Définit l'URL active pour la session courante (pas de persistance disque)."""
    global ACTIVE_DB_URL
    ACTIVE_DB_URL = url


def get_db_connection(config_path=None):
    """
    Ouvre et retourne une connexion PostgreSQL.
    Lève une exception si aucune URL n'est définie ou si la connexion échoue.
    """
    url = get_db_url()
    if not url:
        raise RuntimeError(
            "Aucune URL de base de données configurée. "
            "Utilisez la page 'Liaison de données' pour vous connecter."
        )
    conn = psycopg2.connect(url)
    conn.autocommit = False
    return conn


# ──────────────────────────────────────────────────────────
# Schéma PostgreSQL
# ──────────────────────────────────────────────────────────
def init_db(conn):
    """
    Initialise (ou vérifie) toutes les tables du schéma.
    Idempotent : peut être appelé plusieurs fois sans effet secondaire.
    """
    with conn.cursor() as cur:

        # ── Table principale : fichiers indexés ──────────────
        cur.execute("""
        CREATE TABLE IF NOT EXISTS files (
            id               VARCHAR(32)  PRIMARY KEY,
            nom_fichier      VARCHAR(255) NOT NULL,
            chemin_complet   TEXT         NOT NULL,
            taille           BIGINT       NOT NULL,
            extension        VARCHAR(50),
            date_modification TIMESTAMP   NOT NULL,
            date_creation    TIMESTAMP,
            date_indexation  TIMESTAMP    NOT NULL,
            proprietaire     VARCHAR(255),
            nas_origine      VARCHAR(100) NOT NULL,
            est_vide         BOOLEAN      NOT NULL,
            tags             TEXT[]       DEFAULT '{}'::TEXT[],
            last_seen        TIMESTAMP    NOT NULL
        );
        """)

        # Migration : Ajout de la colonne date_creation si absente
        cur.execute("ALTER TABLE files ADD COLUMN IF NOT EXISTS date_creation TIMESTAMP;")
        # Assigner la date_modification aux anciens fichiers sans date_creation
        cur.execute("UPDATE files SET date_creation = date_modification WHERE date_creation IS NULL;")

        # ── Index recherche ──────────────────────────────────
        cur.execute("CREATE INDEX IF NOT EXISTS idx_files_search  ON files (nom_fichier, extension, nas_origine);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_files_chemin  ON files (chemin_complet);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_files_nas_seen ON files (nas_origine, last_seen);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_files_tags    ON files USING GIN (tags);")

        # ── Table sources NAS (remplace nas_sources dans config.yml) ──
        cur.execute("""
        CREATE TABLE IF NOT EXISTS nas_sources (
            label       VARCHAR(100) PRIMARY KEY,
            path        TEXT         NOT NULL,
            last_scan   TIMESTAMP,
            file_count  INTEGER      DEFAULT 0,
            created_at  TIMESTAMP    DEFAULT NOW(),
            updated_at  TIMESTAMP    DEFAULT NOW()
        );
        """)

        # ── Table configuration applicative (remplace options: dans config.yml) ──
        cur.execute("""
        CREATE TABLE IF NOT EXISTS app_config (
            key         VARCHAR(100) PRIMARY KEY,
            value       TEXT,
            updated_at  TIMESTAMP DEFAULT NOW()
        );
        """)

        # Valeurs par défaut si absentes
        cur.execute("""
        INSERT INTO app_config (key, value) VALUES
            ('scan_threads', '4'),
            ('cleanup_deleted', 'true'),
            ('calculate_hash', 'false')
        ON CONFLICT (key) DO NOTHING;
        """)

        # ── Table snapshots d'évolution (historique centralisé) ──
        cur.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id          SERIAL PRIMARY KEY,
            timestamp   TIMESTAMP DEFAULT NOW(),
            data        JSONB NOT NULL
        );
        """)

        # ── Synchronisation des sources orphelines (Phase 4) ──
        cur.execute("""
        INSERT INTO nas_sources (label, path, last_scan, file_count, created_at, updated_at)
        SELECT DISTINCT nas_origine, 'Import CSV', MIN(date_indexation), COUNT(*), MIN(date_indexation), NOW()
        FROM files
        WHERE nas_origine NOT IN (SELECT label FROM nas_sources)
        GROUP BY nas_origine
        ON CONFLICT (label) DO NOTHING;
        """)

        conn.commit()
        logger.info("Schéma PostgreSQL initialisé ou vérifié (files + nas_sources + app_config + snapshots).")



# ──────────────────────────────────────────────────────────
# Helpers sources NAS
# ──────────────────────────────────────────────────────────
def get_all_sources(conn) -> list[dict]:
    """Retourne toutes les sources NAS depuis la base."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT label, path, last_scan, file_count, created_at, updated_at
            FROM nas_sources ORDER BY label
        """)
        return [
            {
                "label": r[0],
                "path": r[1],
                "last_scan": r[2].isoformat() if r[2] else None,
                "file_count": r[3],
                "created_at": r[4].isoformat() if r[4] else None,
                "updated_at": r[5].isoformat() if r[5] else None,
            }
            for r in cur.fetchall()
        ]


def upsert_source(conn, label: str, path: str):
    """Insère ou met à jour une source NAS."""
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO nas_sources (label, path, updated_at)
            VALUES (%s, %s, NOW())
            ON CONFLICT (label) DO UPDATE SET
                path = EXCLUDED.path,
                updated_at = NOW()
        """, (label, path))
        conn.commit()


def update_source_stats(conn, label: str, file_count: int):
    """Met à jour la date du dernier scan et le nombre de fichiers d'une source."""
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE nas_sources SET last_scan = NOW(), file_count = %s, updated_at = NOW()
            WHERE label = %s
        """, (file_count, label))
        conn.commit()


def delete_source(conn, label: str):
    """Supprime une source NAS et tous ses fichiers associés."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM files WHERE nas_origine = %s", (label,))
        cur.execute("DELETE FROM nas_sources WHERE label = %s", (label,))
        conn.commit()


def get_app_config(conn, key: str, default=None) -> str | None:
    """Lit une valeur de configuration depuis app_config."""
    with conn.cursor() as cur:
        cur.execute("SELECT value FROM app_config WHERE key = %s", (key,))
        row = cur.fetchone()
        return row[0] if row else default


def set_app_config(conn, key: str, value: str):
    """Écrit ou met à jour une valeur de configuration."""
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO app_config (key, value, updated_at) VALUES (%s, %s, NOW())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()
        """, (key, value))
        conn.commit()


# ──────────────────────────────────────────────────────────
# Détection de conflits de chemins
# ──────────────────────────────────────────────────────────
def check_path_conflict(conn, new_path: str, new_label: str) -> dict | None:
    """
    Vérifie si un chemin est en conflit avec une source NAS existante.

    Types de conflits :
      - "identical" : même chemin exact, label différent
      - "nested"    : new_path est sous une source existante
      - "parent"    : new_path englobe une source existante

    Retourne None si aucun conflit, sinon un dict décrivant le conflit.
    """
    import os
    norm_new = os.path.normpath(new_path).lower()
    new_p = Path(norm_new)

    sources = get_all_sources(conn)
    for src in sources:
        if src["label"] == new_label:
            continue  # même source, mise à jour
        norm_existing = os.path.normpath(src["path"]).lower()
        existing_p = Path(norm_existing)

        if norm_new == norm_existing:
            return {
                "conflict_type": "identical",
                "existing_label": src["label"],
                "existing_path": src["path"],
                "message": (
                    f"Ce chemin est déjà indexé par la source '{src['label']}'. "
                    f"Le scan mettra à jour '{src['label']}' au lieu de créer un doublon."
                )
            }
        try:
            new_p.relative_to(existing_p)
            return {
                "conflict_type": "nested",
                "existing_label": src["label"],
                "existing_path": src["path"],
                "message": (
                    f"Ce chemin est un sous-dossier de la source existante '{src['label']}' "
                    f"({src['path']}). Scan bloqué pour éviter les doublons."
                )
            }
        except ValueError:
            pass
        try:
            existing_p.relative_to(new_p)
            return {
                "conflict_type": "parent",
                "existing_label": src["label"],
                "existing_path": src["path"],
                "message": (
                    f"Ce chemin englobe la source existante '{src['label']}' "
                    f"({src['path']}). Risque de double indexation."
                )
            }
        except ValueError:
            pass

    return None
