"""Tests for gtperf.agent.reconcile, with a fake Claude: no key and no cost."""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pandas as pd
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


DONE = SimpleNamespace(type="text", text="Done.")


@pytest.fixture(autouse=True)
def fake_tools(monkeypatch):
    """Tools that answer without reading any file."""

    queue = pd.DataFrame(columns=["run_id", "field", "answer"])

    def call(name, inputs, run_id, tools):
        if name == "propose_change":
            queue.loc[len(queue)] = [run_id, "capacity", "A"]
        return {"result": name} if name in tools else {"error": "no such tool"}

    fields = ["capacity", "start_year"]
    monkeypatch.setattr(reconcile, "call_tool", call)
    monkeypatch.setattr(reconcile, "open_fields", lambda case_id: fields)
    monkeypatch.setattr(reconcile, "load_queue", lambda: queue)


def test_tool_results_go_back_together_after_claudes_request():
    asked = reply("tool_use", ask("a"), ask("b", "delete_case"))
    claude = FakeClaude(asked, reply("end_turn", DONE))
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
    assert (result["status"], result["steps"]) == ("finished", 2)


def test_the_result_shows_which_fields_have_a_proposal():
    asked = reply("tool_use", ask("a", "propose_change"))
    result = investigate("1-ST1", FakeClaude(asked, reply("end_turn", DONE)))
    assert result["answers"] == {"capacity": "A", "start_year": None}


def test_an_agent_that_never_answers_is_stopped():
    claude = FakeClaude(reply("tool_use", ask("a")))
    result = investigate("1-ST1", claude)
    assert (result["status"], result["steps"]) == ("limit reached", reconcile.MAX_STEPS)


def test_the_cost_cap_stops_the_next_request():
    tokens = 30_000  # 0.60 US dollars at 20 per million, above the 0.50 cap
    claude = FakeClaude(reply("tool_use", ask("a"), output_tokens=tokens))
    result = investigate("1-ST1", claude)
    assert (result["steps"], result["cost_usd"]) == (1, 0.6)


def test_a_cut_off_reply_is_not_reported_as_finished():
    result = investigate("1-ST1", FakeClaude(reply("max_tokens", ask("a"), DONE)))
    assert result["status"] == "stopped: max_tokens"


def test_a_lost_connection_ends_the_case_and_keeps_its_cost():
    class Offline(FakeClaude):
        def create(self, **request):
            if self.requests:
                request = httpx2.Request("POST", "https://example.com")
                raise anthropic.APIConnectionError(request=request)
            return super().create(**request)

    result = investigate("1-ST1", Offline(reply("tool_use", ask("a"))))
    assert (result["status"], result["steps"]) == ("stopped: APIConnectionError", 1)
    assert result["cost_usd"] > 0


def test_claude_is_told_about_exactly_the_tools_that_exist():
    names = [tool["name"] for tool in TOOL_DESCRIPTIONS]
    assert names == [*TOOLS, "propose_change"]


def test_a_missing_key_stops_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(reconcile, "load_dotenv", lambda path: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY is missing"):
        start_client()
