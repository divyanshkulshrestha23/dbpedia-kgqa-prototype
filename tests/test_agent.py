import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langchain_google_genai")

from langchain.messages import AIMessage, HumanMessage  # noqa: E402

from kgqa import agent  # noqa: E402


class RecordingModel:
    def __init__(self):
        self.system_prompts = []

    def invoke(self, messages):
        self.system_prompts.append(messages[0].content)
        return AIMessage(content="done")


def run_llm_call(monkeypatch, calls_used):
    model = RecordingModel()
    monkeypatch.setattr(agent, "_model_with_tools", lambda: model)
    out = agent.llm_call({"messages": [HumanMessage(content="q")], "llm_calls": calls_used})
    return model.system_prompts[0], out


def test_budget_shows_calls_left(monkeypatch):
    prompt, out = run_llm_call(monkeypatch, 0)
    assert f"you have {agent.MAX_LLM_CALLS} model calls left" in prompt
    assert "final answer now" not in prompt
    assert out["llm_calls"] == 1


def test_wrap_up_when_few_calls_left(monkeypatch):
    prompt, _ = run_llm_call(monkeypatch, agent.MAX_LLM_CALLS - agent.WRAP_UP_AT)
    assert f"you have {agent.WRAP_UP_AT} model calls left" in prompt
    assert "Give your final answer now" in prompt


def test_no_wrap_up_one_call_earlier(monkeypatch):
    prompt, _ = run_llm_call(monkeypatch, agent.MAX_LLM_CALLS - agent.WRAP_UP_AT - 1)
    assert "final answer now" not in prompt


def test_prompt_forbids_unasked_ordering():
    assert "Do not add ORDER BY" in agent.SYSTEM_PROMPT


def test_prompt_requires_grounded_answers():
    assert "Name only entities that appear in your query results" in agent.SYSTEM_PROMPT


def test_prompt_asks_for_person_type_on_who_questions():
    assert "?x a dbo:Person" in agent.SYSTEM_PROMPT


def test_probe_docstring_says_keyword_filters_property_names():
    assert "filters property names" in agent.probe_entity.description

