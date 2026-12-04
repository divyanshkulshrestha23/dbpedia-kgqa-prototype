# DBpedia KGQA prototype

A small tool-calling agent for answering natural-language questions over DBpedia with SPARQL, built while preparing for GSoC 2027 ("Agentic Question Answering over DBpedia").

## Status
- [x] `run_sparql`: guarded SPARQL tool (read-only check, adds DISTINCT/LIMIT, timeouts, never raises, keeps datatypes and language tags)
- [ ] `probe_entity`: list an entity's actual properties (dbo: vs dbp:)
- [ ] `lookup_entity`: entity linking via DBpedia Lookup
- [ ] `search_properties`: retrieval over the DBpedia ontology
- [ ] LangGraph agent + evaluation on Text2SPARQL DB26 (set-based P/R/F1)

## Why these guards
Findings from running queries on https://dbpedia.org/sparql (December 2026):
- Facts appear in several Live graphs, so queries without DISTINCT return duplicate rows that also consume LIMIT.
- dbo: and dbp: versions of a property can return different answer sets (e.g. Ennio Morricone films: `dbp:music` 297 vs `dbo:musicComposer` 321).
- Literals mix datatypes (e.g. "December 1899"@en vs integer 1869), which affects ORDER BY.

## Run the tests
    python -m pip install requests pytest
    python -m pytest tests/test_prepare_query.py -v   # offline
    python -m pytest tests/test_live.py -v            # calls dbpedia.org

Set the `DBPEDIA_ENDPOINT` environment variable to use a different SPARQL endpoint.

## License
MIT. See [LICENSE](LICENSE).