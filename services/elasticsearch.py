import requests
import logging
import urllib3
from config import ES_URL, ES_USER, ES_PASS, ES_INDEX

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logger = logging.getLogger(__name__)


def search(query: str, vin: str = None, size: int = 10) -> list:
    must = [
        {
            "multi_match": {
                "query":                query,
                "fields": ["normalized^3", "all_fields_mean_same^3", "info_in_api^2", "main.search_information^2", "text_for_search"],
                "type":                "best_fields",
                "fuzziness":           "AUTO",
                "minimum_should_match": "70%"
            }
        }
    ]
    should = []
    if vin:
        should.append({"match": {"vin": {"query": vin, "fuzziness": "AUTO"}}})

    body = {"size": size, "query": {"bool": {"must": must, "should": should}}}
    try:
        resp = requests.post(
            f"{ES_URL}/{ES_INDEX}/_search",
            json=body,
            auth=(ES_USER, ES_PASS),
            verify=False,
            timeout=10
        )
        data      = resp.json()
        hits_data = data.get("hits", {})
        max_score = hits_data.get("max_score") or 0
        if max_score < 2.0:
            return []
        return [h["_source"] for h in hits_data.get("hits", [])]
    except Exception as e:
        logger.error(f"ES search error: {e}")
        return []


def bulk_upload(records: list, index: str) -> bool:
    import json
    requests.delete(f"{ES_URL}/{index}", auth=(ES_USER, ES_PASS), verify=False)

    lines = []
    for rec in records:
        meta = json.dumps({"index": {"_index": index}})
        doc  = json.dumps(rec, ensure_ascii=False)
        lines.append(meta + "\n" + doc)

    resp = requests.post(
        f"{ES_URL}/_bulk",
        headers={"Content-Type": "application/x-ndjson"},
        data=("\n".join(lines) + "\n").encode("utf-8"),
        auth=(ES_USER, ES_PASS),
        verify=False,
        timeout=60
    )
    result = resp.json()
    return not result.get("errors", True)