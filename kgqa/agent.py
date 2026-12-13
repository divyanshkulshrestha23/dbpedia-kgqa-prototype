"""Tool-calling LangGraph agent that answers questions over DBpedia."""

import json
import operator
import os
from functools import lru_cache
from typing import Annotated, Literal

from langchain.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from kgqa import lookup, probe, properties, sparql

MODEL = os.environ.get("KGQA_MODEL", "gemini-3.5-flash-lite")
MAX_LLM_CALLS = 12
WRAP_UP_AT = 3
MAX_TOOL_OUTPUT = 4000
MODEL_TIMEOUT = 60
MODEL_RETRIES = 2

SYSTEM_PROMPT = """You answer questions using the public DBpedia SPARQL endpoint \
(live data, not a fixed snapshot). Every answer must come from a query you ran. \
Never answer from your own knowledge.

Tools:
- lookup_entity(name): finds DBpedia resource URIs for a name. Use it for every \
entity in the question. Check the returned types and labels to pick the right one.
- search_properties(concept, kind): finds ontology classes and properties \
(dbo:) that match a concept such as "director" or "population".
- probe_entity(uri, keyword, direction): lists the properties an entity \
actually has (direction "out"), or the properties other entities use to point \
to it (direction "in"), optionally filtered by a keyword. Use it to confirm a \
property exists before querying with it.
- run_sparql(query): runs a read-only SELECT or ASK query.

Steps:
1. Find the URI of each entity with lookup_entity.
2. Find candidate properties with search_properties.
3. Confirm with probe_entity which properties the entity really uses. If \
the answers are entities that link to a known entity (an office, an award, \
a team), probe that entity with direction "in" to find the linking property.
4. Write and run the query with run_sparql.
5. If the result is empty or wrong, revise and retry. Do not repeat a query \
that already failed.

Query rules:
- Prefer dbo: properties. Use dbp: only when no suitable dbo: property exists \
on the entity; dbp: values are raw infobox fields and can be strings, \
inconsistent, or duplicated.
- Always use SELECT DISTINCT. The endpoint can return the same triple more \
than once.
- "How many" questions: use COUNT(DISTINCT ?x) when the answer is a count of \
things. If the entity has a property that stores the number directly \
(e.g. population), select that instead.
- Yes/no questions: use ASK.
- Use these prefixes when needed:
  PREFIX dbo: <http://dbpedia.org/ontology/>
  PREFIX dbp: <http://dbpedia.org/property/>
  PREFIX dbr: <http://dbpedia.org/resource/>
  PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
- When selecting labels, filter to English: FILTER(LANG(?label) = "en").
- When the question names the kind of answer, constrain the answer variable \
to that type. For "who" questions use ?x a dbo:Person; for others use the \
matching class (e.g. ?x a dbo:Film), found with search_properties(kind="class").

Stopping:
- As soon as a query returns non-empty results that plausibly answer the \
question, give the final answer. Do not keep refining to make a list more \
complete; some noise in the results is normal for DBpedia.
- Do not add ORDER BY, extra filters or extra properties that the question \
did not ask for.
- If the question is unclear or not a factual question about DBpedia, say so \
without calling any tools.
- If you cannot find an answer after a few attempts, say so and give the \
last query you tried. Do not guess.

Final answer: state the answer in one short sentence, then the SPARQL query \
that produced it. Name only entities that appear in your query results; never \
add names you know from elsewhere."""


def _as_text(result: dict) -> str:
    """Tool results go back to the model as JSON text, cut to MAX_TOOL_OUTPUT."""
    out = json.dumps(result, ensure_ascii=False)
    if len(out) > MAX_TOOL_OUTPUT:
        return out[:MAX_TOOL_OUTPUT] + "... [truncated]"
    return out


@tool
def lookup_entity(name: str) -> str:
    """Find DBpedia resource URIs for a name, such as "India" or "Ennio Morricone".

    Returns candidate entities with their URI, label and types, best match
    first. Use it before writing any query that mentions an entity.
    """
    return _as_text(lookup.lookup_entity(name))


@tool
def search_properties(concept: str, kind: str | None = None) -> str:
    """Find DBpedia ontology terms (dbo:) that match a concept, such as "capital".

    kind is "class" for types (e.g. Film, City), "property" for relations and
    attributes (e.g. director, population), or omitted to search both.
    Returns the best-matching terms with label, comment, domain and range.
    """
    return _as_text(properties.search_properties(concept, kind))


