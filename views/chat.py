"""The Chat tab: the agent conversation, the human-in-the-loop approval panel and feedback."""

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

import streamlit as st
from langgraph.checkpoint.memory import InMemorySaver
from streamlit.runtime.scriptrunner_utils.exceptions import ScriptControlException

from src import access, approval_form, config, memory, services
from src.agent.runner import (
    InputRejected,
    StaleDecision,
    TurnResult,
    TurnStopped,
    check_input,
    decision_problem,
    resume_turn,
    start_turn,
    thread_waits,
)
from src.feedback import delete_shared_feedback, purge_old_feedback, save_feedback
from src.llm import MissingAPIKeyError
from src.privacy_check import json_depth
from src.safe_text import short_hash
from src.tools.external import (
    ATTRIBUTION_TICKETMASTER,
    CC_BY_4_URL,
    OSM_COPYRIGHT_URL,
    TRANSITOUS_CREDIT,
    WEATHER_CREDIT,
)
from src.tools.registry import RagSettings
from views.browse import category_label
from views.memory import memory_store
from views.sidebar import Settings
from views.trip_plan import render_trip_plan

logger = logging.getLogger(__name__)

TOOL_EXPLANATIONS = {
    "search_knowledge_base": "Searches the app's own curated list. The search text goes to the AI "
    "model service to find matches; no map, event, weather, geocoding or train service is "
    "contacted.",
    "find_nearby_places": "Looks up the city and country with Open-Meteo, then sends its location "
    "and a place category to OpenStreetMap (Overpass API).",
    "search_family_events": "Looks up the city with Open-Meteo, then sends the town name, country "
    "and dates to Ticketmaster's event search.",
    "get_weather_forecast": "Sends the city, country and dates to Open-Meteo's weather service.",
    "find_train_connection": "Looks up the two towns with Open-Meteo, then sends their "
    "coordinates and the date and time to Transitous (journey planner, regional trains only).",
    "compare_train_tickets": "Compares day tickets from the app's own fare table. Nothing leaves "
    "the app.",
    "remember_preference": "Saves a kind of place your family likes or avoids on this computer, "
    "for later conversations (only while Memory is switched on). It is saved only if you approve; "
    "check that it is what you said. While Memory is on, it is sent to the AI model with your "
    "later questions; it goes to no other service.",
    "check_budget": "Adds up the costs inside the app. Fill in the amounts you know (entry fees, "
    "food); leave a cell empty if you don't know it yet.",
}
# Data source credits shown under an answer by the app whenever the tool ran in the conversation
# (licence duty, LEGAL_COMPLIANCE 6.3), so they never depend on the model mentioning them. Fixed
# Markdown of the app's own: the links go where the licences ask (OpenStreetMap's copyright page;
# Open-Meteo and the CC BY 4.0 licence, also for GeoNames; T5.5). Tool results keep the plain
# `ATTRIBUTION_*` texts, so no credit link reaches the model or the grounding check's list.
ATTRIBUTIONS = {
    "find_nearby_places": f"Data © [OpenStreetMap contributors]({OSM_COPYRIGHT_URL}), ODbL",
    "search_family_events": ATTRIBUTION_TICKETMASTER,
    "get_weather_forecast": WEATHER_CREDIT,
    "find_train_connection": TRANSITOUS_CREDIT,
}
# The geocoder's credit under an answer: `ATTRIBUTION_GEOCODING` with the licence linked.
GEOCODING_CREDIT = (
    f"Town lookup by Open-Meteo.com geocoding, GeoNames data ([CC BY 4.0]({CC_BY_4_URL}))"
)
# Tools that look up a town with the Open-Meteo geocoder (GeoNames data).
GEOCODING_TOOLS = frozenset(
    {"find_nearby_places", "search_family_events", "get_weather_forecast", "find_train_connection"}
)
# A money amount in an answer's text: "44 EUR", "EUR44", "€44", "£12", "$15", "12 GBP", "44,-".
_MONEY = re.compile(
    r"[€£$￡＄﹩₤¥￥]|(?<![A-Za-z])(?:EUR|GBP|USD|CHF)(?![A-Za-z])"
    r"|\b(?:euros?|pounds?|dollars?|pfund|pfd)\b|\d\s*(?:franken|ct|cents?|yen|rappen)\b"
    r"|[₹₩]|\b\d{1,3}p\b"
    r"|\d[,.][-–—](?!\s*\d)|\b\d+,\d{2}\b",
    re.IGNORECASE,
)
# Shown with every answer (AI Act Art. 50, LEGAL_COMPLIANCE 4.1): a violet badge with the warning
# under it as body text (T5.5). The hidden element is the machine-readable marker: fixed text, no
# user or model content.
AI_BADGE = "AI-generated"
AI_WARNING = "This answer can be wrong; check the official websites."
AI_MARKER_HTML = (
    '<span hidden data-ai-generated="true" data-generator="kids-events-finder" '
    'data-disclosure="EU AI Act Art. 50"></span>'
)
EXAMPLES = (
    "Rainy-day ideas for this weekend?",
    "Free things to do with a toddler",
    "Family events in the next two weeks",
    "Cuối tuần này cho bé đi đâu chơi?",
)
TRIP_EXAMPLES = (
    "Day trip by regional train this Saturday?",
    "Chuyến đi trong ngày bằng tàu, không quá ngân sách",
)
# Shown at the approval buttons when the parent changed a field (Approve runs the AI's plan).
CHANGED_NOTE = (
    'You changed a field. Press "Run with my edits" to send your values, or undo the change to '
    "approve the AI's plan."
)
TOO_LONG_TO_EDIT = "These arguments are too long to edit here. You can approve or reject them."
REPEATED_IDS_WARNING = (
    "The AI planned these steps in a way the app cannot check one by one. Please reject them; "
    "the AI will plan again."
)
# The link note's icon: a neutral Material Symbol shipped inside Streamlit (no ✅, T5.5).
LINK_NOTE_ICON = ":material/link:"
PROGRESS_TITLE = "Working on your question…"
# Invite codes and daily limits (T3.3): fixed messages, never a code, a hash or a count.
INVITE_GATE = (
    "This chat needs an invite code. Enter the code you were given to start chatting. The "
    "Browse and About tabs work without it."
)
INVITE_WRONG = "This invite code is not valid. Please check it and try again."
LIMIT_MESSAGES = {
    "session": (
        "You have reached today's limit of questions and decisions for this browser session. "
        "Please come back tomorrow."
    ),
    "code": "Today's limit for this invite code is reached. Please come back tomorrow.",
    "invalid": "This invite code is no longer valid. Please enter a valid code.",
    "busy": "The app could not check your invite code just now. Please try again.",
}
PROGRESS_DONE = "Done"
# Shown for any error the runner does not name (T5.4 keeps today's text); never the error's own.
TURN_FAILED_MESSAGE = "Something went wrong while calling the model service. Please try again."


