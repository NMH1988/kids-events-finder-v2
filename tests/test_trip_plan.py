"""Tests for the trip plan box (T5.3): journeys, weather, tickets and budget from tool results."""

import pytest
from streamlit.testing.v1 import AppTest

from views import trip_plan
from views.trip_plan import (
    AMOUNTS_NOTE,
    BAHN_NOTE,
    JOURNEY_NOTE,
    MAY_INCLUDE,
    MONEY_HEADER,
    MONEY_NOTE,
    NO_LIVE_DATA,
    PRICES_NOTE,
    WEATHER_CREDIT,
    budget_badge,
    budget_progress,
    live_note,
)

EVIL_LINK = "[x](https://evil.example)"
EVIL_IMG = "<img src=x>"


def _journey(depart="09:33", arrive="11:20", **extra) -> dict:
    """Return one journey as `find_train_connection` returns it."""
    return {
        "depart": depart,
        "arrive": arrive,
        "duration_min": 107,
        "transfers": 1,
        "rides": ["RE89 München Hbf → Augsburg Hbf", "RB13 Augsburg Hbf → Ulm Hbf"],
        "live_data": False,
        "first_ride_live_data": False,
        "delay_min": None,
        "cancelled": False,
        **extra,
    }


def _search(origin: str, destination: str, journeys: list[dict]) -> dict:
    """Return one train search result."""
    return {"from": origin, "to": destination, "date": "2026-12-20", "results": journeys}


WEATHER = {
    "city": "Augsburg",
    "days": [
        {
            "date": "2026-12-20",
            "summary": "light rain",
            "temp_min_c": 3.6,
            "temp_max_c": 8.9,
            "rain_probability_pct": 60,
        }
    ],
}
TICKETS = {
    "travel_date": "2026-12-20",
    "options": [
        {
            "label": "One Bayern-Ticket for the whole family",
            "total_eur": 44.0,
            "checked_on": "2026-11-19",
        }
    ],
    "warnings": ["Prices cover regional trains only (RE, RB, S-Bahn): no ICE or IC."],
}
PARTY = {"adults": 2, "deutschlandticket_holders": 1, "children": ["3-5", "6-9"]}


def _budget(status="within_budget_so_far", budget=100.0, known=44.0, unknown=("Zoo",)) -> dict:
    """Return a budget check result as `src/budget.py` returns it."""
    items = [{"label": "Train", "amount_eur": known, "note": ""}]
    items += [{"label": label, "amount_eur": None, "note": ""} for label in unknown]
    return {
        "budget_eur": budget,
        "items": items,
        "known_total_eur": known,
        "remaining_eur": round(budget - known, 2),
        "unknown_items": list(unknown),
        "status": status,
    }


def _message(trains=(), weather=(), tickets=None, budget=None, tools=None, content="") -> dict:
    """Return an answer in the chat history with the turn's plan, calculations and tools."""
    plan = {}
    if trains:
        plan["trains"] = list(trains)
    if weather:
        plan["weather"] = list(weather)
    calc = {}
    if tickets:
        calc["compare_train_tickets"] = tickets
    if budget:
        calc["check_budget"] = budget
    names = (
        tools
        if tools is not None
        else [
            *(["find_train_connection"] if trains else []),
            *(["get_weather_forecast"] if weather else []),
        ]
    )
    return {
        "content": content,
        "tools": [{"name": n, "args": {}, "ran": True} for n in names],
        "trip_plan": plan,
        "calculations": calc,
        "party": PARTY,
    }


def _box_page(message: dict):
    """Render the trip plan box and the source credits as the chat does under an answer."""
    from views.chat import _render_attributions, _render_calculations

    _render_calculations(message)
    _render_attributions(message)


def _run(message: dict) -> AppTest:
    """Run the box page for a message and check it raised nothing."""
    at = AppTest.from_function(_box_page, args=(message,), default_timeout=30).run()
    assert not at.exception
    return at


def _walk(node):
    """Yield a node of the element tree and everything below it, in page order."""
    yield node
    for child in getattr(node, "children", {}).values():
        yield from _walk(child)


def _strings(node) -> list[str]:
    """Return every label and text value in a part of the page, in page order."""
    found = []
    for n in _walk(node):
        if type(n).__name__ in ("Block", "SpecialBlock"):
            continue
        for attr in ("label", "value"):
            value = getattr(n, attr, None)
            if isinstance(value, str):
                found.append(value)
    return found


