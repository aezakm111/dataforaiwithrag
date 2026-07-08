import requests
import logging
from config import PHAETON_URL, PHAETON_GUID, PHAETON_KEY

logger = logging.getLogger(__name__)


def search_by_article(article: str) -> list:
    try:
        resp = requests.get(
            PHAETON_URL,
            params={
                "Article":  article,
                "UserGuid": PHAETON_GUID,
                "ApiKey":   PHAETON_KEY,
            },
            timeout=10
        )
        data = resp.json()
        if data.get("IsError"):
            return []
        return data.get("Items", [])
    except Exception as e:
        logger.error(f"Phaeton search_by_article error: {e}")
        return []

def search_with_analogs(article: str, brand: str) -> list:
    try:
        resp = requests.get(
            PHAETON_URL,
            params=[
                ("Article",        article),
                ("Brand",          brand),
                ("Sources[]",      "1"),
                ("Sources[]",      "2"),
                # ("Sources[]",      "3"),
                ("includeAnalogs", "true"),
                ("UserGuid",       PHAETON_GUID),
                ("ApiKey",         PHAETON_KEY),
            ],
            timeout=8
        )
        data = resp.json()
        if data.get("IsError"):
            return []
        return data.get("Items", [])
    except Exception as e:
        logger.error(f"Phaeton search_with_analogs error: {e}")
        return []


def get_name_by_article(article: str) -> dict:
    try:
        items = search_by_article(article)
        if not items:
            return {}
        item = items[0]
        return {
            "brand":      (item.get("Brand") or "").strip(),
            "article":    (item.get("Article") or article).strip(),
            "normalized": (item.get("Name") or "").strip(),
            "using": (item.get("Using") or "").strip(),
        }
    except Exception as e:
        logger.error(f"Phaeton get_name error: {e}")
        return {}