@tool
def probe_entity(uri: str, keyword: str | None = None, direction: str = "out") -> str:
    """List the properties a DBpedia entity actually uses.

    uri must be a full http://dbpedia.org/resource/ URI. keyword (letters,
    digits and spaces only) keeps only properties whose URI contains it,
    e.g. "capital" or "title". It filters property names, not the linked
    entities, so a keyword like "president" will not find presidents.
    direction "out" (default) lists the entity's own properties and values.
    direction "in" lists the properties that point TO the entity, with how
    many entities use each one and an example: use it when the answers link
    to a known entity, e.g. people whose title is dbr:President_of_France.
    """
    return _as_text(probe.probe_entity(uri, keyword, direction=direction))


@tool
def run_sparql(query: str) -> str:
    """Run a read-only SPARQL SELECT or ASK query on the DBpedia endpoint.

    Returns the result rows (or the ASK boolean), or an error message to fix.
    A LIMIT is added if the query has none.
    """
    return _as_text(sparql.run_sparql(query))


TOOLS = [lookup_entity, search_properties, probe_entity, run_sparql]

RAW_FUNCTIONS = {
    "lookup_entity": lookup.lookup_entity,
    "search_properties": properties.search_properties,
    "probe_entity": probe.probe_entity,
    "run_sparql": sparql.run_sparql,
}


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]
    llm_calls: int
    last_query: str | None


@lru_cache(maxsize=1)
def _model_with_tools():
    model = ChatGoogleGenerativeAI(model=MODEL, timeout=MODEL_TIMEOUT, max_retries=MODEL_RETRIES)
    return model.bind_tools(TOOLS)


def _run_tool(name: str, args: dict) -> dict:
    if name not in RAW_FUNCTIONS:
        return {"type": "error", "message": f"Unknown tool: {name}"}
    try:
        return RAW_FUNCTIONS[name](**args)
    except Exception as e:
        return {"type": "error", "message": f"{type(e).__name__}: {str(e)[:300]}"}


def _budget_note(calls_used: int) -> str:
    left = MAX_LLM_CALLS - calls_used
    note = f"\n\nBudget: you have {left} model calls left, including this one."
    if left <= WRAP_UP_AT:
        note += (
            " Give your final answer now, based on the best query you have "
            "already run. Do not call more tools unless no query has returned "
            "results yet."
        )
    return note


def llm_call(state: AgentState) -> dict:
    calls_used = state.get("llm_calls", 0)
    system = SystemMessage(content=SYSTEM_PROMPT + _budget_note(calls_used))
    response = _model_with_tools().invoke([system] + state["messages"])
    return {"messages": [response], "llm_calls": calls_used + 1}


def tool_node(state: AgentState) -> dict:
    messages = []
    last_query = state.get("last_query")
    for call in state["messages"][-1].tool_calls:
        result = _run_tool(call["name"], call["args"])
        if call["name"] == "run_sparql" and result.get("type") in ("select", "ask"):
            last_query = result["query_sent"]
        messages.append(ToolMessage(content=_as_text(result), tool_call_id=call["id"]))
    return {"messages": messages, "last_query": last_query}


def should_continue(state: AgentState) -> Literal["tool_node", END]:
    if state.get("llm_calls", 0) >= MAX_LLM_CALLS:
        return END
    if state["messages"][-1].tool_calls:
        return "tool_node"
    return END


def build_agent():
    graph = StateGraph(AgentState)
    graph.add_node("llm_call", llm_call)
    graph.add_node("tool_node", tool_node)
    graph.add_edge(START, "llm_call")
    graph.add_conditional_edges("llm_call", should_continue, ["tool_node", END])
    graph.add_edge("tool_node", "llm_call")
    return graph.compile()


def answer(question: str) -> dict:
    """Run the agent on one question. Returns the final text, last query and call count."""
    state = build_agent().invoke(
        {"messages": [HumanMessage(content=question)], "llm_calls": 0, "last_query": None}
    )
    final = state["messages"][-1]
    stopped = bool(getattr(final, "tool_calls", None))
    return {
        "answer": None if stopped else final.text,
        "last_query": None if stopped else state["last_query"],
        "llm_calls": state["llm_calls"],
        "stopped_at_cap": stopped,
        "messages": state["messages"],
    }
