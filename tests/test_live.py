import pytest

from kgqa.sparql import run_sparql

Q5 = """PREFIX dbo: <http://dbpedia.org/ontology/>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT ?kingdom
        WHERE {
          {
            SELECT ?species ?kingdom
            WHERE {
              ?species a dbo:Species ;
                      dbo:conservationStatus ?status ;
                      dbo:kingdom ?kingdom .
              FILTER (regex(str(?status), "Endangered|Critically endangered", "i"))
            }
          }
        }
        GROUP BY ?kingdom
        ORDER BY DESC(COUNT(DISTINCT ?species))
        LIMIT 3"""


Q5_NO_DISTINCT = """PREFIX dbo: <http://dbpedia.org/ontology/>
PREFIX dbr: <http://dbpedia.org/resource/>
SELECT ?city ?pop WHERE {
  ?city a dbo:City ; dbo:country dbr:India ; dbo:populationTotal ?pop .
} ORDER BY DESC(?pop) LIMIT 10"""


def test_india_capital():
    out = run_sparql("SELECT ?c WHERE { <http://dbpedia.org/resource/India> <http://dbpedia.org/ontology/capital> ?c }")
    assert out['type'] == 'select', out
    capitals =[row["c"]["value"] for row in out["rows"]]
    assert "http://dbpedia.org/resource/New_Delhi" in capitals


def test_mumbai_no_duplicates():
    out = run_sparql(Q5_NO_DISTINCT)
    assert out["type"] == "select", out
    assert "SELECT DISTINCT" in out["query_sent"]
    cities = [row["city"]["value"] for row in out["rows"]]
    assert "http://dbpedia.org/resource/Mumbai" in cities
    assert len(cities) == len(set(cities))