"""
migrate_add_tags.py
-------------------
Ajoute le champ `tags` (type: keyword, multi-value) au mapping ES.
Opération non-destructive : ES permet l'ajout de champs sans réindexer.
À lancer UNE FOIS avant de déployer la version avec la Feature 4 Tags.

Usage:
    python migrate_add_tags.py
    python migrate_add_tags.py --config path/to/config.yml
"""
import sys
import yaml
import logging
import argparse
from pathlib import Path
from elasticsearch import Elasticsearch, exceptions as es_exceptions

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("MIGRATE_TAGS")


def main():
    parser = argparse.ArgumentParser(description="Ajoute le champ tags au mapping Elasticsearch")
    parser.add_argument("--config", default="config.yml", help="Chemin vers config.yml")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        logger.error(f"Fichier de config introuvable : {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    es_url = config["elasticsearch"]["url"]
    index_name = config["elasticsearch"]["index_name"]

    logger.info(f"Connexion à Elasticsearch : {es_url}")
    es = Elasticsearch(es_url, request_timeout=15)

    # Vérifier que l'index existe
    try:
        if not es.indices.exists(index=index_name):
            logger.warning(
                f"L'index '{index_name}' n'existe pas encore. "
                "Il sera créé avec le champ tags lors du prochain run de indexer.py. "
                "Aucune migration nécessaire."
            )
            return
    except es_exceptions.ConnectionError:
        logger.error("Impossible de contacter Elasticsearch. Est-il démarré ?")
        sys.exit(1)

    # Vérifier si le champ tags existe déjà
    mapping = es.indices.get_mapping(index=index_name)
    props = mapping[index_name]["mappings"].get("properties", {})
    if "tags" in props:
        logger.info(f"✓ Le champ 'tags' existe déjà dans l'index '{index_name}'. Rien à faire.")
        return

    # Ajouter le champ tags
    logger.info(f"Ajout du champ 'tags' (keyword) à l'index '{index_name}'...")
    try:
        es.indices.put_mapping(
            index=index_name,
            body={
                "properties": {
                    "tags": {"type": "keyword"}
                }
            }
        )
        logger.info(f"✓ Champ 'tags' ajouté avec succès à l'index '{index_name}'.")
    except Exception as e:
        logger.error(f"Erreur lors de la mise à jour du mapping : {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