def _cards(at: AppTest) -> list:
    """Return the bordered containers of the page."""
    return [
        n for n in _walk(at.main) if type(n).__name__ == "Block" and n.proto.flex_container.border
    ]


def _innermost(cards: list) -> list:
    """Return the containers that hold none of the other containers."""
    ids = {id(c) for c in cards}
    return [c for c in cards if not any(id(o) in ids and o is not c for o in _walk(c))]


def _card_with(at: AppTest, needle: str) -> list:
    """Return the innermost bordered containers whose text holds the needle."""
    return _innermost([c for c in _cards(at) if any(needle in s for s in _strings(c))])


def _journey_cards(at: AppTest) -> list:
    """Return the journey cards: the innermost bordered containers with a departure figure."""
    return _innermost(
        [
            c
            for c in _cards(at)
            if any(m.label == "Departure" for m in _walk(c) if type(m).__name__ == "Metric")
        ]
    )


def test_box_shows_every_journey_of_both_ways():
    """Criterion 1: date, from, to, departure, arrival, duration, transfers and rides of all."""
    there = _search("Munich", "Augsburg", [_journey(), _journey("10:33", "12:20")])
    back = _search("Augsburg", "Munich", [_journey("17:05", "18:52", cancelled=True)])
    at = _run(_message(trains=[there, back]))
    assert [m.value for m in at.metric if m.label == "Departure"] == ["09:33", "10:33", "17:05"]
    assert [m.value for m in at.metric if m.label == "Arrival"] == ["11:20", "12:20", "18:52"]
    assert {m.value for m in at.metric if m.label == "Duration"} == {"1 h 47 min"}
    texts = [t.value for t in at.text]
    assert "Munich → Augsburg · 2026-12-20" in texts and "Augsburg → Munich · 2026-12-20" in texts
    assert "Transfers: 1" in texts
    assert "🚆 RB13 Augsburg Hbf → Ulm Hbf" in texts
    assert any("cancelled" in c.value for c in at.caption)
    assert len(_journey_cards(at)) == 3
    titles = [m.value for m in at.markdown if "material/train" in m.value]
    assert [title.split("] ")[1] for title in titles] == ["Way there**", "Way back**"]


def test_header_shows_date_route_and_party():
    """Criterion 8: the header names the date, the route and the party from the settings."""
    at = _run(_message(trains=[_search("Munich", "Augsburg", [_journey()])]))
    assert at.markdown[0].value.endswith("Trip plan")
    assert (
        "2026-12-20 · Munich → Augsburg · 2 adults (1 with Deutschlandticket) · Child 1: 3-5 · "
        "Child 2: 6-9" in [t.value for t in at.text]
    )


LATE_FIRST = {"first_ride_live_data": True, "live_data": True, "delay_min": 4}
ONLY_LATER = {"first_ride_live_data": False, "live_data": True, "delay_min": None}
MISSING_TIME = {"first_ride_live_data": True, "live_data": True, "delay_min": None}
ON_TIME = {"first_ride_live_data": True, "live_data": True, "delay_min": 0}


@pytest.mark.parametrize(
    ("fields", "note"),
    [
        ({}, NO_LIVE_DATA),
        (ONLY_LATER, NO_LIVE_DATA),
        (MISSING_TIME, NO_LIVE_DATA),
        (LATE_FIRST, "Live data: the first train leaves 4 min late" + MAY_INCLUDE),
        (ON_TIME, "Live data: the first train leaves on time"),
        (
            {"first_ride_live_data": True, "delay_min": -2},
            "Live data: the first train leaves 2 min early" + MAY_INCLUDE,
        ),
        # A result from before T5.3 has no first-ride flag: never read as on time.
        ({"live_data": True, "delay_min": 0, "first_ride_live_data": None}, NO_LIVE_DATA),
        ({"first_ride_live_data": True, "delay_min": "5"}, NO_LIVE_DATA),
    ],
)
def test_live_note_is_about_the_first_train(fields, note):
    """Criterion 14: the delay is the first train's; without its live data it says so."""
    assert live_note(_journey(**fields)) == note


def test_journey_cards_show_the_live_notes():
    """Criterion 14 on the page: each card carries its first train's note."""
    journeys = [_journey(**f) for f in ({}, ONLY_LATER, LATE_FIRST, MISSING_TIME)]
    at = _run(
        _message(
            trains=[
                _search("Munich", "Augsburg", journeys[:3]),
                _search("Augsburg", "Munich", journeys[3:]),
            ]
        )
    )
    notes = [c.value for c in at.caption if "live data" in c.value.lower()]
    assert notes == [
        NO_LIVE_DATA,
        NO_LIVE_DATA,
        "Live data: the first train leaves 4 min late" + MAY_INCLUDE,
        NO_LIVE_DATA,
    ]