@st.cache_resource
def _checkpointer() -> InMemorySaver:
    """Return the in-memory checkpointer shared by all conversations (one thread each)."""
    return InMemorySaver()


@st.cache_resource(show_spinner="Loading the knowledge base…")
def _retriever():
    """Build the retriever once per app process."""
    return services.build_retriever()


@st.cache_resource
def _graph(model: str, multi_query: bool, rerank: bool):
    """Build the agent graph once per model and RAG settings."""
    return services.build_agent(
        model,
        RagSettings(multi_query=multi_query, rerank=rerank),
        _checkpointer(),
        _retriever(),
        memory_store(),
    )


@st.cache_resource
def _thread_activity() -> dict[str, float]:
    """Return when each conversation thread was last used (shared by all sessions)."""
    return {}


def _forget_old_threads(now: float | None = None) -> None:
    """Delete conversations from server memory that were idle longer than the retention limit."""
    activity = _thread_activity()
    now = now or time.time()
    for thread_id, last_used in list(activity.items()):
        if now - last_used > config.CONVERSATION_RETENTION_SECONDS:
            _checkpointer().delete_thread(thread_id)
            activity.pop(thread_id, None)


def _cleanup_loop() -> None:
    """Every few minutes, delete idle conversations and expired feedback and preferences."""
    while True:
        try:
            _forget_old_threads()
            purge_old_feedback()
        except Exception as exc:  # noqa: BLE001 - keep the cleaner alive; log only the type
            logger.warning("cleanup_failed", extra={"type": type(exc).__name__})
        try:
            memory.purge_expired(memory_store())
        except Exception as exc:  # noqa: BLE001 - own try, so a feedback error never blocks it
            logger.warning("cleanup_failed", extra={"type": type(exc).__name__})
        time.sleep(config.CLEANUP_INTERVAL_SECONDS)


@st.cache_resource
def start_cleaner() -> threading.Thread:
    """Start the background cleaner once per app process (called from app.py)."""
    thread = threading.Thread(target=_cleanup_loop, name="retention-cleaner", daemon=True)
    thread.start()
    return thread


def end_conversation(thread_id: str | None) -> None:
    """Delete a conversation from server memory ("New conversation"), not only from the page."""
    if thread_id:
        _checkpointer().delete_thread(thread_id)
        _thread_activity().pop(thread_id, None)


def _state() -> dict:
    """Return the chat's session state, creating it on first use."""
    start_cleaner()
    ss = st.session_state
    end_conversation(ss.pop("delete_thread", None))
    if "thread_id" in ss and ss.thread_id not in _thread_activity() and ss.get("history"):
        # The cleaner deleted this idle conversation: drop the page's copy too.
        for key in ("thread_id", "history", "pending", "feedback_saved"):
            ss.pop(key, None)
    ss.setdefault("thread_id", str(uuid.uuid4()))
    _thread_activity()[ss.thread_id] = time.time()
    ss.setdefault("history", [])
    ss.setdefault("pending", None)
    ss.setdefault("feedback_saved", set())
    # Random id of this browser session; stored only with feedback the parent chose to share.
    ss.setdefault("feedback_session", uuid.uuid4().hex)
    return ss


