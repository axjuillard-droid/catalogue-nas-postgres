"""
alerter.py
----------
Script d'évaluation des règles d'alerte configurées dans config.yml.
Génère un rapport JSON dans reports/alerts/ et envoie un email si configuré.

Usage:
    python alerter.py
    python alerter.py --config path/to/config.yml
"""
import sys
import json
import yaml
import smtplib
import logging
import argparse
from datetime import datetime
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from elasticsearch import Elasticsearch, exceptions as es_exceptions

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("ALERTER")


# ─────────────────────────────────────────────────────────
# Évaluateurs de règles
# ─────────────────────────────────────────────────────────

def eval_total_size_threshold(es, index: str, rule: dict) -> dict | None:
    """Vérifie si le volume total dépasse threshold_gb Go."""
    threshold_bytes = rule.get("threshold_gb", 500) * 1e9
    resp = es.search(index=index, body={
        "size": 0,
        "aggs": {"total_size": {"sum": {"field": "taille"}}}
    })
    total = resp["aggregations"]["total_size"]["value"]
    if total >= threshold_bytes:
        return {
            "rule": rule["name"],
            "type": rule["type"],
            "message": (
                f"Volume total ({total / 1e9:.1f} Go) dépasse le seuil "
                f"({rule['threshold_gb']} Go)"
            ),
            "value": total,
            "threshold": threshold_bytes
        }
    return None


def eval_junk_count_threshold(es, index: str, rule: dict) -> dict | None:
    """Vérifie si le nombre de fichiers parasites dépasse le seuil."""
    exts = [e.lstrip(".") for e in rule.get("extensions", [])]
    threshold = rule.get("threshold", 1000)
    resp = es.count(index=index, body={
        "query": {"terms": {"extension": exts}}
    })
    count = resp["count"]
    if count >= threshold:
        return {
            "rule": rule["name"],
            "type": rule["type"],
            "message": (
                f"Nombre de fichiers parasites ({count}) dépasse le seuil ({threshold}) "
                f"pour les extensions {exts}"
            ),
            "value": count,
            "threshold": threshold
        }
    return None


def eval_no_recent_files(es, index: str, rule: dict) -> dict | None:
    """Vérifie si aucun fichier n'a été modifié dans les N derniers jours."""
    days = rule.get("days", 30)
    resp = es.count(index=index, body={
        "query": {
            "range": {"date_modification": {"gte": f"now-{days}d/d"}}
        }
    })
    count = resp["count"]
    if count == 0:
        return {
            "rule": rule["name"],
            "type": rule["type"],
            "message": (
                f"Aucun fichier modifié dans les {days} derniers jours. "
                "L'indexation est peut-être obsolète."
            ),
            "value": 0,
            "threshold": 1
        }
    return None


def eval_large_file_appeared(es, index: str, rule: dict) -> dict | None:
    """Vérifie si un fichier très volumineux existe dans l'index."""
    threshold_bytes = rule.get("threshold_gb", 10) * 1e9
    resp = es.search(index=index, body={
        "size": 5,
        "query": {"range": {"taille": {"gte": threshold_bytes}}},
        "sort": [{"taille": {"order": "desc"}}],
        "_source": ["nom_fichier", "chemin_complet", "taille", "nas_origine"]
    })
    hits = resp["hits"]["hits"]
    if hits:
        files = [h["_source"] for h in hits]
        max_size = hits[0]["_source"]["taille"]
        return {
            "rule": rule["name"],
            "type": rule["type"],
            "message": (
                f"{len(hits)} fichier(s) dépassent {rule['threshold_gb']} Go. "
                f"Plus gros : {hits[0]['_source'].get('nom_fichier', '?')} "
                f"({max_size / 1e9:.1f} Go)"
            ),
            "value": max_size,
            "threshold": threshold_bytes,
            "files": files
        }
    return None


# ─────────────────────────────────────────────────────────
# Envoi d'email
# ─────────────────────────────────────────────────────────

