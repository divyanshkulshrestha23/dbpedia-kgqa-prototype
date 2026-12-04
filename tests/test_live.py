import pytest

from kgqa.sparql import run_sparql
from kgqa.probe import probe_entity
from kgqa.lookup import lookup_entity

NETWORK_ERRORS = ("ConnectTimeout", "ConnectionError", "ReadTimeout")


def skip_if_unreachable(out):
    """Skip (not fail) when the service could not be reached at all."""
    if out["type"] == "error" and out["message"].startswith(NETWORK_ERRORS):
        pytest.skip(f"Service unreachable: {out['message'][:80]}")


Q5_NO_DISTINCT = """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
SELECT ?city ?pop WHERE {
  ?city a dbo:City ; dbo:country dbr:India ; dbo:populationTotal ?pop .
} ORDER BY DESC(?pop) LIMIT 10"""


def test_india_capital():
    out = run_sparql("SELECT ?c WHERE { <http://dbpedia.org/resource/India> <http://dbpedia.org/ontology/capital> ?c }")
    skip_if_unreachable(out)
    assert out["type"] == "select", out
    capitals = [row["c"]["value"] for row in out["rows"]]
    assert "http://dbpedia.org/resource/New_Delhi" in capitals


def test_mumbai_no_duplicates():
    out = run_sparql(Q5_NO_DISTINCT)
    skip_if_unreachable(out)
    assert out["type"] == "select", out
    assert "SELECT DISTINCT" in out["query_sent"]
    cities = [row["city"]["value"] for row in out["rows"]]
    assert "http://dbpedia.org/resource/Mumbai" in cities
    assert len(cities) == len(set(cities))


def test_probe_dtu_city_shows_dbo_and_dbp():
    out = probe_entity("http://dbpedia.org/resource/Delhi_Technological_University", "city")
    skip_if_unreachable(out)
    assert out["type"] == "select", out
    props = [row["p"]["value"] for row in out["rows"]]
    assert "http://dbpedia.org/ontology/city" in props
    assert "http://dbpedia.org/property/city" in props


def test_lookup_berlin():
    out = lookup_entity("Berlin", max_results=3)
    skip_if_unreachable(out)
    assert out["type"] == "entities", out
    assert "http://dbpedia.org/resource/Berlin" in [r["uri"] for r in out["results"]]