@st.fragment(run_every=config.CLEANUP_INTERVAL_SECONDS)
def _watch_retention() -> None:
    """While the tab stays open, drop the page's copy once the cleaner deleted the conversation."""
    ss = st.session_state
    if ss.get("history") and ss.get("thread_id") not in _thread_activity():
        st.rerun(scope="app")


def _store_result(result: TurnResult, question: str, model: str) -> None:
    """Keep a finished answer in the history, or the pending approval in the session."""
    ss = st.session_state
    if result.status == "needs_approval":
        ss.pending = {"result": result, "question": question}
        return
    ss.pending = None
    ss.history.append(
        {
            "role": "assistant",
            "content": result.answer,
            "question": question,
            "model": model,
            "tools": result.tools_used,
            "sources": result.sources_used,
            "calculations": result.calculations,
            "trip_plan": result.trip_plan,
            "party": result.party,
            "grounding": result.grounding,
            "remembered": result.remembered,
            "tokens": (result.input_tokens, result.output_tokens),
            "seconds": result.seconds,
        }
    )


def _render_calculations(message: dict) -> None:
    """Show the trip plan box from the tool results, or warn about amounts the app did not sum."""
    # The box holds the journeys, the weather and the app's own ticket and budget figures (T5.3),
    # so times and money never depend on the model's text.
    render_trip_plan(message)
    calc = message.get("calculations") or {}
    if not calc.get("compare_train_tickets") and not calc.get("check_budget"):
        if _MONEY.search(message.get("content") or ""):
            st.caption(
                "⚠️ Amounts in this answer were not calculated by the app in this step. Check "
                "bahn.de and the official websites."
            )


def tools_that_ran(message: dict) -> list[dict]:
    """Return the answer's tool calls that ran: a call the parent rejected did not (T5.7)."""
    return [t for t in message.get("tools") or [] if t.get("ran", True)]


def credit_lines(message: dict) -> list[str]:
    """Return the credits for the live tools that ran so far in the answer's conversation."""
    # Only calls that ran: a rejected call reached no service, so it has nothing to credit. The
    # conversation's tools (`sources`, from the runner) cover data an answer reuses from an
    # earlier turn; this turn's calls are added too, so a credit is never missing (T5.5).
    used = {t.get("name") for t in tools_that_ran(message)} | set(message.get("sources") or ())
    lines = [text for name, text in ATTRIBUTIONS.items() if name in used]
    if used & GEOCODING_TOOLS:
        lines.append(GEOCODING_CREDIT)
    return lines


def _render_attributions(message: dict) -> None:
    """Name the data sources of the live tools used so far (set by the app, not the model)."""
    lines = credit_lines(message)
    if lines:
        st.badge("Sources", color="gray")
        st.caption(" · ".join(lines))


def _render_remembered(message: dict) -> None:
    """Tell the parent which preferences this answer saved to long-term memory (app's own words)."""
    saved = message.get("remembered") or []
    if saved:
        st.caption(
            "🧠 Remembered for next time: "
            + ", ".join(memory.label(p) for p in saved)
            + ". You can delete it in the sidebar (Memory)."
        )


def shown_tool_name(name: object) -> str:
    """Return a tool name for the page: escaped, and a made-up name cut to a short length."""
    shown = approval_form.visible_text(str(name))
    if name in TOOL_EXPLANATIONS or len(shown) <= config.MAX_SHOWN_TOOL_NAME_CHARS:
        return shown
    # A made-up name is model text: cut, so padding cannot push a fake note onto a line of its
    # own on the page or in the hover text of a cut-off line (security round 4).
    return shown[: config.MAX_SHOWN_TOOL_NAME_CHARS - 1] + "…"


def call_status(tool: dict) -> str:
    """Return the app's word for a call: ran, not run, saved, not saved, or not a tool."""
    # The app's word comes first on the line, so a made-up tool name such as
    # "remember_preference · saved" cannot pass as the app's own note (security round 2).
    if tool.get("name") not in TOOL_EXPLANATIONS:
        return "Not a tool of this app"
    if tool.get("name") == "remember_preference" and "saved" in tool:
        return "Saved" if tool["saved"] else "Not saved"
    return "Ran" if tool.get("ran", True) else "Not run"


def _render_link_note(message: dict) -> None:
    """Say what the grounding check found in the answer's links."""
    grounding = message.get("grounding") or {}
    removed, verified = grounding.get("removed", []), grounding.get("verified", [])
    if removed:
        st.warning(f"⚠️ {len(removed)} link(s) were not in any tool result and were removed.")
    elif verified:
        st.info(
            f"All {len(verified)} links come from tool results (official websites, maps, "
            "OpenStreetMap, Ticketmaster); outside data, so check them before you go.",
            icon=LINK_NOTE_ICON,
        )


