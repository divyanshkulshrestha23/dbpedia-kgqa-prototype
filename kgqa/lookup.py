"""lookup_entity tool: find DBpedia resources by name (entity linking)."""

import html
import os
import re

import requests

from kgqa.sparql import USER_AGENT, run_sparql

LOOKUP_ENDPOINT = os.environ.get("DBPEDIA_LOOKUP_ENDPOINT", "https://lookup.dbpedia.org/api/search")
SKIP_LOOKUP = os.environ.get("DBPEDIA_SKIP_LOOKUP") == "1"

HIGHLIGHT_TAGS = re.compile(r"</?b>", re.IGNORECASE)
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")

RESOURCE_PREFIX = "http://dbpedia.org/resource/"
CATEGORY_PREFIX = "http://dbpedia.org/resource/Category:"
ONTOLOGY_PREFIX = "http://dbpedia.org/ontology/"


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


def build_label_query(name: str) -> str:
    """SPARQL that finds resources whose English label is exactly `name`.

    Redirect pages are followed to their target; disambiguation pages and
    Wikipedia categories are skipped. Raises ValueError if the name contains control characters.
    """
    if CONTROL_CHARS.search(name):
        raise ValueError(f"Name contains control characters: {name!r}")
    escaped = name.replace("\\", "\\\\").replace('"', '\\"')
    return "\n".join([
        "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>",
        "PREFIX dbo: <http://dbpedia.org/ontology/>",
        "SELECT ?entity ?type WHERE {",
        f'  ?s rdfs:label "{escaped}"@en .',
        f'  FILTER(STRSTARTS(STR(?s), "{RESOURCE_PREFIX}"))',
        f'  FILTER(!STRSTARTS(STR(?s), "{CATEGORY_PREFIX}"))',
        "  FILTER NOT EXISTS { ?s dbo:wikiPageDisambiguates ?d }",
        "  OPTIONAL { ?s dbo:wikiPageRedirects ?r }",
        "  BIND(COALESCE(?r, ?s) AS ?entity)",
        "  OPTIONAL {",
        "    ?entity a ?type .",
        f'    FILTER(STRSTARTS(STR(?type), "{ONTOLOGY_PREFIX}"))',
        "  }",
        "}",
    ])


def parse_label_rows(rows: list[dict], name: str) -> list[dict]:
    """Group (entity, type) rows into one result per entity, in first-seen order."""
    results = {}
    for row in rows:
        uri = row.get("entity", {}).get("value")
        if not uri:
            continue
        entry = results.setdefault(uri, {"uri": uri, "label": name, "types": [], "ref_count": None})
        type_uri = row.get("type", {}).get("value")
        if type_uri:
            type_name = type_uri.removeprefix(ONTOLOGY_PREFIX)
            if type_name not in entry["types"]:
                entry["types"].append(type_name)
    return list(results.values())


def label_search(name: str, max_results: int = 5) -> dict:
    """Fallback entity search via SPARQL. Never raises."""
    try:
        query = build_label_query(name)
    except ValueError as e:
        return {"type": "error", "message": str(e)}
    out = run_sparql(query, limit=200)
    if out["type"] != "select":
        return {"type": "error", "message": out.get("message", "Unexpected SPARQL result.")}
    results = parse_label_rows(out["rows"], name)[:max_results]
    return {"type": "entities", "query": name, "source": "sparql_label", "results": results}


def _lookup_api(name: str, max_results: int, timeout: int) -> dict:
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
    return {"type": "entities", "query": name, "source": "lookup", "results": parse_lookup_response(data)}


def lookup_entity(name: str, max_results: int = 5, timeout: int = 15) -> dict:
    """Find DBpedia resources by name. Never raises; errors come back as data.

    Tries DBpedia Lookup first and falls back to an exact-label SPARQL
    search if Lookup fails (it is unreachable from some networks).
    Set DBPEDIA_SKIP_LOOKUP=1 to skip Lookup and use only the label search.
    """
    name = name.strip()
    if not name:
        return {"type": "error", "message": "Cannot look up an empty name."}

    if SKIP_LOOKUP:
        return label_search(name, max_results)

    primary = _lookup_api(name, max_results, timeout)
    if primary["type"] == "entities":
        return primary

    fallback = label_search(name, max_results)
    if fallback["type"] == "entities":
        fallback["lookup_error"] = primary["message"]
        return fallback
    return {
        "type": "error",
        "message": f"Lookup failed ({primary['message']}); label search failed ({fallback['message']}).",
    }
