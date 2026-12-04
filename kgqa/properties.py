"""search_properties tool: match a concept to DBpedia ontology classes and properties."""

import json
import os
import re
from functools import lru_cache
from pathlib import Path

DEFAULT_INDEX = Path(__file__).resolve().parent.parent / "data" / "ontology_index.json"
INDEX_PATH = Path(os.environ.get("ONTOLOGY_INDEX", DEFAULT_INDEX))

KINDS = {
    "class": {"class"},
    "property": {"object_property", "datatype_property"},
    None: {"class", "object_property", "datatype_property"},
}

STOPWORDS = {"a", "an", "and", "by", "for", "in", "is", "of", "on", "the", "to", "was", "what", "which", "who"}

LABEL_WEIGHT = 3
NAME_WEIGHT = 2
COMMENT_WEIGHT = 1
EXACT_MATCH_BONUS = 5
COMMENT_PREVIEW = 200


def _stem(word: str) -> str:
    """Very light plural folding, so "films" matches "film"."""
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def tokenize(text: str) -> set[str]:
    """Lowercase word stems, with camelCase split ("musicComposer" -> music, composer)."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "")
    words = re.findall(r"[a-z0-9]+", spaced.lower())
    return {_stem(w) for w in words if w not in STOPWORDS}


def local_name(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def score_term(query_tokens: set[str], term: dict) -> int:
    label_tokens = tokenize(term.get("label", ""))
    name_tokens = tokenize(local_name(term["uri"]))
    score = (
        LABEL_WEIGHT * len(query_tokens & label_tokens)
        + NAME_WEIGHT * len(query_tokens & name_tokens)
        + COMMENT_WEIGHT * len(query_tokens & tokenize(term.get("comment", "")))
    )
    # Bonus when the concept is exactly the label or the name (after stemming),
    # e.g. "films" -> dbo:Film, whose English label is "movie".
    if query_tokens and query_tokens in (label_tokens, name_tokens):
        score += EXACT_MATCH_BONUS
    return score


def rank_terms(concept: str, terms: list[dict], kind: str | None = None, top_k: int = 5) -> list[dict]:
    """Return the top_k terms for a concept, best first. Pure function."""
    query_tokens = tokenize(concept)
    allowed = KINDS[kind]
    scored = []
    for term in terms:
        if term["kind"] not in allowed:
            continue
        score = score_term(query_tokens, term)
        if score > 0:
            scored.append((score, term))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["uri"]))
    results = []
    for score, term in scored[:top_k]:
        results.append({
            "uri": term["uri"],
            "kind": term["kind"],
            "label": term.get("label", ""),
            "comment": term.get("comment", "")[:COMMENT_PREVIEW],
            "domain": term.get("domain"),
            "range": term.get("range"),
            "score": score,
        })
    return results


@lru_cache(maxsize=4)
def _load_terms(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["terms"]


def load_index() -> list[dict]:
    """Load (and cache) the terms from the index file at INDEX_PATH."""
    return _load_terms(str(INDEX_PATH))


def search_properties(concept: str, kind: str | None = None, top_k: int = 5) -> dict:
    """Find ontology terms for a concept. Never raises; errors come back as data.

    kind: "class", "property", or None for both.
    """
    concept = concept.strip()
    if not concept:
        return {"type": "error", "message": "Cannot search for an empty concept."}
    if kind not in KINDS:
        return {"type": "error", "message": f"kind must be 'class', 'property' or None, not {kind!r}."}
    try:
        terms = load_index()
    except (OSError, ValueError, KeyError) as e:
        return {
            "type": "error",
            "message": f"Ontology index not available ({type(e).__name__}). "
                       "Run: python scripts/build_ontology_index.py",
        }
    return {"type": "terms", "concept": concept, "results": rank_terms(concept, terms, kind, top_k)}