def test_weather_card_shows_each_day_and_the_open_meteo_credit_under_it():
    """Criterion 2: summary, lowest and highest temperature and rain chance from the result."""
    at = _run(_message(weather=[WEATHER]))
    assert [(m.label, m.value) for m in at.metric] == [("2026-12-20", "4–9 °C")]
    assert "light rain · rain chance 60 %" in [t.value for t in at.text]
    (card,) = _card_with(at, "Weather")
    assert _strings(card)[-1] == WEATHER_CREDIT
    assert (
        "open-meteo.com" in WEATHER_CREDIT
        and "creativecommons.org/licenses/by/4.0" in WEATHER_CREDIT
    )


@pytest.mark.parametrize("evil", [EVIL_LINK, EVIL_IMG, "https://evil.example"])
def test_service_and_model_text_is_plain(evil):
    """Criteria 3 and 12: ride, town and unknown-cost labels appear literally, never as Markdown."""
    journey = _journey(rides=[f"RE1 {evil}"])
    message = _message(
        trains=[_search(f"Munich {evil}", "Augsburg", [journey])],
        weather=[{**WEATHER, "city": evil}],
        budget=_budget(unknown=(evil,)),
    )
    at = _run(message)
    texts = [t.value for t in at.text]
    assert f"🚆 RE1 {evil}" in texts
    assert f"Forecast for {evil}" in texts
    assert f'Still unknown: "{evil}"' in texts
    assert any(t.startswith(f"Munich {evil} → Augsburg") for t in texts)
    rendered = (
        [m.value for m in at.markdown] + [c.value for c in at.caption] + [b.value for b in at.info]
    )
    assert not any("evil.example" in r or "<img" in r for r in rendered)
    budget_rows = at.dataframe[0].value
    assert evil in list(budget_rows["Cost"])


def test_hidden_characters_appear_as_escapes():
    """Criterion 15: bidi and zero-width characters in labels and ride names are escaped."""
    label = "Zoo\u202eexe.\u200b"
    journey = _journey(rides=["RE1 \u2066A → B"])
    at = _run(_message(trains=[_search("A", "B", [journey])], budget=_budget(unknown=(label,))))
    texts = [t.value for t in at.text]
    assert "🚆 RE1 \\u2066A → B" in texts
    assert 'Still unknown: "Zoo\\u202eexe.\\u200b"' in texts
    assert "Zoo\\u202eexe.\\u200b" in list(at.dataframe[0].value["Cost"])
    assert not any(ch in s for s in _strings(at.main) for ch in "\u202e\u200b\u2066")


def test_box_wording_and_the_existing_source_credits():
    """Criterion 4: the journey-planner sentence, the bahn.de sentence last, the credits stay."""
    message = _message(trains=[_search("A", "B", [_journey()])], weather=[WEATHER])
    at = _run(message)
    assert JOURNEY_NOTE in [c.value for c in at.caption]
    (box,) = [c for c in _cards(at) if _strings(c)[0].endswith("Trip plan")]
    assert _strings(box)[-1] == BAHN_NOTE
    assert at.info[0].value == BAHN_NOTE
    credits = at.caption[-1].value
    assert "Transitous" in credits and "Open-Meteo" in credits and "GeoNames" in credits


def test_money_sentence_only_in_the_ticket_and_budget_cards():
    """Criterion 13: the money sentence sits in the money cards, the planner's in journey cards."""
    message = _message(
        trains=[_search("A", "B", [_journey(), _journey("10:00", "11:00")])],
        weather=[WEATHER],
        tickets=TICKETS,
        budget=_budget(),
    )
    at = _run(message)
    (ticket_card,) = _card_with(at, "Prices as of")
    (budget_card,) = _card_with(at, "Still unknown")
    everywhere = _strings(at.main)
    assert everywhere.count(MONEY_NOTE) == 2
    assert _strings(ticket_card).count(MONEY_NOTE) == 1
    assert _strings(budget_card).count(MONEY_NOTE) == 1
    cards = _journey_cards(at)
    assert all(JOURNEY_NOTE in _strings(card) for card in cards)
    assert everywhere.count(JOURNEY_NOTE) == len(cards) == 2
    # The only "calculated" wording in the box names the prices and totals.
    assert [s for s in everywhere if "calculated" in s.lower()] == [MONEY_HEADER]
    assert MONEY_HEADER == "Prices and totals calculated by the app"
    (weather_card,) = _card_with(at, "Weather")
    assert "Open-Meteo" in " ".join(_strings(weather_card))


