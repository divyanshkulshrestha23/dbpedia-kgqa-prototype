"""lookup_entity tool: find DBpedia resources by name (entity linking)."""

import html
import os
import re

import requests

from kgqa.sparql import USER_AGENT

LOOKUP_ENDPOINT = os.environ.get("DBPEDIA_LOOKUP_ENDPOINT", "https://lookup.dbpedia.org/api/search")

HIGHLIGHT_TAGS = re.compile(r"</?b>", re.IGNORECASE)


def _first(values, default=None):
    """Lookup wraps every field in a list; return its first item."""
    if values:
        return values[0]
    return default


def parse_lookup_response(data: dict) -> list[dict]:
    """Turn a Lookup JSON reply into [{uri, label, types, ref_count}, ...]."""
    results = []
    for doc in data.get("docs", []):
        uri = _first(doc.get("resource"))
        if not uri:
            continue
        raw_label = _first(doc.get("label"), "")
        label = html.unescape(HIGHLIGHT_TAGS.sub("", raw_label))
        types = doc.get("typeName", [])
        try:
            ref_count = int(_first(doc.get("refCount"), "0"))
        except ValueError:
            ref_count = 0
        results.append({"uri": uri, "label": label, "types": types, "ref_count": ref_count})
    return results


def lookup_entity(name: str, max_results: int = 5, timeout: int = 15) -> dict:
    """Search DBpedia Lookup. Never raises; errors come back as data."""
    name = name.strip()
    if not name:
        return {"type": "error", "message": "Cannot look up an empty name."}

    try:
        resp = requests.get(
            LOOKUP_ENDPOINT,
            params={"query": name, "format": "JSON", "maxResults": max_results},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as e:
        return {"type": "error", "message": f"{type(e).__name__}: {str(e)[:300]}"}
    except ValueError:
        return {"type": "error", "message": "Lookup did not return JSON."}

    return {"type": "entities", "query": name, "results": parse_lookup_response(data)}