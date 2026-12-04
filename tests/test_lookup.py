import requests

import kgqa.lookup as lookup_module
from kgqa.lookup import lookup_entity, parse_lookup_response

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


# ---------- lookup_entity (network replaced with fakes) ----------

def test_empty_name_is_an_error():
    out = lookup_entity("   ")
    assert out["type"] == "error"


def test_successful_lookup(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse(SAMPLE))
    out = lookup_entity("  Berlin ")
    assert out["type"] == "entities"
    assert out["query"] == "Berlin"
    assert out["results"][0]["uri"] == BERLIN


def test_timeout_becomes_error(monkeypatch):
    def fake_get(*args, **kwargs):
        raise requests.exceptions.ConnectTimeout("simulated")

    monkeypatch.setattr(lookup_module.requests, "get", fake_get)
    out = lookup_entity("Berlin")
    assert out["type"] == "error"
    assert "ConnectTimeout" in out["message"]


def test_http_error_becomes_error(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse({}, status_code=500))
    out = lookup_entity("Berlin")
    assert out["type"] == "error"
    assert "HTTPError" in out["message"]


def test_non_json_reply_becomes_error(monkeypatch):
    monkeypatch.setattr(lookup_module.requests, "get", lambda *args, **kwargs: FakeResponse({}, valid_json=False))
    out = lookup_entity("Berlin")
    assert out == {"type": "error", "message": "Lookup did not return JSON."}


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