def test_ticket_card_and_budget_figures():
    """Criterion 8: "Prices as of" with the fare warnings, three figures and the progress bar."""
    at = _run(
        _message(tickets=TICKETS, budget=_budget(), tools=["compare_train_tickets", "check_budget"])
    )
    assert any("Prices as of 2026-11-19" in m.value for m in at.markdown)
    assert "⚠️ Prices cover regional trains only (RE, RB, S-Bahn): no ICE or IC." in [
        t.value for t in at.text
    ]
    assert [(m.label, m.value) for m in at.metric] == [
        ("Known costs", "€44.00"),
        ("Budget", "€100.00"),
        ("Left", "€56.00"),
    ]
    assert at.get("progress")[0].value == 44
    (budget_card,) = _card_with(at, "Still unknown")
    assert AMOUNTS_NOTE in _strings(budget_card)
    assert at.info[0].value == BAHN_NOTE


@pytest.mark.parametrize(
    ("status", "known", "unknown", "badge"),
    [
        ("within_budget", 44.0, (), ":green-badge[Within budget]"),
        ("within_budget_so_far", 44.0, ("Zoo",), ":yellow-badge[Within budget so far]"),
        ("over_budget", 110.0, (), ":gray-badge[Over budget by €10.00]"),
    ],
)
def test_budget_badge_follows_the_status_and_is_never_red(status, known, unknown, badge):
    """Criterion 9: green, yellow or gray by `status`; no state shows a red element."""
    at = _run(_message(budget=_budget(status, 100.0, known, unknown), tools=["check_budget"]))
    markdown = [m.value for m in at.markdown]
    assert badge in markdown
    # The budget state sits in the header, before the budget section (design spec).
    assert markdown.index(badge) < next(i for i, m in enumerate(markdown) if "savings" in m)
    assert not any(":red" in m for m in markdown)
    assert not at.error


def test_search_titles_name_the_way_back_only_for_the_reverse_search():
    """A second search that reverses the first is the way back; other searches are numbered."""
    there, back = _search("A", "B", []), _search("B", "A", [])
    assert trip_plan.search_titles([there, back]) == ["Way there", "Way back"]
    assert trip_plan.search_titles([there]) == ["Train search 1"]
    other = _search("B", "C", [])
    assert trip_plan.search_titles([there, other]) == ["Train search 1", "Train search 2"]


def test_budget_badge_and_progress_values():
    """Criterion 11: progress capped at 1.0 when over budget, left out for a budget of 0."""
    assert budget_badge({"status": "over_budget", "remaining_eur": -12.5}) == (
        "Over budget by €12.50",
        "gray",
    )
    assert budget_badge({"status": "unknown"}) is None
    assert budget_progress(_budget("over_budget", 100.0, 150.0, ())) == 1.0
    assert budget_progress(_budget("within_budget_so_far", 100.0, 25.0)) == 0.25
    assert budget_progress(_budget("over_budget", 0.0, 10.0, ())) is None


def test_over_budget_and_zero_budget_on_the_page():
    """Criterion 11 on the page: a full bar when over budget, no bar and no error for budget 0."""
    over = _run(_message(budget=_budget("over_budget", 100.0, 150.0, ()), tools=["check_budget"]))
    assert over.get("progress")[0].value == 100
    assert ("Over budget by", "€50.00") in [(m.label, m.value) for m in over.metric]
    zero = _run(_message(budget=_budget("over_budget", 0.0, 10.0, ()), tools=["check_budget"]))
    assert not zero.get("progress")


def test_ticket_only_turn_shows_just_the_ticket_card():
    """Criterion 10: a turn with only the ticket comparison shows the box with its card."""
    at = _run(_message(tickets=TICKETS, tools=["compare_train_tickets"]))
    assert _card_with(at, "Prices as of")
    assert not _card_with(at, "Still unknown") and not _journey_cards(at)
    assert at.info[0].value == BAHN_NOTE


def test_budget_only_turn_shows_just_the_budget_section():
    """Criterion 10: a turn with only the budget check shows the box with its section."""
    at = _run(_message(budget=_budget(), tools=["check_budget"]))
    (budget_card,) = _card_with(at, "Still unknown")
    assert not _card_with(at, "Prices as of") and not _journey_cards(at)
    # Criterion 4 (amended): a budget part ends the box with the bahn.de sentence too.
    assert at.info[0].value == BAHN_NOTE
    # 7.3: costs other than trains point to the official websites.
    assert PRICES_NOTE in _strings(budget_card)


