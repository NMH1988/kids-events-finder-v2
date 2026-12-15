"""The About tab: how the app works, its limits, privacy and data sources."""

import streamlit as st

from src import config
from src.tools.external import (
    ATTRIBUTION_GEOCODING,
    ATTRIBUTION_OSM,
    ATTRIBUTION_TICKETMASTER,
    ATTRIBUTION_WEATHER,
)


def invite_note() -> str:
    """Return the privacy line on invite codes, or nothing when codes are switched off (T3.3)."""
    if not config.INVITE_CODES_REQUIRED:
        return ""
    return (
        "\n- The chat needs an invite code. To limit costs, the app keeps only a scrambled form of "
        "the code (a hash), the day it was created, and the last day it was used with how many "
        "questions and decisions it was used for that day (at most "
        f"{config.INVITE_DAILY_LIMIT_PER_CODE} a day per code and "
        f"{config.INVITE_DAILY_LIMIT_PER_SESSION} per browser session). Your browser session's "
        "count is kept only while the session is open. The app does not record who uses a code, "
        "and the record is deleted when the code is withdrawn."
    )


def render_about() -> None:
    """Explain the pipeline, the human-in-the-loop step, privacy and attributions."""
    st.markdown(
        f"""
### How it works
1. **Agent (LangGraph):** the model decides which tools to call for your question.
2. **Advanced RAG:** the curated knowledge base is searched with multi-query rewriting,
   hybrid search (vector + BM25), metadata filters (country, city, age groups, indoor),
   Reciprocal Rank Fusion and optional LLM reranking.
3. **Live tools:** OpenStreetMap for nearby places, Ticketmaster for family events,
   Open-Meteo for the weather and for finding towns (geocoding).
4. **Human in the loop:** before any call to an outside service, you see what will be sent
   and can approve, edit or reject it.
5. **Grounding check:** every link in an answer must come from a tool result; any other link
   is removed before you see it.
6. **Feedback:** your 👍/👎 is stored locally to evaluate and improve the answers.
7. **Budget day trips (Germany):** regional train journeys from Transitous, a ticket
   comparison (Deutschlandticket, Länder-Tickets, Quer-durchs-Land-Ticket) calculated by
   the app from its fare table, the weather, and a budget check where you fill in the
   prices the app cannot know. The app does the arithmetic, never the AI model.
8. **Memory:** the conversation is kept while you use it (short-term memory; long chats are
   shortened before they are sent to the AI model). If you switch on "Remember our preferences
   on this computer", the assistant can also remember which kinds of places your family likes
   or avoids for later conversations (long-term memory).

### How results are ranked
Places come first from the curated knowledge base, then from live data. The order depends only on:
- the country and city you chose (and day-trip destinations from that city);
- whether a place suits every chosen age group;
- indoor or outdoor, when you ask for rainy-day plans or the forecast shows rain;
- how well the place matches your question (text and meaning search, optionally reranked by an
  AI model);
- only if you switched on long-term memory: the kinds of places your family likes or avoids.
  The assistant is told to put your current question first.

No place pays to be listed or ranked, there are no ads and no affiliate links, and free places
are never pushed down.

### Who this app is for
For parents and carers aged 18 and over; it is not meant to be used by children. You are always
talking to an AI assistant, and every answer is labelled as AI-generated.

### Limits
- Suggestions can be wrong or out of date. Check opening times, prices, age limits and
  accessibility on the official website before you go.
- Only {", ".join(config.COUNTRIES.values())} are supported.
- The app does not judge safety; parents stay responsible for supervising their children.

### Privacy
- No account, no tracking, no cookies for advertising or analytics.{invite_note()}
- Children are described only as "Child 1", "Child 2" with an age group; the app never asks for
  names, exact ages or health information. A simple check tries to stop messages that contain
  them, or contact details, before anything is sent; it cannot catch every wording, so please
  leave them out yourself. The app does not handle questions about a child's development or about
  accessibility needs (e.g. wheelchair access): please check accessibility on the venue's
  official website.
- **AI model ({config.AI_PROVIDER_NAME}; model and embedding providers possibly outside the EU,
  e.g. in the US or Asia):** receives your question, the country and city, the children's age
  groups and, when trip planning is on, the budget, the number of adults, Deutschlandticket
  holders and the budget items, so it can plan the trip; from the approval panel, your
  reason when you reject a step and the values you edit; and, when long-term memory is on,
  the remembered preferences.
- **Map, event, weather and train services** receive only town or city names (or their
  coordinates), the country, dates, times and place categories; never the age groups, budget or
  family size.
- Conversations are deleted from the server when you start a new one. After 2 hours without use
  the agent's copy is deleted automatically (checked every 5 minutes); the copy shown on your open
  page is removed within a few minutes, or when you close it.
- Long-term memory is off unless you switch it on in the sidebar; it is offered only when the
  app runs on your own computer. It keeps only fixed choices (a kind of place, or indoor /
  outdoor, and whether your family likes or avoids it), only when your own message mentions that
  kind of place, and only after you approve the save in the approval panel, where you see the
  kind of place and "likes" or "avoids". No names, ages, places you visited, budget or messages
  are kept. It is saved
  in a file on the computer that runs this app, shared by everyone who uses the app there, and
  sent to the AI model with each question while the switch is on. Switching it off stops this
  from your next question; what you said earlier stays in the current conversation until you
  start a new one. Each preference is deleted {config.LONG_TERM_MEMORY_RETENTION_DAYS} days after
  it was saved (if the app is not running then, when it next starts), and "Forget everything" in
  the sidebar deletes all of them at once.
- No AI tracing or analytics services are used, and the app's logs never contain your messages.
- Feedback: only the 👍/👎 and technical facts are saved on this app's server, and deleted after
  90 days. Your question and the answer are saved only if you tick the box to share them; you can
  delete them again while the page is open. After you close the page they can no longer be matched
  to you and are deleted after 90 days.

### Data sources
- Curated knowledge base: the project's own short descriptions, with links to official websites.
- {ATTRIBUTION_OSM}
- {ATTRIBUTION_TICKETMASTER}
- {ATTRIBUTION_WEATHER}
- {ATTRIBUTION_GEOCODING}
- Journeys by [Transitous](https://transitous.org/sources/) (see its data sources); German
  timetables by DELFI e.V. and others; street data © OpenStreetMap contributors.
- Ticket prices: copied by hand from bahn.de with the date they were checked. Always check
  the current price and area before you buy.
- Directions open in Google Maps.
"""
    )
