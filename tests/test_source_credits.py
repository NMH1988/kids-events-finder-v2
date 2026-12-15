"""T5.5: source credits for the whole conversation, the credit links and the answer footer order."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from streamlit.testing.v1 import AppTest

from src import config
from src.agent.graph import build_graph
from src.agent.runner import resume_turn, sources_used, start_turn
from src.grounding import is_strict_url
from tests.fakes import ScriptedChatModel

CONTEXT = {"country": "DE", "city": "Berlin", "children": ["3-5"]}
PLACES_CALL = AIMessage(
    content="",
    tool_calls=[{"name": "find_nearby_places", "args": {"city": "Berlin"}, "id": "p1"}],
)


def _tools() -> list[StructuredTool]:
    """A fake live OpenStreetMap search and a fake internal knowledge base search."""

    def find_nearby_places(city: str) -> str:
        """Fake live place search."""
        return json.dumps({"places": [{"name": f"Park in {city}"}]})

    def search_knowledge_base(query: str) -> str:
        """Fake internal search."""
        return json.dumps({"results": [{"name": "Zoo Berlin"}]})

    return [
        StructuredTool.from_function(find_nearby_places),
        StructuredTool.from_function(search_knowledge_base),
    ]


def _graph(responses: list, saver: InMemorySaver | None = None):
    """Compile the agent graph around a scripted model."""
    model = ScriptedChatModel(responses=responses)
    return build_graph(model, _tools(), saver or InMemorySaver())


def test_a_turn_without_tools_reports_the_sources_of_earlier_turns():
    """AC1: turn 1 calls find_nearby_places, turn 2 calls none; both carry the places source."""
    graph = _graph([PLACES_CALL, AIMessage("A park."), AIMessage("Still that park.")])
    first = start_turn(graph, "c1", "parks?", auto_approve=True, **CONTEXT)
    second = start_turn(graph, "c1", "and again?", auto_approve=True, **CONTEXT)
    assert first.sources_used == ["find_nearby_places"]
    assert second.status == "done" and second.tools_used == []
    assert second.sources_used == ["find_nearby_places"]


def test_a_conversation_without_live_tools_has_no_sources():
    """AC2/AC3: only the internal search ran; naming a source in the text adds no credit."""
    graph = _graph(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "search_knowledge_base", "args": {"query": "zoo"}, "id": "k"}],
            ),
            AIMessage("Data © OpenStreetMap contributors, weather by Open-Meteo.com."),
        ]
    )
    result = start_turn(graph, "c2", "zoo?", **CONTEXT)
    assert result.status == "done" and result.sources_used == []


def test_a_rejected_call_of_an_earlier_turn_adds_no_source():
    """AC3: a call the parent rejected reached no service, so no later answer credits it."""
    graph = _graph([PLACES_CALL, AIMessage("Without the search, then."), AIMessage("Again.")])
    paused = start_turn(graph, "c3", "parks?", **CONTEXT)
    assert paused.status == "needs_approval"
    done = resume_turn(
        graph, "c3", {"action": "reject", "feedback": "no"}, turn_start_index=paused.start_index
    )
    later = start_turn(graph, "c3", "and?", **CONTEXT)
    assert done.sources_used == [] and later.sources_used == []


def test_a_deleted_conversation_starts_again_without_sources():
    """AC3: "New conversation" deletes the thread, so the next answer has no earlier sources."""
    saver = InMemorySaver()
    graph = _graph(
        [PLACES_CALL, AIMessage("A park."), AIMessage("Hello."), AIMessage("Hi.")], saver
    )
    assert start_turn(graph, "c4", "parks?", auto_approve=True, **CONTEXT).sources_used
    saver.delete_thread("c4")  # what `views.chat.end_conversation` does
    assert start_turn(graph, "c4", "hello", **CONTEXT).sources_used == []
    assert start_turn(graph, "c5", "hi", **CONTEXT).sources_used == []


def test_sources_come_only_from_answered_calls_of_the_apps_live_tools():
    """AC3: a made-up tool name, a result without a call and an internal tool add no source."""
    messages = [
        HumanMessage("q"),
        AIMessage(
            content="",
            tool_calls=[
                {"name": "find_nearby_places_x", "args": {}, "id": "a"},
                {"name": "check_budget", "args": {}, "id": "b"},
                {"name": "get_weather_forecast", "args": {}, "id": "c"},
            ],
        ),
        ToolMessage("{}", tool_call_id="a", name="find_nearby_places_x"),
        ToolMessage("{}", tool_call_id="b", name="check_budget"),
        ToolMessage("{}", tool_call_id="c", name="get_weather_forecast"),
        ToolMessage("{}", tool_call_id="z", name="search_family_events"),
        AIMessage("Answer naming OpenStreetMap and Ticketmaster."),
    ]
    assert sources_used(messages) == ["get_weather_forecast"]


def _page(new_conversation: bool):
    """Run two real turns through the graph, store them as the chat does, and draw the answers."""
    import json

    import streamlit as st
    from langchain_core.messages import AIMessage
    from langchain_core.tools import StructuredTool

    from src.agent.graph import build_graph
    from src.agent.runner import start_turn
    from tests.fakes import ScriptedChatModel
    from views import chat
    from views.sidebar import Settings

    def find_nearby_places(city: str) -> str:
        """Fake live place search."""
        return json.dumps({"places": [{"name": "Park"}]})

    model = ScriptedChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "find_nearby_places", "args": {"city": "Berlin"}, "id": "p"}],
            ),
            AIMessage("A park."),
            AIMessage("Still that park."),
        ]
    )
    graph = build_graph(
        model, [StructuredTool.from_function(find_nearby_places)], chat._checkpointer()
    )
    context = {"country": "DE", "city": "Berlin", "children": ["3-5"]}
    ss = st.session_state
    ss.history, ss.pending, ss.feedback_saved, ss.feedback_session = [], None, set(), "s"
    first_thread = f"t55-{new_conversation}-a"
    ss.thread_id = first_thread
    chat._store_result(
        start_turn(graph, first_thread, "parks?", auto_approve=True, **context), "q", "m"
    )
    if new_conversation:
        # What the sidebar's "New conversation" and the next run of the chat view do.
        chat.end_conversation(first_thread)
        ss.history, ss.thread_id = [], f"t55-{new_conversation}-b"
    chat._store_result(start_turn(graph, ss.thread_id, "again?", **context), "q", "m")
    settings = Settings(
        country="DE", city="Berlin", model="m", auto_approve=False, multi_query=False, rerank=False
    )
    for i, message in enumerate(ss.history):
        with st.chat_message("assistant"):
            chat._render_answer(i, message, settings)


def test_both_answers_credit_the_places_search_of_the_first_turn():
    """AC1: the OpenStreetMap and geocoding credits show under both answers."""
    from views.chat import ATTRIBUTIONS, GEOCODING_CREDIT

    at = AppTest.from_function(_page, args=(False,), default_timeout=30).run()
    assert not at.exception
    credits = [c.value for c in at.caption if GEOCODING_CREDIT in c.value]
    assert len(credits) == 2
    assert all(ATTRIBUTIONS["find_nearby_places"] in c for c in credits)
    assert [m.value for m in at.markdown].count(":gray-badge[Sources]") == 2


def test_a_new_conversation_starts_again_without_credits():
    """AC3: after "New conversation" an answer without tools shows no credit and no badge."""
    from views.chat import GEOCODING_CREDIT

    at = AppTest.from_function(_page, args=(True,), default_timeout=30).run()
    assert not at.exception
    assert len(at.session_state["history"]) == 1
    assert not any(GEOCODING_CREDIT in c.value for c in at.caption)
    assert ":gray-badge[Sources]" not in [m.value for m in at.markdown]


def test_the_live_tools_and_the_credits_name_the_same_tools():
    """Every live tool has a credit, and only live tools have one."""
    from views.chat import ATTRIBUTIONS, GEOCODING_TOOLS

    assert set(ATTRIBUTIONS) == config.LIVE_SOURCE_TOOLS
    assert GEOCODING_TOOLS <= config.LIVE_SOURCE_TOOLS


def test_the_credit_strings_link_where_the_licences_ask():
    """AC5: Open-Meteo links to its site and CC BY 4.0, OSM to its copyright page; others stay."""
    from src.tools.external import ATTRIBUTION_TICKETMASTER, TRANSITOUS_CREDIT
    from views.chat import ATTRIBUTIONS

    assert ATTRIBUTIONS["get_weather_forecast"] == (
        "Weather data by [Open-Meteo.com](https://open-meteo.com/) "
        "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))"
    )
    assert ATTRIBUTIONS["find_nearby_places"] == (
        "Data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL"
    )
    assert ATTRIBUTIONS["search_family_events"] == ATTRIBUTION_TICKETMASTER
    # T5.3 widened the train credit to name the feeds; its OpenStreetMap link stays.
    assert ATTRIBUTIONS["find_train_connection"] == TRANSITOUS_CREDIT
    assert TRANSITOUS_CREDIT.endswith(
        "© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL)"
    )
    for url in (
        "https://open-meteo.com/",
        "https://creativecommons.org/licenses/by/4.0/",
        "https://www.openstreetmap.org/copyright",
    ):
        assert is_strict_url(url)


def test_the_geonames_credit_stays_and_links_its_licence():
    """AC5: the geocoding credit names GeoNames; under the answer CC BY 4.0 is a link."""
    from src.tools.external import ATTRIBUTION_GEOCODING
    from views.chat import GEOCODING_CREDIT

    assert ATTRIBUTION_GEOCODING == (
        "Town lookup by Open-Meteo.com geocoding, GeoNames data (CC BY 4.0)"
    )
    assert GEOCODING_CREDIT == (
        "Town lookup by Open-Meteo.com geocoding, GeoNames data "
        "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))"
    )


def test_tool_results_keep_the_plain_credits_without_links():
    """No credit link reaches the model or the grounding check through a tool result."""
    from src.tools import external

    for text in (
        external.ATTRIBUTION_OSM,
        external.ATTRIBUTION_TICKETMASTER,
        external.ATTRIBUTION_WEATHER,
        external.ATTRIBUTION_GEOCODING,
    ):
        assert "https://" not in text and "](" not in text


def _footer_page():
    """Draw one answer that has every part of the footer."""
    import streamlit as st

    from views import chat
    from views.sidebar import Settings

    ss = st.session_state
    ss.thread_id, ss.feedback_saved, ss.feedback_session = "t55-order", set(), "s"
    message = {
        "content": "The answer.",
        "tools": [{"name": "get_weather_forecast", "args": {"city": "Berlin"}, "ran": True}],
        "sources": ["find_nearby_places"],
        "calculations": {
            "check_budget": {
                "budget_eur": 50.0,
                "items": [{"label": "Train", "amount_eur": 20.0}],
                "known_total_eur": 20.0,
                "remaining_eur": 30.0,
                "unknown_items": [],
            }
        },
        "grounding": {"verified": ["https://zoo.example"], "removed": []},
        "remembered": [],
        "model": "m",
        "tokens": (1, 2),
        "seconds": 1.0,
    }
    settings = Settings(
        country="DE", city="Berlin", model="m", auto_approve=False, multi_query=False, rerank=False
    )
    with st.chat_message("assistant"):
        chat._render_answer(0, message, settings)


def _parts(at: AppTest) -> list[str]:
    """Name the answer's top-level parts in the order the page shows them."""
    chat_message = next(iter(at.main.children.values()))
    names = []
    for node in chat_message.children.values():
        value = getattr(node, "value", None)
        names.append(f"{node.type}:{value if isinstance(value, str) else ''}"[:60])
    return names


