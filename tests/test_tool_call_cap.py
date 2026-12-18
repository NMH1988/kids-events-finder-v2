"""Tests of the cap on tool calls per model message (T3.3, security review round 1)."""

import json
import logging

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver

from src import config
from src.agent.graph import build_graph, cap_tool_calls
from src.agent.runner import TurnStopped, resume_turn, start_turn
from tests.fakes import ScriptedChatModel

CONTEXT = {"country": "DE", "city": "Berlin", "children": ["3-5"]}
MANY = config.MAX_TOOL_CALLS_PER_MESSAGE + 3


def _many_calls(name: str, args: dict) -> AIMessage:
    """Build a model message that asks for more tool calls than the cap allows."""
    calls = [{"name": name, "args": args, "id": f"c{i}"} for i in range(MANY)]
    raw = [{"id": f"c{i}", "type": "function"} for i in range(MANY)]
    return AIMessage(content="", tool_calls=calls, additional_kwargs={"tool_calls": raw})


@pytest.fixture
def runs():
    """Record every tool run by name."""
    return []


@pytest.fixture
def tools(runs):
    """An internal search and an outside weather tool that record each run."""

    def search_knowledge_base(query: str) -> str:
        """Fake internal search."""
        runs.append("search_knowledge_base")
        return json.dumps({"results": []})

    def get_weather_forecast(city: str) -> str:
        """Fake outside weather tool."""
        runs.append("get_weather_forecast")
        return json.dumps({"days": []})

    return [
        StructuredTool.from_function(search_knowledge_base),
        StructuredTool.from_function(get_weather_forecast),
    ]


def test_a_message_within_the_cap_is_unchanged():
    """Up to the cap, the model's message is returned as it is."""
    message = AIMessage(
        content="",
        tool_calls=[{"name": "search_knowledge_base", "args": {"query": "zoo"}, "id": "c1"}],
    )
    assert cap_tool_calls(message) is message


def test_extra_calls_are_dropped_with_the_providers_copy(caplog):
    """Only the first calls are kept, also in additional_kwargs; the log holds the event only."""
    caplog.set_level(logging.WARNING)
    capped = cap_tool_calls(_many_calls("search_knowledge_base", {"query": "secret-zoo"}))
    kept = [f"c{i}" for i in range(config.MAX_TOOL_CALLS_PER_MESSAGE)]
    assert [c["id"] for c in capped.tool_calls] == kept
    assert [c["id"] for c in capped.additional_kwargs["tool_calls"]] == kept
    assert "tool_calls_capped" in caplog.text
    assert "secret-zoo" not in caplog.text


def test_internal_calls_beyond_the_cap_never_run(tools, runs):
    """A step whose message asks for many searches runs only the capped number."""
    model = ScriptedChatModel(
        responses=[_many_calls("search_knowledge_base", {"query": "zoo"}), AIMessage("Done.")]
    )
    graph = build_graph(model, tools, InMemorySaver())
    result = start_turn(graph, "cap-1", "zoo?", **CONTEXT)
    assert result.status == "done"
    assert runs == ["search_knowledge_base"] * config.MAX_TOOL_CALLS_PER_MESSAGE
    state = graph.get_state({"configurable": {"thread_id": "cap-1"}}).values["messages"]
    results = [m for m in state if isinstance(m, ToolMessage)]
    assert len(results) == config.MAX_TOOL_CALLS_PER_MESSAGE  # every kept call has its result


def test_one_approval_runs_at_most_the_capped_outside_calls(tools, runs):
    """The approval panel shows only the kept calls, and approving runs only those."""
    model = ScriptedChatModel(
        responses=[_many_calls("get_weather_forecast", {"city": "Berlin"}), AIMessage("Done.")]
    )
    graph = build_graph(model, tools, InMemorySaver())
    paused = start_turn(graph, "cap-2", "weather?", **CONTEXT)
    assert paused.status == "needs_approval"
    assert len(paused.pending_tool_calls) == config.MAX_TOOL_CALLS_PER_MESSAGE
    done = resume_turn(graph, "cap-2", {"action": "approve"}, turn_start_index=paused.start_index)
    assert done.status == "done"
    assert runs == ["get_weather_forecast"] * config.MAX_TOOL_CALLS_PER_MESSAGE


def test_repeated_ids_do_not_keep_dropped_calls_in_the_providers_copy():
    """Security review T3.3 round 2: a raw copy that cannot be matched by position is dropped."""
    calls = [{"name": "search_knowledge_base", "args": {}, "id": "dup"} for _ in range(MANY)]
    raw = [{"id": "dup", "type": "function"} for _ in range(MANY - 1)]
    capped = cap_tool_calls(
        AIMessage(content="", tool_calls=calls, additional_kwargs={"tool_calls": raw, "x": 1})
    )
    assert len(capped.tool_calls) == config.MAX_TOOL_CALLS_PER_MESSAGE
    assert capped.additional_kwargs == {"x": 1}


def test_one_step_makes_a_bounded_number_of_model_calls_and_tool_runs(tools, runs):
    """Security review T3.3 round 2: a model that always asks for more tools stops at the bound."""
    message = _many_calls("search_knowledge_base", {"query": "zoo"})
    model = ScriptedChatModel(responses=[message.model_copy() for _ in range(40)])
    graph = build_graph(model, tools, InMemorySaver())
    # The step limit ends the turn with the runner's own stop (T5.4), never another error, and
    # the bound is reached, so the test fails if the turn broke before the first model call.
    with pytest.raises(TurnStopped):
        start_turn(graph, "cap-3", "zoo?", **CONTEXT)
    assert len(model.received) == 8
    assert len(runs) == 8 * config.MAX_TOOL_CALLS_PER_MESSAGE