def _render_details(message: dict) -> None:
    """Show how an answer was made: tools, tokens and time."""
    with st.expander("How this answer was made"):
        tools = message.get("tools") or []
        if tools:
            for tool in tools:
                name = str(tool.get("name", ""))
                args = tool.get("args")
                if name == "remember_preference":
                    # Only the two fields the tool reads, as in the approval panel: other keys
                    # the model wrote are never shown as if they were saved (T5.7).
                    args = memory_save_args(args if isinstance(args, dict) else {})
                # Model-written names and arguments are shown as plain text and code, never as
                # Markdown, with hidden characters (bidi, zero-width, surrogates) escaped as in
                # the approval panel, so nothing can open a link, an image or reorder the text.
                # One line, never wrapped: blanks in a made-up name cannot push text that looks
                # like the app's own note onto a line of its own (security round 3).
                st.text(f"{call_status(tool)}: {shown_tool_name(name)}", wrap=False)
                st.code(approval_form.shown_json(args), language=None)
        else:
            st.markdown("- No tools were called.")
        tin, tout = message.get("tokens", (0, 0))
        st.caption(
            f"{message.get('model')} · {tin} input / {tout} output tokens · "
            f"{message.get('seconds')} s"
        )


def _render_answer(index: int, message: dict, settings: Settings) -> None:
    """Draw one answer and its footer in the order of the design spec (T5.5)."""
    st.badge(AI_BADGE, icon="🤖", color="violet")
    st.markdown(AI_WARNING)
    st.html(AI_MARKER_HTML)
    # Answers passed the grounding check.
    st.markdown(message["content"])
    _render_calculations(message)
    _render_attributions(message)
    _render_remembered(message)
    _render_link_note(message)
    _render_details(message)
    _render_feedback(index, message, settings)


def _render_feedback(index: int, message: dict, settings: Settings) -> None:
    """Show thumbs up/down under an answer and save the rating once."""
    key = f"{st.session_state.thread_id}_{index}"
    share = st.checkbox(
        "Also share my question and this answer: stored on this app's server only to improve "
        f"the answers, deleted after {config.FEEDBACK_RETENTION_DAYS} days. You can delete it "
        "again with the button at the end of the chat while this page is open. Only tick this if "
        "the question holds no personal details about your family.",
        value=False,
        key=f"fb_share_{key}",
    )
    rating = st.feedback("thumbs", key=f"fb_{key}")
    saved: set = st.session_state.feedback_saved
    if rating is not None and index not in saved:
        save_feedback(
            rating,
            message.get("question", ""),
            message["content"],
            model=message.get("model", ""),
            country=settings.country,
            # Only calls that ran (a refused memory save did run), and only the app's own tool
            # names: a made-up name is model text and is not stored (T5.7, security round 1).
            tools_used=[
                t["name"] for t in tools_that_ran(message) if t["name"] in TOOL_EXPLANATIONS
            ],
            grounded=not (message.get("grounding") or {}).get("removed"),
            share_text=share,
            session_id=st.session_state.feedback_session,
        )
        if share:
            st.session_state.shared_feedback = True
        saved.add(index)
        st.toast("Thanks for the feedback!")


def _budget_editor(call: dict, settings: Settings, panel: str = "") -> dict:
    """Let the parent fill in or correct the budget items; return the edited arguments."""
    args = call["args"]
    # The budget comes from the sidebar's trip settings, not from the model's argument.
    start = (settings.trip or {}).get("budget_eur", args.get("budget_eur"))
    low, high = config.BUDGET_RANGE_EUR
    budget = st.number_input(
        "Budget (EUR)",
        min_value=float(low),
        max_value=float(high),
        value=min(max(float(start or 0), float(low)), float(high)),
        key=f"budget_{panel}_{call_key(call['id'])}",
    )
    rows = [
        {
            "label": i.get("label", ""),
            "amount_eur": i.get("amount_eur"),
            "note": i.get("note", ""),
        }
        for i in args.get("items", [])
    ]
    table = st.data_editor(
        rows,
        num_rows="dynamic",
        key=f"items_{panel}_{call_key(call['id'])}",
        column_config={
            "label": st.column_config.TextColumn("Cost", required=True, max_chars=80),
            "amount_eur": st.column_config.NumberColumn(
                "Amount (EUR)", min_value=0.0, max_value=float(config.BUDGET_RANGE_EUR[1])
            ),
            "note": st.column_config.TextColumn("Note", max_chars=160),
        },
        use_container_width=True,
    )
    st.caption(
        "Amounts already filled in were written by the AI (for example the ticket price from the "
        "fare comparison). Please check every amount; leave a cell empty if you don't know it."
    )
    items = [
        {
            "label": str(r["label"]).strip(),
            "amount_eur": None if r.get("amount_eur") in (None, "") else float(r["amount_eur"]),
            "note": r.get("note") or "",
        }
        for r in table
        if r.get("label") and str(r["label"]).strip()
    ]
    return {"budget_eur": float(budget), "items": items}