def test_every_answer_follows_the_footer_order_of_the_design_spec():
    """AC4: badge and warning, marker, answer, app's box, Sources, link note, details, feedback."""
    from views.chat import AI_BADGE, AI_WARNING, LINK_NOTE_ICON
    from views.trip_plan import MONEY_HEADER

    at = AppTest.from_function(_footer_page, default_timeout=30).run()
    assert not at.exception
    parts = _parts(at)
    expected = [
        f"markdown::violet-badge[🤖 {AI_BADGE}]",
        f"markdown:{AI_WARNING}",
        "html:",
        "markdown:The answer.",
        "flex_container:",
        "markdown::gray-badge[Sources]",
        "caption:",
        "info:",
        "expander:",
        "checkbox:",
        "feedback:",
    ]
    assert len(parts) == len(expected)
    for part, start in zip(parts, expected, strict=True):
        assert part.startswith(start[:60]), (part, start)
    assert 'data-ai-generated="true"' in at.get("html")[0].proto.body
    # The link note is the last info: the trip plan box (T5.3) ends with its bahn.de note.
    assert at.info[-1].icon == LINK_NOTE_ICON and "✅" not in at.info[-1].value
    assert MONEY_HEADER in [c.value for c in at.caption]
    assert at.expander[0].label == "How this answer was made"


