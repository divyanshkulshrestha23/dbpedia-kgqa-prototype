import pytest
import requests

import kgqa.lookup as lookup_module
from kgqa.lookup import build_label_query, lookup_entity, parse_label_rows, parse_lookup_response
from kgqa.sparql import prepare_query


@pytest.fixture(autouse=True)
def lookup_enabled(monkeypatch):
    """Tests assume Lookup is on, even if DBPEDIA_SKIP_LOOKUP is set in the shell."""
    monkeypatch.setattr(lookup_module, "SKIP_LOOKUP", False)

BERLIN = "http://dbpedia.org/resource/Berlin"
TENNIS_BORUSSIA = "http://dbpedia.org/resource/Tennis_Borussia_Berlin"

# Trimmed from a real Lookup reply for "Berlin". The second result has no
# typeName on purpose, to check that missing fields are handled.
SAMPLE = {"docs": [
    {"score": ["45709.703"], "refCount": ["4685"],
     "resource": [BERLIN],
     "label": ["<B>Berlin</B>"],
     "typeName": ["Settlement", "City", "Place", "PopulatedPlace", "Location"]},
    {"score": ["15440.989"], "refCount": ["812"],
     "resource": [TENNIS_BORUSSIA],
     "label": ["Tennis Borussia <B>Berlin</B>"]},
]}


class FakeResponse:
    """Stands in for a requests.Response in offline tests."""

    def __init__(self, data, status_code=200, valid_json=True):
        self.data = data
        self.status_code = status_code
        self.valid_json = valid_json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Server Error")

    def json(self):
        if not self.valid_json:
            raise ValueError("not JSON")
        return self.data


# ---------- parse_lookup_response ----------

def test_uris_in_api_order():
    results = parse_lookup_response(SAMPLE)
    assert [r["uri"] for r in results] == [BERLIN, TENNIS_BORUSSIA]


def test_highlight_tags_are_stripped():
    results = parse_lookup_response(SAMPLE)
    assert results[0]["label"] == "Berlin"
    assert results[1]["label"] == "Tennis Borussia Berlin"


def test_ref_count_is_an_int():
    results = parse_lookup_response(SAMPLE)
    assert results[0]["ref_count"] == 4685


def test_types_are_kept():
    results = parse_lookup_response(SAMPLE)
    assert "City" in results[0]["types"]


def test_missing_type_name_gives_empty_list():
    results = parse_lookup_response(SAMPLE)
    assert results[1]["types"] == []


def test_empty_reply_gives_empty_list():
    assert parse_lookup_response({}) == []


def test_doc_without_resource_is_skipped():
    assert parse_lookup_response({"docs": [{"label": ["x"]}]}) == []


def test_html_entities_are_unescaped():
    data = {"docs": [{"resource": ["http://dbpedia.org/resource/AT&T"], "label": ["AT&amp;T"]}]}
    assert parse_lookup_response(data)[0]["label"] == "AT&T"


def test_malformed_ref_count_becomes_zero():
    data = {"docs": [{"resource": [BERLIN], "refCount": ["n/a"]}]}
    assert parse_lookup_response(data)[0]["ref_count"] == 0


# ---------- build_label_query / parse_label_rows (fallback) ----------

def test_label_query_uses_exact_english_label():
    q = build_label_query("Berlin")
    assert '?s rdfs:label "Berlin"@en' in q


def test_label_query_skips_categories():
    q = build_label_query("Berlin")
    assert '!STRSTARTS(STR(?s), "http://dbpedia.org/resource/Category:")' in q


def test_label_query_escapes_quotes_and_backslashes():
    q = build_label_query('Say "Hi" \\o/')
    assert 'Say \\"Hi\\" \\\\o/' in q


def test_label_query_rejects_newline():
    with pytest.raises(ValueError):
        build_label_query("Berlin\n} DROP")


def test_label_query_passes_the_sparql_guard():
    sent = prepare_query(build_label_query("Berlin"))
    assert "SELECT DISTINCT ?entity ?type" in sent


