"""Build data/ontology_index.json from the DBpedia SPARQL endpoint.

Run from the repository root:  python scripts/build_ontology_index.py
"""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kgqa.properties import DEFAULT_INDEX  # noqa: E402
from kgqa.sparql import ENDPOINT, run_sparql  # noqa: E402

KIND_CLASSES = {
    "class": "owl:Class",
    "object_property": "owl:ObjectProperty",
    "datatype_property": "owl:DatatypeProperty",
}

# Internal bookkeeping properties that never answer a question.
SKIP_PREFIX = "http://dbpedia.org/ontology/wikiPage"

QUERY_TEMPLATE = """PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?term (SAMPLE(?l) AS ?label) (SAMPLE(?c) AS ?comment)
       (SAMPLE(?d) AS ?domain) (SAMPLE(?r) AS ?range)
WHERE {{
  ?term a {owl_class} ; rdfs:label ?l .
  FILTER(STRSTARTS(STR(?term), "http://dbpedia.org/ontology/"))
  FILTER(lang(?l) = "en")
  OPTIONAL {{ ?term rdfs:comment ?c . FILTER(lang(?c) = "en") }}
  OPTIONAL {{ ?term rdfs:domain ?d }}
  OPTIONAL {{ ?term rdfs:range ?r }}
}}
GROUP BY ?term"""


def rows_to_terms(rows: list[dict], kind: str) -> list[dict]:
    """Convert SPARQL rows into index entries, skipping internal properties."""
    terms = []
    for row in rows:
        uri = row["term"]["value"]
        if uri.startswith(SKIP_PREFIX):
            continue
        terms.append({
            "uri": uri,
            "kind": kind,
            "label": row.get("label", {}).get("value", ""),
            "comment": row.get("comment", {}).get("value", ""),
            "domain": row.get("domain", {}).get("value"),
            "range": row.get("range", {}).get("value"),
        })
    return terms


def main() -> int:
    terms = []
    for kind, owl_class in KIND_CLASSES.items():
        out = run_sparql(QUERY_TEMPLATE.format(owl_class=owl_class), limit=5000, timeout=90)
        if out["type"] != "select":
            print(f"{kind}: failed: {out.get('message')}", file=sys.stderr)
            return 1
        kind_terms = rows_to_terms(out["rows"], kind)
        print(f"{kind}: {len(kind_terms)} terms")
        terms.extend(kind_terms)

    terms.sort(key=lambda t: t["uri"])
    DEFAULT_INDEX.parent.mkdir(parents=True, exist_ok=True)
    with open(DEFAULT_INDEX, "w", encoding="utf-8") as f:
        json.dump({"built": date.today().isoformat(), "endpoint": ENDPOINT, "terms": terms},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Wrote {len(terms)} terms to {DEFAULT_INDEX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
