"""Guarded SPARQL tool for the DBpedia agent."""

import os
import re

import requests

ENDPOINT = os.environ.get("DBPEDIA_ENDPOINT", "https://dbpedia.org/sparql")
USER_AGENT = "DBPedia-KGQA-prototype/0.1 (GSoC 2027 prep; github.com/divyanshkulshrestha23)"

UPDATE_KEYWORDS = re.compile(r"\b(INSERT|DELETE|LOAD|CLEAR|DROP|CREATE)\b", re.IGNORECASE)

PROLOGUE = re.compile(
    r"^\s*(?:(?:PREFIX\s+[\w-]*:\s*<[^>]*>|BASE\s*<[^>]*>|#[^\n]*)\s*)*",
    re.IGNORECASE,
)

OUTER_SELECT = re.compile(r"\bSELECT\b(?!\s+(?:DISTINCT|REDUCED)\b)", re.IGNORECASE)

LIMIT_CLAUSE = re.compile(r"\bLIMIT\s+\d+", re.IGNORECASE)


def prepare_query(query: str, limit: int = 100) -> str:
    """Validate and rewrite a query. Raises ValueError if not allowed.

    Rules: only SELECT/ASK; add DISTINCT to the outer SELECT;
    add LIMIT to SELECT queries that have no outer LIMIT.
    """
    if UPDATE_KEYWORDS.search(query):
        raise ValueError("Only read queries (SELECT/ASK) are allowed.")

    body = query[PROLOGUE.match(query).end():]
    words = body.split(maxsplit=1)
    form = words[0].upper() if words else ""

    if form == "ASK":
        return query  # ASK returns true/false: nothing to dedupe or limit
    if form != "SELECT":
        raise ValueError(f"Unsupported query form: {form or 'empty query'}. Use SELECT or ASK.")

    # count=1: only the first (outer) SELECT, so subqueries are left alone.
    query = OUTER_SELECT.sub("SELECT DISTINCT", query, count=1)

    # An outer LIMIT always follows the last "}"; a subquery's LIMIT does not.
    after_last_brace = query[query.rfind("}") + 1:]
    if not LIMIT_CLAUSE.search(after_last_brace):
        query = query.rstrip() + f"\nLIMIT {limit}"

    return query


def _simplify_cell(cell: dict) -> dict:
    """Turn one SPARQL JSON cell into {value, type, datatype?, lang?}.

    Datatype and language tag are kept because DBpedia mixes them within
    one property (e.g. "December 1899"@en next to the integer 1869).
    """
    out = {"value": cell.get("value"), "type": cell.get("type")}
    if "datatype" in cell:
        out["datatype"] = cell["datatype"]
    if "xml:lang" in cell:
        out["lang"] = cell["xml:lang"]
    return out


def run_sparql(query: str, limit: int = 100, timeout: int = 30) -> dict:
    """Run a guarded query. Never raises; errors come back as data."""
    try:
        sent = prepare_query(query, limit)
    except ValueError as e:
        return {"type": "error", "message": str(e), "query_sent": None}

    # Virtuoso's timeout is in milliseconds; requests' is in seconds.
    try:
        resp = requests.get(
            ENDPOINT,
            params={
                "query": sent,
                "format": "application/sparql-results+json",
                "timeout": timeout * 1000,
            },
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": USER_AGENT,
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as e:
        # Virtuoso reports SPARQL syntax errors as HTTP errors, so they land here too.
        return {"type": "error", "message": f"{type(e).__name__}: {str(e)[:300]}", "query_sent": sent}
    except ValueError:
        return {"type": "error", "message": "Endpoint did not return JSON.", "query_sent": sent}

    if "boolean" in data:
        return {"type": "ask", "result": data["boolean"], "query_sent": sent}

    variables = data.get("head", {}).get("vars", [])
    bindings = data.get("results", {}).get("bindings", [])
    rows = [
        {var: _simplify_cell(b[var]) for var in variables if var in b}
        for b in bindings
    ]
    return {"type": "select", "vars": variables, "rows": rows, "total": len(rows), "query_sent": sent}