def parse_edited_args(text: str) -> dict | None:
    """Return the edited arguments when the text is a JSON object; anything else is not applied."""
    try:
        parsed = json.loads(text)
    except ValueError, RecursionError:  # bad JSON, or nested too deep to read
        return None
    if not isinstance(parsed, dict) or json_depth(parsed) > config.MAX_EDIT_DEPTH:
        return None
    return parsed


def _json_editor(call: dict, panel: str) -> tuple[dict | None, bool]:
    """Show a call's arguments and an "Advanced" JSON editor; return the edit and if it changed."""
    # Model-written arguments are shown as plain code, never as Markdown, and stay visible
    # whether or not the parent opens the editor.
    original = approval_form.shown_json(call["args"])
    st.code(original, language=None)
    if len(original) > config.MAX_DECISION_CHARS:
        # The editor would cut the text, so nothing could be edited unchanged: the arguments
        # stay shown above for Approve or Reject.
        st.caption(TOO_LONG_TO_EDIT)
        # Unchanged arguments, so "Run with my edits" stays usable for the panel's other calls;
        # `decision_problem` still caps the whole decision's length on the server.
        return call["args"], False
    with st.expander("Advanced: edit the arguments as JSON"):
        text = st.text_area(
            "Arguments (you can edit them)",
            original,
            key=f"args_{panel}_{call_key(call['id'])}",
            height=130,
            max_chars=config.MAX_DECISION_CHARS,
        )
    parsed = parse_edited_args(text)
    if parsed is None:
        st.error("This is not a valid JSON object.")
    return parsed, text != original


def _form_widget(field: approval_form.FormField, value, form: approval_form.ToolForm, key: str):
    """Draw one labelled form field, filled with the model's value, and return what it holds."""
    if field.kind == "town":
        return st.text_input(
            field.label, value=value or "", max_chars=approval_form.PLACE_MAX_CHARS, key=key
        )
    if field.kind in ("country", "category"):
        options = approval_form.COUNTRIES if field.kind == "country" else approval_form.CATEGORIES
        return st.selectbox(
            field.label,
            options,
            index=options.index(value) if value in options else None,
            format_func=(
                (lambda c: f"{config.COUNTRIES[c]} ({c})")
                if field.kind == "country"
                else category_label
            ),
            placeholder=f"Choose {field.label.lower()}",
            key=key,
        )
    if field.kind == "date":
        today = date.today()
        # The picker offers the tool's range; a model date outside it stays shown (and refused)
        # instead of being changed.
        low = min(today, value) if value else today
        high = today + timedelta(days=form.max_days_ahead or 0)
        return st.date_input(
            field.label,
            value=value,
            min_value=low,
            max_value=max(high, value) if value else high,
            format="YYYY-MM-DD",
            key=key,
        )
    return st.time_input(
        field.label,
        value=value,
        step=timedelta(minutes=5),
        help=(
            f"Leave empty to use the tool's default "
            f"({approval_form.DEFAULT_DEPART_AFTER.strftime('%H:%M')})."
            if field.optional
            else None
        ),
        key=key,
    )


def _form_editor(call: dict, values: dict, panel: str) -> tuple[dict | None, bool]:
    """Show one labelled field per argument; return the edit (None if refused) and if it changed."""
    form = approval_form.FORMS[call["name"]]
    shown = {
        field.name: _form_widget(
            field, values[field.name], form, f"{field.name}_{panel}_{call_key(call['id'])}"
        )
        for field in form.fields
    }
    args, problems = approval_form.form_to_args(call["name"], shown)
    for problem in problems:
        # Fixed app text with field labels only; never the parent's or the model's values.
        st.error(problem)
    # An empty town field starts as "" for a town the model left out.
    changed = any(
        shown[f.name] != ("" if f.kind == "town" and values[f.name] is None else values[f.name])
        for f in form.fields
    )
    return (None if problems else args), changed


