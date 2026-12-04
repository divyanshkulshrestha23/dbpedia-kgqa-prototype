import pytest

from kgqa.sparql import prepare_query

# DB26 gold query 27: note the "#" inside <...rdf-syntax-ns#type>.
Q27 = """SELECT DISTINCT ?uri
WHERE
{
  ?uri <http://dbpedia.org/property/music> <http://dbpedia.org/resource/Ennio_Morricone> .
  ?uri <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://dbpedia.org/ontology/Film> .
}"""

# DB26 gold query 2: a nested SELECT (subquery) plus an outer LIMIT 1.
Q2 = """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?actor
WHERE {
  {
    SELECT ?actor ((FLOOR(?year/10)*10) AS ?decade) ?film
    WHERE {
      ?film a dbo:Film ;
            dbo:starring ?actor ;
            dbo:releaseDate ?date .
      BIND (xsd:integer(SUBSTR(STR(?date),1,4)) AS ?year)
    }
  }
}
GROUP BY ?actor ?decade
ORDER BY DESC(COUNT(DISTINCT ?film))
LIMIT 1"""


def test_rejects_insert():
    with pytest.raises(ValueError):
        prepare_query("INSERT DATA { <http://ex.org/a> <http://ex.org/b> <http://ex.org/c> }")


def test_rejects_delete():
    with pytest.raises(ValueError):
        prepare_query("DELETE WHERE { ?s ?p ?o }")


def test_rejects_construct():
    with pytest.raises(ValueError):
        prepare_query("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }")


def test_rejects_empty():
    with pytest.raises(ValueError):
        prepare_query(" ")


def test_adds_distinct():
    out = prepare_query("SELECT ?x WHERE { ?x ?p ?o }")
    assert "SELECT DISTINCT ?x" in out


def test_does_not_double_distinct():
    out = prepare_query("SELECT DISTINCT ?x WHERE { ?x ?p ?o }")
    assert out.count("DISTINCT") == 1


def test_lowercase_select():
    out = prepare_query("select ?x where { ?x ?p ?o }")
    assert "SELECT DISTINCT ?x" in out


def test_adds_limit():
    out = prepare_query("SELECT ?x WHERE { ?x ?p ?o }")
    assert out.endswith("LIMIT 100")


def test_keeps_existing_limit():
    out = prepare_query("SELECT ?x WHERE { ?x ?p ?o } LIMIT 5")
    assert out.endswith("LIMIT 5")
    assert "LIMIT 100" not in out


def test_ask_unchanged():
    query = "ASK { ?s ?p ?o }"
    assert prepare_query(query) == query


def test_prefix_and_comment_lines():
    query = """# Q5 - cities in India
PREFIX dbo: <http://dbpedia.org/ontology/>
SELECT ?c WHERE { ?c a dbo:City }"""
    out = prepare_query(query)
    assert "SELECT DISTINCT ?c" in out


def test_q27_gold_hash_in_iri():
    out = prepare_query(Q27)  # must not raise
    assert out.count("DISTINCT") == 1
    assert out.endswith("LIMIT 100")


def test_q2_nested_select():
    out = prepare_query(Q2)
    # Only the outer SELECT gets DISTINCT; the subquery's SELECT is left alone.
    assert out.count("SELECT DISTINCT") == 1
    assert "SELECT ?actor ((FLOOR" in out
    # The query already has an outer LIMIT 1, so no LIMIT 100 is added.
    assert out.endswith("LIMIT 1")
    assert "LIMIT 100" not in out


def test_delete_word_in_iri_is_rejected():
    # Known weakness: a harmless query that mentions the resource "Delete"
    # is rejected. Over-blocking is the safe direction, so we accept it.
    with pytest.raises(ValueError):
        prepare_query("SELECT ?x WHERE { <http://dbpedia.org/resource/Delete> ?p ?x }")