def send_alert_email(email_cfg: dict, triggered: list):
    """Envoie un email récapitulatif si la config email est complète."""
    if not all([
        email_cfg.get("smtp_host"),
        email_cfg.get("smtp_user"),
        email_cfg.get("smtp_password"),
        email_cfg.get("recipient")
    ]):
        logger.info("Email non configuré — envoi ignoré.")
        return

    subject = f"[Catalogue NAS] {len(triggered)} alerte(s) déclenchée(s) — {datetime.now().strftime('%d/%m/%Y %H:%M')}"

    body_lines = ["Rapport d'alertes — Catalogue NAS\n", "=" * 50 + "\n"]
    for alert in triggered:
        body_lines.append(f"\n⚠️  {alert['rule']}")
        body_lines.append(f"   {alert['message']}\n")

    body = "\n".join(body_lines)

    msg = MIMEMultipart()
    msg["From"]    = email_cfg["smtp_user"]
    msg["To"]      = email_cfg["recipient"]
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        with smtplib.SMTP(email_cfg["smtp_host"], email_cfg.get("smtp_port", 587)) as server:
            server.ehlo()
            server.starttls()
            server.login(email_cfg["smtp_user"], email_cfg["smtp_password"])
            server.sendmail(email_cfg["smtp_user"], email_cfg["recipient"], msg.as_string())
        logger.info(f"✓ Email envoyé à {email_cfg['recipient']}")
    except Exception as e:
        logger.error(f"Erreur envoi email : {e}")


# ─────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────

EVALUATORS = {
    "total_size_threshold": eval_total_size_threshold,
    "junk_count_threshold": eval_junk_count_threshold,
    "no_recent_files":      eval_no_recent_files,
    "large_file_appeared":  eval_large_file_appeared,
}


def main():
    parser = argparse.ArgumentParser(description="Évaluateur d'alertes Catalogue NAS")
    parser.add_argument("--config", default="config.yml", help="Chemin vers config.yml")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        logger.error(f"Fichier de config introuvable : {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    alerts_cfg = config.get("alerts", {})
    if not alerts_cfg.get("enabled", False):
        logger.info("Les alertes sont désactivées dans config.yml.")
        print(json.dumps({"triggered": [], "skipped": "alerts disabled"}))
        return

    import os
    es_url = os.environ.get("ES_URL", config["elasticsearch"]["url"])
    index_name = config["elasticsearch"]["index_name"]

    try:
        es = Elasticsearch(es_url, request_timeout=15)
        if not es.ping():
            raise ConnectionError("ES ne répond pas")
    except Exception as e:
        logger.error(f"Impossible de contacter Elasticsearch : {e}")
        sys.exit(1)

    if not es.indices.exists(index=index_name):
        logger.error(f"Index '{index_name}' introuvable.")
        sys.exit(1)

    rules = alerts_cfg.get("rules", [])
    triggered = []

    for rule in rules:
        if not rule.get("enabled", True):
            logger.info(f"Règle ignorée (désactivée) : {rule['name']}")
            continue

        rule_type = rule.get("type")
        evaluator = EVALUATORS.get(rule_type)
        if not evaluator:
            logger.warning(f"Type de règle inconnu : {rule_type}")
            continue

        try:
            result = evaluator(es, index_name, rule)
            if result:
                logger.warning(f"🔔 ALERTE déclenchée : {result['message']}")
                triggered.append(result)
            else:
                logger.info(f"✓ Règle OK : {rule['name']}")
        except Exception as e:
            logger.error(f"Erreur évaluation règle '{rule['name']}' : {e}")

    # Rapport JSON
    report = {
        "generated_at": datetime.now().isoformat(),
        "total_rules": len(rules),
        "triggered_count": len(triggered),
        "triggered": triggered
    }

    script_dir = Path(__file__).parent
    alert_dir  = script_dir / "reports" / "alerts"
    alert_dir.mkdir(parents=True, exist_ok=True)
    filename = alert_dir / f"alert_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    logger.info(f"✓ Rapport alertes sauvegardé : {filename}")

    # Email si configuré et alertes déclenchées
    if triggered:
        send_alert_email(alerts_cfg.get("email", {}), triggered)

    # Sortie JSON pour Flask
    print(json.dumps({**report, "report_file": str(filename)}))
    return report


if __name__ == "__main__":
    main()