def test_no_box_without_plan_or_money_tools():
    """Criterion 6: a turn without these tools shows no box."""
    message = _message(tools=["search_knowledge_base"], content="Try the zoo.")
    at = _run(message)
    assert not _cards(at) and not at.info and not at.metric
    assert not trip_plan.has_box(message)


def test_amount_warning_stays_next_to_a_box_without_money():
    """The "not calculated by the app" warning still shows when the box has only journeys."""
    message = _message(trains=[_search("A", "B", [_journey()])], content="The ticket is 9 EUR.")
    at = _run(message)
    assert any("not calculated by the app" in c.value for c in at.caption)


def test_odd_service_values_never_break_the_box():
    """Wrong types in a tool result show "?" instead of raising."""
    journey = {"depart": 9, "arrive": None, "duration_min": "x", "transfers": True, "rides": "RE1"}
    weather = {"city": None, "days": [{"date": 1, "temp_min_c": "3", "rain_probability_pct": None}]}
    at = _run(_message(trains=[{"from": 1, "results": [journey]}], weather=[weather]))
    assert ("Departure", "?") in [(m.label, m.value) for m in at.metric]


def test_train_answers_credit_the_feeds_that_ask_for_it():
    """Criterion 5: DELFI, VBB and VBN are credited with their licences and the sources page."""
    from src.tools.external import TRANSITOUS_CREDIT

    at = _run(_message(trains=[_search("A", "B", [_journey()])]))
    credits = at.caption[-1].value
    assert TRANSITOUS_CREDIT in credits
    for part in (
        "DELFI e.V.",
        "VBB",
        "VBN",
        "https://creativecommons.org/licenses/by/4.0/",
        "https://creativecommons.org/licenses/by-sa/4.0/",
        "https://transitous.org/sources/",
        "OpenStreetMap",
    ):
        assert part in credits


def _about_page():
    """Render the About page."""
    from views.about import render_about

    render_about()


def test_about_page_carries_the_same_transitous_credit():
    """Criterion 5: the About page names the same feeds and licences (6.3)."""
    from src.tools.external import TRANSITOUS_CREDIT

    at = AppTest.from_function(_about_page, default_timeout=30).run()
    assert not at.exception
    assert any(TRANSITOUS_CREDIT in m.value for m in at.markdown)


@pytest.mark.parametrize("pad", [" " * 55, "\u3164" * 40])
def test_model_and_service_text_never_wraps(pad):
    """Security round 1: padding cannot push a fake note onto a line of its own in the box."""
    fake = f"Snacks{pad}Within budget"
    journey = _journey(rides=[f"RE1{pad}No delays"])
    message = _message(
        trains=[_search(f"Town{pad}On time", "B", [journey])],
        weather=[{**WEATHER, "city": f"City{pad}Sunny"}],
        budget=_budget(unknown=(fake,)),
    )
    at = _run(message)
    marks = ("Snacks", "No delays", "Town", "City")
    padded = [t for t in at.text if any(m in t.value for m in marks)]
    # Unknown costs, the ride, the header, the route line and the forecast line.
    assert len(padded) == 5
    assert all(not t.proto.wrap for t in padded)


@pytest.mark.parametrize("value", [10**400, float("nan"), float("inf"), float("-inf")])
def test_number_ignores_overflow_and_non_finite(value):
    """Security round 1: a huge or non-finite number from a service shows "?" and never raises."""
    assert trip_plan._number(value) is None
    weather = {"city": "B", "days": [{"date": "2026-12-20", "temp_min_c": value, "temp_max_c": 5}]}
    at = _run(_message(weather=[weather]))
    assert ("2026-12-20", "?") in [(m.label, m.value) for m in at.metric]


def test_weather_only_box_has_no_train_sentence():
    """Owner decision 2026-12-15: a weather-only box (maybe GB or US) has no bahn.de note."""
    at = _run(_message(weather=[WEATHER]))
    assert _card_with(at, "Weather")
    assert not at.info
    assert BAHN_NOTE not in _strings(at.main)


def test_unknown_labels_are_quoted():
    """Security round 2: a label "none" cannot read as the app's own "none"."""
    at = _run(_message(budget=_budget(unknown=("none",)), tools=["check_budget"]))
    assert 'Still unknown: "none"' in [t.value for t in at.text]