def _render_approval(settings: Settings) -> None:
    """Show the planned tool calls and let the parent approve, edit or reject them."""
    pending = st.session_state.pending
    result: TurnResult = pending["result"]
    expected_ids = [call["id"] for call in result.pending_tool_calls]
    # Keys tied to this pause: a click or an edit on one panel (e.g. a double-click while the
    # turn runs) can never act on the next panel, which the parent has not seen yet.
    panel = approval_panel_key(result.pause_id, expected_ids)
    with st.chat_message("assistant", avatar="🛑"):
        st.markdown("**The agent is waiting for you. Do you approve these steps?**")
        edited: list[dict] = []
        # What "Approve" runs: the original arguments, except the parent's budget table.
        approved: list[dict] = []
        # True when a field or the JSON editor holds a value the tool would refuse.
        cannot_edit = False
        # True when the parent changed a field: Approve would then run values no longer shown.
        changed = False
        has_budget = False
        # A model that repeats a call id would give two widgets the same key and break the panel:
        # such calls are only shown, and only Reject is offered.
        repeated_ids = len(set(expected_ids)) != len(expected_ids)
        for call in result.pending_tool_calls:
            with st.container(border=True):
                needs = call["id"] in result.needs_approval
                if call["name"] == "remember_preference":
                    # The app's own sentence from the two fields the tool reads, so extra keys
                    # the model adds cannot mislead the parent (security review T5.11 round 5).
                    call = {**call, "args": memory_save_args(call["args"])}
                    off = "" if settings.memory_on else " (Memory is off: it will not be saved)"
                    st.text(f"🧠 Save to memory: {memory_save_text(call['args'])}{off}")
                else:
                    # A name that is not one of the app's tools says so first, as in the answer
                    # details, so it cannot pass as the app's own memory-save line (security
                    # round 4).
                    name = shown_tool_name(call["name"])
                    if call["name"] not in TOOL_EXPLANATIONS:
                        name = f"Not a tool of this app: {name}"
                    st.text(f"{'🌍' if needs else '📚'} {name}", wrap=False)
                st.caption(TOOL_EXPLANATIONS.get(call["name"], ""))
                if repeated_ids:
                    st.code(approval_form.shown_json(call.get("args")), language=None)
                    continue
                if call["name"] == "check_budget":
                    has_budget = True
                    budget_args = {
                        "id": call["id"],
                        "args": _budget_editor(call, settings, panel),
                    }
                    edited.append(budget_args)
                    approved.append(budget_args)
                    continue
                approved.append({"id": call["id"], "args": call["args"]})
                values = approval_form.initial_values(call)
                if values is None:
                    args, call_changed = _json_editor(call, panel)
                else:
                    args, call_changed = _form_editor(call, values, panel)
                changed = changed or call_changed
                if args is not None:
                    edited.append({"id": call["id"], "args": args})
                else:
                    cannot_edit = True
                    edited.append({"id": call["id"], "args": call["args"]})
        feedback = st.text_input(
            "Reason if you reject (optional)",
            key=f"reject_reason_{panel}",
            placeholder="e.g. only indoor places, please",
            max_chars=config.MAX_REJECT_REASON_CHARS,
        )
        if repeated_ids:
            st.warning(REPEATED_IDS_WARNING)
        elif changed:
            st.caption(CHANGED_NOTE)
        c1, c2, c3 = st.columns(3)
        decision = None
        if c1.button(
            "✅ Approve",
            key=f"approve_{panel}",
            # Same button type as "Run with my edits" and Reject: yes and no weigh the same (4.2;
            # owner decisions of 2026-11-25 and 2026-11-26).
            disabled=changed or repeated_ids,
            use_container_width=True,
        ):
            # Approve runs the original arguments; with a budget call, the parent's table is part
            # of approving, so their amounts always replace the model's.
            decision = (
                {"action": "edit", "tool_calls": approved} if has_budget else {"action": "approve"}
            )
        if c2.button(
            "✏️ Run with my edits",
            key=f"edit_{panel}",
            disabled=cannot_edit or repeated_ids,
            use_container_width=True,
        ):
            decision = {"action": "edit", "tool_calls": edited}
        if c3.button("❌ Reject", key=f"reject_{panel}", use_container_width=True):
            decision = {"action": "reject", "feedback": feedback}
        # The parent's own text in this panel goes to the model too, so it gets the same check.
        problem = decision and decision_problem(decision, result.pending_tool_calls)
        if problem:
            st.warning(problem)
            decision = None
    if decision:
        _run(
            lambda graph, progress: resume_turn(
                graph,
                st.session_state.thread_id,
                decision,
                turn_start_index=result.start_index,
                auto_approve=settings.auto_approve,
                memory_on=settings.memory_on,
                progress=progress,
                expected_ids=expected_ids,
                expected_pause=result.pause_id,
            ),
            pending["question"],
            settings,
        )


def memory_save_args(args: dict) -> dict:
    """Return only the fields the memory tool reads (topic, feeling) from a proposed save."""
    return {key: args[key] for key in ("topic", "feeling") if key in (args or {})}


def memory_save_text(args: dict) -> str:
    """Describe a proposed memory save in the app's own words, e.g. "likes museums"."""
    topic, feeling = args.get("topic"), args.get("feeling")
    if topic in config.MEMORY_TOPICS and feeling in config.MEMORY_FEELINGS:
        return memory.label({"topic": topic, "feeling": feeling})
    return "not one of the allowed choices (it will be refused)"