def _link_note_page(grounding):
    """Draw the link note only."""
    from views.chat import _render_link_note

    _render_link_note({"grounding": grounding})


@pytest.mark.parametrize("grounding", [None, {"verified": [], "removed": []}])
def test_no_link_note_without_checked_links(grounding):
    """An answer without links shows no link note."""
    at = AppTest.from_function(_link_note_page, args=(grounding,), default_timeout=30).run()
    assert not at.exception and not at.info and not at.warning


def test_removed_links_keep_their_warning():
    """A removed link is still a warning, not the neutral link note."""
    grounding = {"verified": ["https://a.example"], "removed": ["https://b.example"]}
    at = AppTest.from_function(_link_note_page, args=(grounding,), default_timeout=30).run()
    assert not at.exception and not at.info
    assert "1 link(s) were not in any tool result" in at.warning[0].value


def _tampered_page():
    """Draw an answer whose stored names are not the app's tools."""
    import streamlit as st

    from views import chat
    from views.sidebar import Settings

    ss = st.session_state
    ss.thread_id, ss.feedback_saved, ss.feedback_session = "t55-tampered", set(), "s"
    message = {
        "content": "Hi.",
        "sources": ["find_nearby_places", "<b>x</b>", "search_knowledge_base"],
        "tools": [{"name": ":red-badge[x]", "args": {}, "ran": True}],
    }
    settings = Settings(
        country="DE", city="Berlin", model="m", auto_approve=False, multi_query=False, rerank=False
    )
    chat._render_answer(0, message, settings)


def test_unknown_stored_names_render_only_fixed_credits():
    """T5.5 security round 1: only the app's fixed credits show, never a stored name."""
    from views.chat import ATTRIBUTIONS, GEOCODING_CREDIT

    at = AppTest.from_function(_tampered_page, default_timeout=30).run()
    assert not at.exception
    credits = [c.value for c in at.caption if GEOCODING_CREDIT in c.value]
    assert credits == [f"{ATTRIBUTIONS['find_nearby_places']} · {GEOCODING_CREDIT}"]
    assert not any("<b>" in c.value or "red-badge" in c.value for c in at.caption)
