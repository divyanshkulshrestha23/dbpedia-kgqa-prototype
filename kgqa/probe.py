"""probe_entity tool: list the properties an entity actually has."""

import re

from kgqa.sparql import run_sparql

RESOURCE_PREFIX = "http://dbpedia.org/resource/"

SAFE_URI = re.compile(r'[^<>"{}|\\^`\s]+')
SAFE_KEYWORD = re.compile(r"[A-Za-z0-9 ]+")
DIRECTIONS = ("out", "in")

# Properties that never help answer a question (e.g. on dbr:Delhi_Technological_University).
NOISE_PROPERTIES = [
    "http://dbpedia.org/ontology/wikiPageWikiLink",
    "http://dbpedia.org/property/wikiPageUsesTemplate",
    "http://www.w3.org/2002/07/owl#sameAs",
    "http://www.w3.org/ns/prov#wasDerivedFrom",
]


def build_probe_query(uri: str, keyword: str | None = None, limit: int = 50, direction: str = "out") -> str:
    """Build a query listing an entity's properties.

    direction "out": properties the entity has and their values (<uri> ?p ?o).
    direction "in": properties that point to the entity, each with a count of
    distinct subjects and one example subject (?s ?p <uri>).
    Raises ValueError if uri, keyword or direction is invalid.
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"Direction must be one of {DIRECTIONS}: {direction!r}")
    if not uri.startswith(RESOURCE_PREFIX):
        raise ValueError(f"URI must start with {RESOURCE_PREFIX}: {uri!r}")
    if not SAFE_URI.fullmatch(uri):
        raise ValueError(f"URI contains characters that are not allowed: {uri!r}")

    noise = ", ".join(f"<{p}>" for p in NOISE_PROPERTIES)

    if direction == "out":
        lines = ["SELECT ?p ?o WHERE {", f"  <{uri}> ?p ?o ."]
    else:
        # Grouped, because popular entities have far too many incoming links
        # to list. DISTINCT: the same triple appears in several graphs.
        lines = [
            "SELECT ?p (COUNT(DISTINCT ?s) AS ?count) (SAMPLE(?s) AS ?example) WHERE {",
            f"  ?s ?p <{uri}> .",
        ]
    lines.append(f"  FILTER(?p NOT IN ({noise}))")

    if keyword is not None:
        kw = keyword.strip()
        if not kw or not SAFE_KEYWORD.fullmatch(kw):
            raise ValueError(f"Keyword must contain only letters, digits and spaces: {keyword!r}")
        lines.append(f'  FILTER(CONTAINS(LCASE(STR(?p)), "{kw.lower()}"))')

    if direction == "out":
        lines.append(f"}} LIMIT {limit}")
    else:
        lines += ["}", "GROUP BY ?p", "ORDER BY DESC(?count)", f"LIMIT {limit}"]
    return "\n".join(lines)


def probe_entity(uri: str, keyword: str | None = None, limit: int = 50, direction: str = "out") -> dict:
    """Run the probe. Never raises; errors come back as data."""
    try:
        query = build_probe_query(uri, keyword, limit, direction)
    except ValueError as e:
        return {"type": "error", "message": str(e), "query_sent": None}
    # Known limitation: a keyword like "load" or "drop" passes here but is
    # rejected by run_sparql's read-only guard. Safe, just over-cautious.
    return run_sparql(query, limit=limit)