def approval_panel_key(pause_id: str | None, call_ids: list[str]) -> str:
    """Return a widget key part unique to one pause and the tool calls its panel shows."""
    # LangGraph's pause id is unique per pause; the model's call ids could repeat. A hash keeps
    # the key short whatever the ids look like.
    parts = [str(pause_id or ""), *map(str, call_ids)]
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:16]


def call_key(call_id: object) -> str:
    """Return a widget key part for one model call id, safe whatever characters it holds."""
    # The id is the model's text: a hash keeps the key short and plain (T5.7).
    return short_hash(str(call_id))


class ProgressWriter:
    """Writes fixed progress labels; a page rerun or stop asked for meanwhile never cuts a turn."""

    def __init__(self, write: Callable[[str], None]) -> None:
        """Keep the function that writes one label (e.g. the status box's `text`)."""
        self.write = write
        self.shown: list[str] = []
        # Every Streamlit call can raise the page's rerun or stop request. Raised inside the
        # graph run, it would stop the graph between two steps and leave a tool call without
        # its result, so it is kept here and raised by `_run` once the turn is stored.
        self.deferred: ScriptControlException | None = None

    def __call__(self, label: str) -> None:
        """Write one label unless it repeats the last one or a rerun is already waiting."""
        if self.deferred is not None or (self.shown and self.shown[-1] == label):
            return
        try:
            self.write(label)
        except ScriptControlException as exc:
            self.deferred = exc
            return
        self.shown.append(label)


def _run(step, question: str, settings: Settings, reserved: bool = False) -> None:
    """Run a graph step with a live progress box, store its result and redraw the page."""
    # Every model step passes the invite check here, unless the caller already reserved it.
    if not reserved and not _reserve_step():
        return
    try:
        graph = _graph(settings.model, settings.multi_query, settings.rerank)
        with st.status(PROGRESS_TITLE, expanded=True) as status:
            # The labels are the app's own fixed text, shown as plain text (T5.1).
            writer = ProgressWriter(status.text)
            result = step(graph, writer)
            # Stored before any further page call, so a waiting rerun cannot lose the turn.
            _store_result(result, question, settings.model)
            if writer.deferred is not None:
                raise writer.deferred
            status.update(label=PROGRESS_DONE, state="complete", expanded=False)
    except InputRejected as exc:
        if isinstance(exc, StaleDecision):
            # Show the pause the conversation really waits on, or none: a cleared panel on a
            # waiting thread would let a new question drop that pause half-done.
            current = exc.current
            st.session_state.pending = (
                {"result": current, "question": question}
                if current and current.status == "needs_approval"
                else None
            )
            # Redraw at once so the old panel disappears; the warning is shown after the rerun.
            st.session_state.stale_warning = str(exc)
            st.rerun()
        st.warning(str(exc))
        return
    except MissingAPIKeyError as exc:
        st.error(str(exc))
        return
    except TurnStopped as exc:
        # The step limit or a model timeout: the runner's fixed text, never the error's (T5.4).
        # It is raised only from inside the graph run: on a resume, after the pause was used up,
        # so no panel waits any more and the chat box opens again (code review round 1).
        _show_stop("warning", str(exc), drop_panel=True)
        return
    except Exception as exc:  # noqa: BLE001 - shown as a fixed message, never the error's text
        logger.warning("turn_failed", extra={"type": type(exc).__name__})
        # The error may come before the resume ran (the pause still waits) or after it used the
        # pause up (code review round 2): the panel goes only when the thread waits no more.
        # Asked only when a panel is open, so a failed new question costs no extra check.
        used_up = bool(st.session_state.get("pending")) and not _thread_waits(settings)
        _show_stop("error", TURN_FAILED_MESSAGE, drop_panel=used_up)
        return
    st.rerun()


def _render_shared_feedback_delete() -> None:
    """Offer to delete what this session shared as feedback, while it has shared something."""
    ss = st.session_state
    if ss.get("shared_feedback") and st.button("🗑️ Delete the questions and answers I shared"):
        deleted = delete_shared_feedback(ss.feedback_session)
        ss.shared_feedback = False
        st.toast(f"Deleted {deleted} shared record(s).")


def invite_status() -> str:
    """Return "active" when no code is required or this session's code is active; else why not."""
    if not config.INVITE_CODES_REQUIRED:
        return "active"
    return access.code_status(st.session_state.get("invite_hash"))


def _reserve_step() -> bool:
    """Count one model step for this session's code, or show the fixed limit message (T3.3)."""
    if not config.INVITE_CODES_REQUIRED:
        return True
    ss = st.session_state
    try:
        # Checked before the graph is even built: over a limit, no model call is made.
        access.reserve_step(ss.get("invite_hash"), ss.setdefault("invite_steps", {}))
    except access.AccessDenied as exc:
        if exc.kind == "invalid":
            ss.pop("invite_hash", None)
        st.warning(LIMIT_MESSAGES[exc.kind])
        return False
    return True


