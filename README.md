# DBpedia KGQA prototype

A small tool-calling agent for answering natural-language questions over DBpedia with SPARQL, built while preparing for GSoC 2027 ("Agentic Question Answering over DBpedia").

## Status
- [x] `run_sparql`: guarded SPARQL tool (read-only check, adds DISTINCT/LIMIT, timeouts, never raises, keeps datatypes and language tags)
- [x] `probe_entity`: list an entity's actual properties (dbo: vs dbp:)
- [x] `lookup_entity`: entity linking via DBpedia Lookup, falling back to an exact-label SPARQL search when Lookup is unreachable
- [x] `search_properties` (v1): keyword search over the DBpedia ontology's classes and properties
- [ ] `search_properties` (v2): embedding search, compared with v1
- [x] LangGraph tool-calling agent (`kgqa/agent.py`, Gemini): answers simple questions such as "What is the capital of India?"
- [ ] Incoming-link probing (e.g. which properties point to `dbr:President_of_France`)
- [ ] Evaluation on Text2SPARQL DB26 (set-based P/R/F1)

## Why these guards
Findings from running queries on https://dbpedia.org/sparql (December 2026):
- Facts appear in several Live graphs, so queries without DISTINCT return duplicate rows that also consume LIMIT.
- dbo: and dbp: versions of a property can return different answer sets (e.g. Ennio Morricone films: `dbp:music` 297 vs `dbo:musicComposer` 321).
- Literals mix datatypes (e.g. "December 1899"@en vs integer 1869), which affects ORDER BY.

## Build the ontology index
`search_properties` reads `data/ontology_index.json`, built from the SPARQL endpoint:

    python scripts/build_ontology_index.py

## Run the agent
    python -m pip install requests langgraph langchain langchain-google-genai

Set a Gemini API key (PowerShell; lasts for the current terminal only):

    $env:GOOGLE_API_KEY = "your-key"
    python -c "from kgqa.agent import answer; print(answer('What is the capital of India?')['answer'])"

Optional settings:
- `KGQA_MODEL`: Gemini model name (default `gemini-3.5-flash-lite`)
- `DBPEDIA_SKIP_LOOKUP=1`: skip the DBpedia Lookup API and use only the label search

`answer()` returns the final text, the last SPARQL query that ran successfully (`None` if the agent hit its call limit) and the number of model calls.

## Run the tests
    python -m pip install requests pytest
    python -m pytest tests -v

Live tests are skipped (not failed) if a DBpedia service can't be reached.

Set the `DBPEDIA_ENDPOINT` environment variable to use a different SPARQL endpoint.

## Known limitations
- The label-search fallback needs an exact, case-sensitive English label and has no notability ranking (`ref_count` is `None`).
- `search_properties` v1 matches words, not meaning: "wife" does not find `dbo:spouse` unless the word appears in its description.
- The agent can stop on results that contain noise (e.g. a non-president among "Presidents of France").
- The read-only guard also matches update keywords inside string literals, so a name such as "Clear Lake" is rejected by the fallback.

## License
MIT. See [LICENSE](LICENSE).