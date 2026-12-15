"""The trip plan box under an answer: journeys, weather, tickets and budget from the tool results.

Everything here comes from the turn's tool results and the app's settings, never from the model's
text (T5.3, LEGAL_COMPLIANCE 4.3). Text a service or the model wrote (station, line and town
names, budget labels and notes) is shown as plain text with its hidden characters escaped, never
as Markdown or HTML (T5.7).
"""

import math
import re

import streamlit as st

from src import family
from src.approval_form import visible_text
from src.tools.external import WEATHER_CREDIT

# Criterion 4: the journey planner gives no guarantee, so the box does not say its times are right.
JOURNEY_NOTE = "These times come from the journey planner; if the AI's text differs, use these."
# Only the money figures are the app's own sums (data/fares.json, src/budget.py), 7.2.
MONEY_NOTE = "If a figure in the AI's text differs from this box, this box is right."
MONEY_HEADER = "Prices and totals calculated by the app"
BAHN_NOTE = (
    "Train times and fares can change: check bahn.de or the DB Navigator app before you travel."
)
# Entry fees and other costs come from the parent; the app cannot check them (7.3).
PRICES_NOTE = "Check entry fees and other prices on the official websites before you go."
NO_LIVE_DATA = "No live data for the first train"
MAY_INCLUDE = " (the times shown may already include this)"
# The model proposed the items and the parent approved them; only the totals are the app's sums.
AMOUNTS_NOTE = "Amounts as you approved them; totals by the app."
# The badge per budget status of `src/budget.py`; never red (owner decision 2026-11-26, T5.12).
BUDGET_BADGES = {
    "within_budget": ("Within budget", "green"),
    "within_budget_so_far": ("Within budget so far", "yellow"),
    "over_budget": ("Over budget by €{over:.2f}", "gray"),
}
_CLOCK = re.compile(r"\d{2}:\d{2}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def plain(value: object) -> str:
    """Return a service's or the model's text with its hidden characters escaped."""
    # Shown with `st.text(..., wrap=False)`, so padding cannot push a part of it onto a line of
    # its own that looks like the app's note (as in the details panel, T5.7 security round 3).
    return visible_text(str(value)) if value is not None else "?"


def _clock(value: object) -> str:
    """Return an HH:MM time from a tool result, or "?" for anything else."""
    return value if isinstance(value, str) and _CLOCK.fullmatch(value) else "?"


def _date(value: object) -> str | None:
    """Return a YYYY-MM-DD date from a tool result, or None for anything else."""
    return value if isinstance(value, str) and _DATE.fullmatch(value) else None


def _count(value: object) -> int | None:
    """Return a whole number from a tool result, or None for anything else."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value: object) -> float | None:
    """Return a number from a tool result, or None for anything else."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:  # a huge integer from a service must not break the page
        return None
    return number if math.isfinite(number) else None


def duration_text(minutes: object) -> str:
    """Return "1 h 47 min" for a journey's duration in minutes."""
    count = _count(minutes)
    if count is None or count < 0:
        return "?"
    hours, rest = divmod(count, 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def live_note(journey: dict) -> str:
    """Return the live-data note about the first train: its delay, or that it has no live data."""
    # The delay is computed from the first ride only, so it is labelled as that train's and needs
    # that train's own live flag; another train's live data says nothing about it (7.3).
    delay = _count(journey.get("delay_min"))
    if journey.get("first_ride_live_data") is not True or delay is None:
        return NO_LIVE_DATA
    # The planner does not say whether a journey's times are planned or live (MOTIS OpenAPI), so
    # the note says the times shown may already include the delay: never add it twice.
    if delay > 0:
        return f"Live data: the first train leaves {delay} min late{MAY_INCLUDE}"
    if delay < 0:
        return f"Live data: the first train leaves {-delay} min early{MAY_INCLUDE}"
    return "Live data: the first train leaves on time"


def budget_badge(budget: dict) -> tuple[str, str] | None:
    """Return the badge text and colour for a budget check's status, or None if unknown."""
    badge = BUDGET_BADGES.get(budget.get("status"))
    if badge is None:
        return None
    remaining = _number(budget.get("remaining_eur")) or 0.0
    return badge[0].format(over=max(-remaining, 0.0)), badge[1]


def budget_progress(budget: dict) -> float | None:
    """Return known costs over the budget for `st.progress`, capped at 1.0; None for budget 0."""
    total, known = _number(budget.get("budget_eur")), _number(budget.get("known_total_eur"))
    if not total or total <= 0 or known is None:
        return None
    return min(max(known / total, 0.0), 1.0)


def party_text(party: dict | None) -> str:
    """Return "2 adults (1 with Deutschlandticket) · Child 1: 3-5" from the app's settings."""
    if not party:
        return ""
    parts = []
    adults = _count(party.get("adults"))
    if adults:
        holders = _count(party.get("deutschlandticket_holders")) or 0
        text = f"{adults} adult{'s' if adults != 1 else ''}"
        parts.append(f"{text} ({holders} with Deutschlandticket)" if holders else text)
    bands = [b for b in party.get("children") or [] if b in family.AGE_BANDS]
    parts += [f"Child {i}: {band}" for i, band in enumerate(bands, start=1)]
    return " · ".join(parts)


def header_line(plan: dict, calc: dict, party: dict | None) -> str:
    """Return the box's date, route and party as one plain line."""
    trains = plan.get("trains") or []
    weather = plan.get("weather") or []
    tickets = calc.get("compare_train_tickets") or {}
    days = weather[0].get("days") if weather else None
    first_day = days[0] if isinstance(days, list) and days and isinstance(days[0], dict) else {}
    when = (
        (_date(trains[0].get("date")) if trains else None)
        or _date(tickets.get("travel_date"))
        or _date(first_day.get("date"))
    )
    route = f"{plain(trains[0].get('from'))} → {plain(trains[0].get('to'))}" if trains else ""
    return " · ".join(p for p in (when, route, party_text(party)) if p)


def has_box(message: dict) -> bool:
    """Return True when the answer used a train, weather, ticket or budget tool that succeeded."""
    plan = message.get("trip_plan") or {}
    calc = message.get("calculations") or {}
    return bool(plan.get("trains") or plan.get("weather") or calc)


def _render_journey(journey: dict) -> None:
    """Draw one journey card: large times, duration, transfers, rides and the live-data notes."""
    with st.container(border=True):
        cols = st.columns(3)
        cols[0].metric("Departure", _clock(journey.get("depart")))
        cols[1].metric("Arrival", _clock(journey.get("arrive")))
        cols[2].metric("Duration", duration_text(journey.get("duration_min")))
        transfers = _count(journey.get("transfers"))
        st.text(f"Transfers: {transfers if transfers is not None else '?'}")
        rides = journey.get("rides") if isinstance(journey.get("rides"), list) else []
        for ride in rides:
            st.text(f"🚆 {plain(ride)}", wrap=False)
        st.caption(live_note(journey))
        if journey.get("cancelled") is True:
            st.caption("⚠️ The journey planner marks a train of this journey as cancelled.")
        st.caption(JOURNEY_NOTE)


def search_titles(trains: list[dict]) -> list[str]:
    """Return "Way there" and "Way back" for a search and its reverse, else "Train search n"."""
    titles = [f"Train search {i}" for i in range(1, len(trains) + 1)]
    if len(trains) == 2:
        first, second = trains
        if first.get("from") == second.get("to") and first.get("to") == second.get("from"):
            titles = ["Way there", "Way back"]
    return titles


def _render_trains(trains: list[dict]) -> None:
    """Draw every train search of the turn (way there and way back) with one card per journey."""
    for search, title in zip(trains, search_titles(trains), strict=True):
        st.markdown(f"**:blue-background[:material/train:] {title}**")
        route = f"{plain(search.get('from'))} → {plain(search.get('to'))}"
        st.text(" · ".join(p for p in (route, _date(search.get("date"))) if p), wrap=False)
        journeys = [j for j in search.get("results") or [] if isinstance(j, dict)]
        if not journeys:
            st.text("The journey planner found no regional train journey for this search.")
        for journey in journeys:
            _render_journey(journey)


def _temperature(day: dict) -> str:
    """Return "4–9 °C" from a forecast day, or "?" without both temperatures."""
    low, high = _number(day.get("temp_min_c")), _number(day.get("temp_max_c"))
    if low is None or high is None:
        return "?"
    return f"{low:.0f}–{high:.0f} °C"


def _render_weather(forecasts: list[dict]) -> None:
    """Draw the weather card: each day's range as a large figure, summary and rain chance."""
    with st.container(border=True):
        st.markdown("**:blue-background[:material/partly_cloudy_day:] Weather**")
        for forecast in forecasts:
            st.text(f"Forecast for {plain(forecast.get('city'))}", wrap=False)
            for day in forecast.get("days") or []:
                if not isinstance(day, dict):
                    continue
                st.metric(_date(day.get("date")) or "?", _temperature(day))
                rain = _number(day.get("rain_probability_pct"))
                rain_text = f"rain chance {rain:.0f} %" if rain is not None else "rain chance ?"
                st.text(f"{plain(day.get('summary'))} · {rain_text}", wrap=False)
        st.caption(WEATHER_CREDIT)


def _render_tickets(tickets: dict) -> None:
    """Draw the ticket card: prices as of their check date, the options and the fare warnings."""
    options = [o for o in tickets.get("options") or [] if isinstance(o, dict)]
    dates = sorted({d for o in options if (d := _date(o.get("checked_on")))})
    with st.container(border=True):
        title = "**:gray-background[:material/confirmation_number:] Train tickets**"
        st.markdown(f"{title} · Prices as of {', '.join(dates)}" if dates else title)
        if options:
            st.dataframe(
                [
                    {"Option": plain(o.get("label")), "Total (EUR)": _number(o.get("total_eur"))}
                    for o in options
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.text("No day ticket in the app's fare table fits this trip.")
        for warning in tickets.get("warnings") or []:
            st.text(f"⚠️ {plain(warning)}", wrap=False)
        st.caption(MONEY_NOTE)


def _render_budget(budget: dict) -> None:
    """Draw the budget section: status badge, three figures, progress, items and unknown costs."""
    with st.container(border=True):
        st.markdown("**:gray-background[:material/savings:] Budget**")
        known = _number(budget.get("known_total_eur")) or 0.0
        total = _number(budget.get("budget_eur")) or 0.0
        remaining = _number(budget.get("remaining_eur")) or 0.0
        cols = st.columns(3)
        cols[0].metric("Known costs", f"€{known:.2f}")
        cols[1].metric("Budget", f"€{total:.2f}")
        if remaining >= 0:
            cols[2].metric("Left", f"€{remaining:.2f}")
        else:
            cols[2].metric("Over budget by", f"€{-remaining:.2f}")
        st.caption(AMOUNTS_NOTE)
        progress = budget_progress(budget)
        if progress is not None:
            st.progress(progress, text="Known costs of the budget")
        items = [i for i in budget.get("items") or [] if isinstance(i, dict)]
        if items:
            st.dataframe(
                [
                    {
                        "Cost": plain(i.get("label", "")),
                        "Amount (EUR)": _number(i.get("amount_eur")),
                        "Note": plain(i.get("note", "")),
                    }
                    for i in items
                ],
                hide_index=True,
                use_container_width=True,
            )
        # The labels are written by the model: plain text, never a badge or Markdown.
        labels = budget.get("unknown_items")
        # In quotation marks, so a label such as "none" cannot read as the app's own word.
        unknown = [f'"{plain(label)}"' for label in labels] if isinstance(labels, list) else []
        st.text(f"Still unknown: {', '.join(unknown) if unknown else 'none'}", wrap=False)
        st.caption(PRICES_NOTE)
        st.caption(MONEY_NOTE)


def render_trip_plan(message: dict) -> None:
    """Draw the trip plan box for an answer whose turn used a plan, ticket or budget tool."""
    if not has_box(message):
        return
    plan = message.get("trip_plan") or {}
    calc = message.get("calculations") or {}
    tickets, budget = calc.get("compare_train_tickets"), calc.get("check_budget")
    with st.container(border=True):
        st.markdown("#### :orange-background[:material/luggage:] Trip plan")
        line = header_line(plan, calc, message.get("party"))
        if line:
            st.text(line, wrap=False)
        if tickets or budget:
            st.caption(MONEY_HEADER)
        badge = budget_badge(budget) if budget else None
        if badge:
            # The budget state sits in the header, as in the design spec (T5.12).
            st.badge(badge[0], color=badge[1])
        if plan.get("trains"):
            _render_trains(plan["trains"])
        if plan.get("weather"):
            _render_weather(plan["weather"])
        if tickets:
            _render_tickets(tickets)
        if budget:
            _render_budget(budget)
        if plan.get("trains") or tickets or budget:
            # A weather-only box may be about GB or the US: no train sentence there (owner
            # decision 2026-12-15).
            st.info(BAHN_NOTE, icon=":material/info:")