def _render_invite_gate(busy_shown: bool = False) -> None:
    """Ask for an invite code; keep only its hash in the session, never the code itself."""
    st.info(INVITE_GATE, icon="🔑")
    with st.form("invite_form", clear_on_submit=True):
        typed = st.text_input(
            "Invite code", type="password", max_chars=config.INVITE_CODE_MAX_CHARS
        )
        sent = st.form_submit_button("Start chatting")
    if not sent:
        return
    # Streamlit already cuts the widget's value to max_chars on the server; access checks the
    # length again before hashing, for any caller without the widget (2.9; security review T3.3).
    try:
        code_hash = access.accepted_code_hash(typed)
    except access.AccessDenied as exc:
        if not busy_shown:  # the same run already said the store is busy (code review T3.3)
            st.warning(LIMIT_MESSAGES[exc.kind])
        return
    if code_hash:
        st.session_state.invite_hash = code_hash
        st.rerun()
    st.warning(INVITE_WRONG)


def _thread_waits(settings: Settings) -> bool:
    """Return True unless the conversation is known to wait for no approval any more."""
    try:
        graph = _graph(settings.model, settings.multi_query, settings.rerank)
        return thread_waits(graph, st.session_state.thread_id)
    except Exception as exc:  # noqa: BLE001 - unknown: the panel is kept, as before T5.4
        logger.warning("pause_check_failed", extra={"type": type(exc).__name__})
        return True


def _show_stop(level: Literal["warning", "error"], text: str, *, drop_panel: bool) -> None:
    """Show a stopped turn's fixed message; a used-up panel is cleared and the page redrawn."""
    if drop_panel and st.session_state.get("pending"):
        st.session_state.pending = None
        # Redraw at once so the old panel disappears and the chat box opens; the message is
        # shown after the rerun, as for a stale decision.
        st.session_state.stop_message = (level, text)
        st.rerun()
        return
    (st.error if level == "error" else st.warning)(text)


def render_chat(settings: Settings) -> None:
    """Draw the conversation, the approval panel when the agent waits, and the input box."""
    ss = _state()
    if not config.get_api_key():
        st.info(
            f"Add `{config.API_KEY_NAME}` to `.streamlit/secrets.toml` to use the chat agent. "
            "The Browse tab works without it."
        )
        return

    st.info(
        "🤖 You are chatting with an AI assistant, not a person. Its answers are AI-generated and "
        "can be wrong. Please don't type names, exact ages, health information or contact details."
    )
    status = invite_status()
    if status != "active":
        # No valid code: no conversation, no approval panel and no input box (T3.3). The
        # retention watch keeps running, so a kept page copy still goes after 2 hours (2.7).
        if status == "busy":
            # The store could not be read: say so, rather than let a good code look wrong.
            st.warning(LIMIT_MESSAGES["busy"])
        _render_invite_gate(busy_shown=status == "busy")
        _watch_retention()
        # Withdrawing consent to shared feedback makes no model call, so it stays offered
        # behind the gate (legal review T3.3, round 2; GDPR Art. 7(3)).
        _render_shared_feedback_delete()
        return
    stale = ss.pop("stale_warning", None)
    if stale:
        st.warning(stale)
    stop = ss.pop("stop_message", None)
    if stop:
        # Only the app's own fixed texts are kept here (`_show_stop`, T5.4).
        level, text = stop
        (st.error if level == "error" else st.warning)(text)
    if not ss.history and not ss.pending:
        st.markdown("Ask about outings for your child. Try one of these:")
        examples = TRIP_EXAMPLES + EXAMPLES[:2] if settings.trip else EXAMPLES
        cols = st.columns(len(examples))
        for col, example in zip(cols, examples, strict=True):
            if col.button(example, use_container_width=True):
                ss.queued_question = example
                st.rerun()

    for i, message in enumerate(ss.history):
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                _render_answer(i, message, settings)
            else:
                # The parent's own text is shown as plain text.
                st.text(message["content"])

    if ss.pending:
        _render_approval(settings)

    _render_shared_feedback_delete()
    _watch_retention()
    typed = st.chat_input("Ask about events and places for kids…", disabled=bool(ss.pending))
    question = typed or ss.pop("queued_question", None)
    if question and not ss.pending:
        try:
            # Checked before the message is even shown or kept: rejected text is not stored.
            question = check_input(question)
        except InputRejected as exc:
            st.warning(str(exc))
            return
        # Reserved before the question is kept, so a refused step leaves no unanswered question.
        if not _reserve_step():
            return
        ss.history.append({"role": "user", "content": question})
        _run(
            lambda graph, progress: start_turn(
                graph,
                ss.thread_id,
                question,
                country=settings.country,
                city=settings.city,
                children=settings.children,
                trip=settings.trip,
                memory_on=settings.memory_on,
                auto_approve=settings.auto_approve,
                progress=progress,
            ),
            question,
            settings,
            reserved=True,
        )
