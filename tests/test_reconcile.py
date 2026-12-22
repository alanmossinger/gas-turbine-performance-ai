"""Tests for gtperf.agent.reconcile, with a fake Claude: no key and no cost."""

import json
from types import SimpleNamespace

import pytest

from gtperf.agent import reconcile
from gtperf.agent.conflict_tools import TOOLS
from gtperf.agent.reconcile import TOOL_DESCRIPTIONS, investigate, start_client


class FakeClaude:
    """Returns prepared replies in order and keeps every request."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.messages = self

    def create(self, **request):
        self.requests.append(request | {"messages": list(request["messages"])})
        return self.replies[min(len(self.requests), len(self.replies)) - 1]


def reply(stop_reason: str, *content, output_tokens: int = 100) -> SimpleNamespace:
    """One reply from Claude."""
    names = dict.fromkeys(reconcile.PRICES, 0) | {"output_tokens": output_tokens}
    usage = SimpleNamespace(**names)
    return SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage)


def ask(call_id: str, name: str = "get_case") -> SimpleNamespace:
    """A request from Claude to run one tool."""
    inputs = {"case_id": "1-ST1"}
    return SimpleNamespace(type="tool_use", id=call_id, name=name, input=inputs)


ANSWER = SimpleNamespace(type="text", text="A")


@pytest.fixture(autouse=True)
def fake_tools(monkeypatch):
    """Tools that answer without reading any file."""

    def call(name, inputs):
        return {"result": name} if name in TOOLS else {"error": "no such tool"}

    monkeypatch.setattr(reconcile, "call_tool", call)
    monkeypatch.setattr(reconcile, "get_case", lambda case_id: {})


def test_tool_results_go_back_together_after_claudes_request():
    asked = reply("tool_use", ask("a"), ask("b", "delete_case"))
    claude = FakeClaude(asked, reply("end_turn", ANSWER))
    result = investigate("1-ST1", claude)
    question, request, results = claude.requests[1]["messages"]
    assert (question["role"], request["role"], results["role"]) == (
        "user",
        "assistant",
        "user",
    )
    assert request["content"] is asked.content
    assert [r["tool_use_id"] for r in results["content"]] == ["a", "b"]
    assert [r["is_error"] for r in results["content"]] == [False, True]
    assert json.loads(results["content"][0]["content"]) == {"result": "get_case"}
    assert (result["status"], result["answer"], result["steps"]) == ("answered", "A", 2)


def test_an_agent_that_never_answers_is_stopped():
    claude = FakeClaude(reply("tool_use", ask("a")))
    result = investigate("1-ST1", claude)
    assert (result["status"], result["steps"]) == ("limit reached", reconcile.MAX_STEPS)


def test_the_cost_cap_stops_the_next_request():
    tokens = 30_000  # 0.60 US dollars at 20 per million, above the 0.50 cap
    claude = FakeClaude(reply("tool_use", ask("a"), output_tokens=tokens))
    result = investigate("1-ST1", claude)
    assert (result["steps"], result["cost_usd"]) == (1, 0.6)


def test_a_cut_off_reply_is_not_reported_as_an_answer():
    result = investigate("1-ST1", FakeClaude(reply("max_tokens", ask("a"), ANSWER)))
    assert result["status"] == "stopped: max_tokens"


def test_claude_is_told_about_exactly_the_tools_that_exist():
    assert [tool["name"] for tool in TOOL_DESCRIPTIONS] == list(TOOLS)


def test_a_missing_key_stops_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(reconcile, "load_dotenv", lambda path: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY is missing"):
        start_client()
