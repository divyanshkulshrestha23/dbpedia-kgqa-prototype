import json

import kgqa.properties as properties_module
from kgqa.properties import rank_terms, search_properties, tokenize
from scripts.build_ontology_index import rows_to_terms

DBO = "http://dbpedia.org/ontology/"

# Small hand-made index. Labels, comments, domains and ranges of the first
# four entries are taken from the live endpoint (December 2026).
TERMS = [
    {"uri": DBO + "releaseLocation", "kind": "object_property", "label": "release location",
     "comment": "Usually used with releaseDate, particularly for Films.",
     "domain": DBO + "Work", "range": DBO + "Place"},
    {"uri": DBO + "country", "kind": "object_property", "label": "country",
     "comment": "The country where the thing is located.", "domain": None, "range": DBO + "Country"},
    {"uri": DBO + "crosses", "kind": "object_property", "label": "crosses",
     "comment": "", "domain": DBO + "Bridge", "range": DBO + "River"},
    {"uri": DBO + "sisterCollege", "kind": "object_property", "label": "sister college",
     "comment": "", "domain": DBO + "College", "range": DBO + "College"},
    {"uri": DBO + "musicComposer", "kind": "object_property", "label": "music composer",
     "comment": "", "domain": None, "range": None},
    {"uri": DBO + "releaseDate", "kind": "datatype_property", "label": "release date",
     "comment": "", "domain": None, "range": None},
    {"uri": DBO + "Film", "kind": "class", "label": "movie", "comment": "", "domain": None, "range": None},
    {"uri": DBO + "FilmFestival", "kind": "class", "label": "film festival", "comment": "", "domain": None, "range": None},
    {"uri": DBO + "director", "kind": "object_property", "label": "director", "comment": "", "domain": None, "range": None},
    {"uri": DBO + "deputyDirector", "kind": "object_property", "label": "deputy director", "comment": "", "domain": None, "range": None},
    {"uri": DBO + "Country", "kind": "class", "label": "country", "comment": "", "domain": None, "range": None},
]


# ---------- tokenize ----------

def test_tokenize_splits_camel_case():
    assert tokenize("musicComposer") == {"music", "composer"}


def test_tokenize_drops_stopwords_and_folds_plurals():
    assert tokenize("The films of Nolan") == {"film", "nolan"}


# ---------- rank_terms ----------

def test_label_match_ranks_first():
    results = rank_terms("music composer", TERMS)
    assert results[0]["uri"] == DBO + "musicComposer"


def test_plural_matches_name_even_when_label_differs():
    # dbo:Film's English label is "movie", so only its name matches "films".
    results = rank_terms("films", TERMS, kind="class")
    assert results[0]["uri"] == DBO + "Film"


def test_exact_match_beats_longer_label():
    results = rank_terms("director", TERMS, kind="property")
    assert results[0]["uri"] == DBO + "director"


def test_comment_match_counts_but_less_than_label():
    results = rank_terms("release date", TERMS)
    uris = [r["uri"] for r in results]
    assert uris[0] == DBO + "releaseDate"
    assert DBO + "releaseLocation" in uris


def test_kind_filter_class():
    results = rank_terms("country", TERMS, kind="class")
    assert [r["uri"] for r in results] == [DBO + "Country"]


def test_kind_filter_property():
    results = rank_terms("country", TERMS, kind="property")
    assert results[0]["uri"] == DBO + "country"
    assert all(r["kind"] != "class" for r in results)


def test_no_match_gives_empty_list():
    assert rank_terms("spaceship", TERMS) == []


def test_top_k_limits_results():
    assert len(rank_terms("release", TERMS, top_k=1)) == 1


def test_result_fields():
    result = rank_terms("crosses", TERMS)[0]
    assert result["domain"] == DBO + "Bridge"
    assert result["range"] == DBO + "River"
    assert result["score"] > 0


# ---------- search_properties ----------

def use_index(monkeypatch, tmp_path, terms):
    path = tmp_path / "ontology_index.json"
    path.write_text(json.dumps({"built": "2026-12-04", "terms": terms}), encoding="utf-8")
    monkeypatch.setattr(properties_module, "INDEX_PATH", path)


def test_search_uses_index_file(monkeypatch, tmp_path):
    use_index(monkeypatch, tmp_path, TERMS)
    out = search_properties("music composer")
    assert out["type"] == "terms"
    assert out["results"][0]["uri"] == DBO + "musicComposer"


def test_empty_concept_is_an_error():
    assert search_properties("  ")["type"] == "error"


def test_bad_kind_is_an_error():
    assert search_properties("film", kind="relation")["type"] == "error"


def test_missing_index_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(properties_module, "INDEX_PATH", tmp_path / "missing.json")
    out = search_properties("film")
    assert out["type"] == "error"
    assert "build_ontology_index.py" in out["message"]


# ---------- build script ----------

def test_rows_to_terms_converts_and_skips_internal_properties():
    rows = [
        {"term": {"value": DBO + "crosses"}, "label": {"value": "crosses"},
         "domain": {"value": DBO + "Bridge"}, "range": {"value": DBO + "River"}},
        {"term": {"value": DBO + "wikiPageDisambiguates"}, "label": {"value": "Wikipage disambiguates"}},
    ]
    terms = rows_to_terms(rows, "object_property")
    assert terms == [{"uri": DBO + "crosses", "kind": "object_property", "label": "crosses",
                      "comment": "", "domain": DBO + "Bridge", "range": DBO + "River"}]