def test_label_rows_grouped_per_entity():
    rows = [
        {"entity": {"value": BERLIN}, "type": {"value": "http://dbpedia.org/ontology/City"}},
        {"entity": {"value": BERLIN}, "type": {"value": "http://dbpedia.org/ontology/Place"}},
        {"entity": {"value": TENNIS_BORUSSIA}},
    ]
    results = parse_label_rows(rows, "Berlin")
    assert [r["uri"] for r in results] == [BERLIN, TENNIS_BORUSSIA]
    assert results[0]["types"] == ["City", "Place"]
    assert results[1]["types"] == []
    assert results[0]["ref_count"] is None


# ---------- lookup_entity (network replaced with fakes) ----------

def fake_sparql_rows(*args, **kwargs):
    return {"type": "select", "vars": ["entity", "type"], "total": 1, "query_sent": "...",
            "rows": [{"entity": {"value": BERLIN}, "type": {"value": "http://dbpedia.org/ontology/City"}}]}


def fake_sparql_error(*args, **kwargs):
    return {"type": "error", "message": "ReadTimeout: simulated", "query_sent": "..."}


def fail_if_called(*args, **kwargs):
    raise AssertionError("SPARQL fallback should not run when Lookup works")


def lookup_times_out(*args, **kwargs):
    raise requests.exceptions.ConnectTimeout("simulated")


def test_empty_name_is_an_error():
    out = lookup_entity("   ")
    assert out["type"] == "error"


def test_successful_lookup_skips_fallback(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse(SAMPLE))
    monkeypatch.setattr(lookup_module, "run_sparql", fail_if_called)
    out = lookup_entity("  Berlin ")
    assert out["type"] == "entities"
    assert out["source"] == "lookup"
    assert out["query"] == "Berlin"
    assert out["results"][0]["uri"] == BERLIN


def test_timeout_falls_back_to_label_search(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lookup_times_out)
    monkeypatch.setattr(lookup_module, "run_sparql", fake_sparql_rows)
    out = lookup_entity("Berlin")
    assert out["type"] == "entities"
    assert out["source"] == "sparql_label"
    assert out["results"][0]["uri"] == BERLIN
    assert out["lookup_error"].startswith("ConnectTimeout")


def test_http_error_falls_back_to_label_search(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse({}, status_code=500))
    monkeypatch.setattr(lookup_module, "run_sparql", fake_sparql_rows)
    out = lookup_entity("Berlin")
    assert out["source"] == "sparql_label"
    assert "HTTPError" in out["lookup_error"]


def test_non_json_reply_falls_back(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse({}, valid_json=False))
    monkeypatch.setattr(lookup_module, "run_sparql", fake_sparql_rows)
    out = lookup_entity("Berlin")
    assert out["source"] == "sparql_label"
    assert out["lookup_error"] == "Lookup did not return JSON."


def test_skip_flag_skips_lookup(monkeypatch):
    def fail_get(*args, **kwargs):
        raise AssertionError("Lookup should not be called when skipping is on")

    monkeypatch.setattr(lookup_module, "SKIP_LOOKUP", True)
    monkeypatch.setattr(lookup_module.requests, "get", fail_get)
    monkeypatch.setattr(lookup_module, "run_sparql", fake_sparql_rows)
    out = lookup_entity("Berlin")
    assert out["source"] == "sparql_label"
    assert out["results"][0]["uri"] == BERLIN
    assert "lookup_error" not in out


def test_both_failing_reports_both_errors(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lookup_times_out)
    monkeypatch.setattr(lookup_module, "run_sparql", fake_sparql_error)
    out = lookup_entity("Berlin")
    assert out["type"] == "error"
    assert "ConnectTimeout" in out["message"]
    assert "ReadTimeout" in out["message"]


def test_request_parameters(monkeypatch):
    captured = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        captured.update(url=url, params=params, timeout=timeout)
        return FakeResponse(SAMPLE)

    monkeypatch.setattr(lookup_module.requests, "get", fake_get)
    lookup_entity("Berlin", max_results=3, timeout=7)
    assert captured["url"] == lookup_module.LOOKUP_ENDPOINT
    assert captured["params"] == {"query": "Berlin", "format": "JSON", "maxResults": 3}
    assert captured["timeout"] == 7
