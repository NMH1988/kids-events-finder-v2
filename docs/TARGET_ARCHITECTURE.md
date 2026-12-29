# Target architecture: a TypeScript front end on the Python agent

**Status:** written 2026-12-15 at the owner's request; the owner accepted all recommendations
D1-D10 (section 13) the same day. Nothing is built. The Capstone is finished (owner, 2026-12-15), so
there is no deadline; the work goes ahead as tickets through the QRSPI workflow, each with acceptance criteria the owner
approves, and the items marked **[verify]** are checked in the ticket that adopts them. Until a
ticket builds a part, this repository's own `CLAUDE.md`, `docs/LEGAL_COMPLIANCE.md` and
`docs/THIRD_PARTY_TERMS.md` describe the product and win where this document differs. Review
round 1 of the planning PR (2026-12-15) corrected sections 2, 6 and 7 and added the open
questions under section 13; it changed none of D1-D10.

**The owner's request (2026-12-15):** a UI framework better suited than Streamlit, because the
interface matters a lot and the app will grow many more features; a back end designed tightly
with it; strong security; research into the UI of successful apps; and, since the app is about
outings for children, joyful colours and interactions with animation. Work in a folder of its own,
separate from FitKompass.

**Serves:** Capstone: none (the Capstone is finished; its "Interactive prototype" was met by
Streamlit). Beyond the brief (owner's request); it plans T4.1 (issue
#7, "Switch the front end to a PWA") and prepares T3.2, T3.3, T4.2 and T4.3. Legal
(`docs/LEGAL_COMPLIANCE.md`): 1.1-1.4, 2.1, 2.6-2.11, 3.1-3.4, 4.1-4.3, 5.3, 5.4, 6.1, 6.4, 7.1.

**How it was made:** a survey of the Capstone repository (the agent runner, the graph, the tools,
config limits, the legal rules and the approved UI spec), then web research on 2026-12-15 into
front-end frameworks, component and animation libraries, published design principles of
well-known consumer apps, streaming human-in-the-loop with LangGraph, and web and LLM security
standards. Facts about outside projects marked **[verify]** come from secondary sources or memory
and must be checked on the project's own page before adoption (6.4 asks for the licence check
anyway).

---

## 1. Summary

| Layer | Choice | Why, in one line |
|---|---|---|
| Web framework | **React 19 + TypeScript, TanStack Start on Vite**: public pages prerendered to static HTML, the app part as a client-side SPA; **no Node server in production** | Public pages (places, about, legal) must load fast and be found; the API stays the only server, so the attack surface stays small |
| Routing and data | TanStack Router (type-safe routes and search params) + TanStack Query (cache, retries) | Filters such as country, city and age group live in the URL, shareable and typed |
| Look and components | **Tailwind CSS v4 + shadcn/ui on Base UI primitives**, our own design tokens (`DESIGN_SYSTEM.md`) | Full control of a joyful, original look; accessible behaviour from the primitives; all MIT |
| Motion | **Motion** (motion.dev) for UI motion, the native View Transitions API for page changes, **Rive runtime** for a few illustrated moments | Spring physics and layout animation in React; vector animations made for us, not stock files |
| Forms and validation | React Hook Form + Zod; the server validates again with Pydantic | The approval panel's editable fields and the trip settings, typed on both sides |
| API contract | FastAPI's OpenAPI → generated TypeScript client (`@hey-api/openapi-ts`); a typed event union for the stream | One contract, checked in CI: a renamed field breaks the build, not the parent's screen |
| Back end | **FastAPI, a modular monolith** that wraps today's `src/` unchanged (agent, RAG, tools, privacy check, fares, budget, grounding) | 2,215 tests and every legal safeguard keep working; `runner.start_turn` / `resume_turn` already form the service layer |
| Agent transport | **Server-Sent Events** over `fetch` (POST) for progress, approval pauses and the answer | One-way streaming is all the agent needs; simpler and safer than WebSockets |
| Sessions | Anonymous server-side session in an **HttpOnly `__Host-` cookie**; accounts with passkeys later (decision D6) | No token or personal data in JavaScript or in the browser's storage |
| Data | Phase 1: SQLite + embedded Chroma in one container. Phase 2: PostgreSQL (EU) for sessions, checkpoints, feedback and counters | Start simple; the retention rules (2.7) move into the database with TTLs |
| Mobile | PWA first (T4.1); a native app later with Expo, sharing the API client, the tokens and the logic | Parents need nothing but a link; no store review for the first version |
| Hosting | One API container + Caddy serving the static build and proxying `/api`, on an EU host pinned to Germany | Same origin, so no CORS; one TLS endpoint; matches the deployment checklist |

The rest of this document explains each choice and how the parts fit together.

## 2. What the current app gives us

The Capstone app is a strong back end behind a Streamlit page. The parts to keep as they are:

- **`src/agent/runner.py`** is already the service layer: `start_turn(graph, thread_id, text, country=, city=, children=, trip=, memory_on=, auto_approve=, progress=)` and `resume_turn(graph, thread_id, decision, turn_start_index=, auto_approve=, memory_on=, expected_ids=, expected_pause=, progress=)` return a `TurnResult` (`status` "done" or "needs_approval", `answer`, `pending_tool_calls`, `pause_id`, `tools_used`, `calculations`, `grounding`, `remembered`, tokens, seconds). The `progress` callback becomes the stream's progress events; `pause_id` and `expected_ids` become the approval API's stale-decision guard (`StaleDecision`).
- **Checks that must run on the server**, never in the browser: `src/privacy_check.py` on every free-text field (2.6), `check_place_name` on place fields, `decision_problem` and `too_deep` on decisions, the length limits in `src/config.py` (`MAX_USER_MESSAGE_CHARS` 1000, `MAX_REJECT_REASON_CHARS` 300, `MAX_EDIT_VALUE_CHARS` 400, `MAX_DECISION_CHARS` 5000; 2.9), the grounding check (4.3) and money in `src/fares.py` / `src/budget.py`.
- **Data and rules:** `data/knowledge_base.json`, `data/fares.json`, the Chroma index, the system prompt (owner approval needed for changes, T1.5), retention constants (`CONVERSATION_RETENTION_SECONDS` 2 h, feedback 90 days, memory 30 days).
- **The approved meaning of colours** (`docs/design/ui-design-spec.md`): blue for outside services, green for money that fits, violet for the AI, orange for the day trip, yellow for waiting, gray for secondary facts. `DESIGN_SYSTEM.md` keeps these meanings with a brighter palette.

What Streamlit limits today, and the new stack removes: no CSS or custom components (3.4 and the spec forbid `unsafe_allow_html`), so no rounded tiles, no journey timeline, no colour per card, no animation; the whole script reruns on each click; no real mobile layout or installable app; the client IP and headers are hard to reach (T3.3's per-IP limit); public pages cannot be indexed.

## 3. Front-end research and choice

### 3.1 What this product needs from a framework

1. **A joyful, original interface with animation**: full control of layout, CSS and motion.
2. **Mobile first**: most parents plan on the phone; installable as a PWA (T4.1); a native app later.
3. **Public pages that load fast and can be found**: the places catalogue ("Browse"), the about and privacy pages, later city pages. FitKompass lives behind a login; this app does not, which is the main reason its choice differs.
4. **A streamed chat with human-in-the-loop pauses**: progress, approval cards, editable fields, then the answer.
5. **A small attack surface and no outside loads** (3.4): no CDN, no third-party fonts or scripts.
6. **Room to grow**: maps, saved trips, accounts, notifications, activity variety (T4.2), a native app.
7. **One language the owner learns once**: TypeScript, shared with FitKompass's planned front end.

### 3.2 Options compared

| Option | Strengths | Weaknesses for this app | Verdict |
|---|---|---|---|
| **Next.js 16 (App Router, Server Components)** | Largest ecosystem; SSR, SSG, streaming built in | Needs a Node server next to the Python API (two servers holding secrets and sessions); Server Components had critical remote-code-execution flaws ("React2Shell", CVE-2025-55182, December 2025; two more out-of-band fixes in October and November 2026 per secondary sources); tied to Vercel's hosting model | Not chosen: power we do not need, at a security cost |
| **TanStack Start 1.x (React, on Vite)** | Stable since 2026-10-13; type-safe routes and search params; static prerendering and an SPA mode, so it can ship as plain files **[verify both modes on the docs before T4.1]**; same router as FitKompass's plan | Young (requires Vite 8); smaller ecosystem than Next.js | **Chosen**, in static + SPA mode |
| React + Vite SPA (TanStack Router only) | Simplest; what FitKompass plans | No prerendered HTML for public pages (slow first paint on a phone, weak search indexing) | Fallback if Start's static mode disappoints |
| React Router v7 (framework mode) | Mature; prerendering | Router API less type-safe than TanStack's; a second router to learn next to FitKompass | Good, but no advantage here |
| Astro + React islands | Best for content pages; zero JS by default | Two frameworks to learn; the app part (chat, approvals) is all island | Consider only for a separate marketing site later |
| SvelteKit (Svelte 5) | Small bundles; animation built in (`svelte/transition`, `svelte/motion`); simple | Smaller hiring pool and library ecosystem; no React Native path for the native app; the owner learns two stacks | Not chosen |
| Flutter web | One code base for web and native; rich animation | Canvas rendering: weak accessibility and search indexing, large first download; Dart | Not chosen for a web-first product |
| Python UI (Reflex, NiceGUI, FastHTML, Mesop) | Stay in Python | Limited control of design and motion; small ecosystems; the same ceiling we hit with Streamlit | Not chosen |

### 3.3 The front-end stack, line by line

| Need | Library | Licence (check per 6.4) |
|---|---|---|
| UI | React 19, TypeScript 5.x | MIT, Apache-2.0 |
| Framework, build | TanStack Start + Router, Vite | MIT |
| Server state | TanStack Query | MIT |
| Components | shadcn/ui components copied into `web/src/components/ui`, on Base UI primitives (shadcn's default since 2026) | MIT |
| Styling | Tailwind CSS v4 (CSS-first `@theme` tokens) | MIT |
| Motion | `motion` (motion.dev, formerly Framer Motion) | MIT **[verify]** |
| Illustrated animation | `@rive-app/react-canvas` runtime; the `.riv` files are made for us; its WASM file self-hosted (`RuntimeLoader.setWasmUrl`), because by default it loads from a CDN **[verify]** (3.4) | MIT runtime **[verify]**; the Rive editor is a paid tool; who holds the rights in exported files is checked in Rive's terms by hand |
| Small celebration | `canvas-confetti`, used once per finished trip plan at most (D4) | ISC **[verify]** |
| Icons | Lucide, plus emoji and our own illustrations | ISC |
| Fonts | Self-hosted from `@fontsource` packages: a rounded heading font and a readable body font (D5) | Packages MIT; fonts SIL OFL 1.1: an owner decision under 6.4 |
| Forms | React Hook Form + Zod | MIT |
| Markdown in answers | `react-markdown` + `rehype-sanitize`, no raw HTML, no images (section 7.4) | MIT |
| PWA | `vite-plugin-pwa` (Workbox) | MIT |
| Map (later, D8) | MapLibre GL JS + a self-hosted PMTiles file (Protomaps), fonts and sprites self-hosted | BSD-3-Clause; OSM data ODbL with attribution |
| API client | `@hey-api/openapi-ts` | MIT |
| Tests | Vitest, Testing Library, Playwright, axe-core, MSW | MIT, Apache-2.0, MPL-2.0 (axe-core: unmodified use is allowed under 6.4) |

### 3.4 Mobile, later

Phase 1 is a responsive PWA: installable, with an offline app shell (the lawyer question from T4.1
on consent for the offline cache, 3.2, stays open). A native app comes only when a feature needs it
(reliable push on iOS, background location): Expo in the same monorepo, sharing
`packages/api-client`, `packages/tokens` and the pure TypeScript logic; screens are rebuilt with
React Native components. That is why the logic lives outside components from day one.

## 4. Lessons from successful consumer apps (principles only)

The research read published design guidelines and case studies of well-known consumer apps
(sources in section 14). We take **principles**, never a look: no other app's layout, colours,
icons, illustrations, characters or wording, and no app named as a model in the product (the
owner's rule of 2026-11-25; UrhG, DesignG, § 4 Nr. 3 UWG; 6.1). The principles:

1. **Get to the point.** The answer is the hero: one tap from opening to "ideas for this weekend". Motion explains a change and never delays the task.
2. **Rounded shape language and a few strong colours.** Rounded corners everywhere, no pointy shapes; a small palette that stays legible at small sizes; one meaning per colour.
3. **Motion with rhythm and intent.** Every animation has a beat and a reason: something appeared, moved, finished. Short (120-320 ms) for controls, a little longer for celebrations.
4. **Personality from illustration and words, not from tricks.** Warm micro-copy ("Here are 3 sunny ideas near Leipzig"), illustrated empty states, playful icons.
5. **Discovery by category.** A scrollable row of category chips with emoji (indoor, playground, museum, animals, water, train trip) above the results; filters stay visible as chips.
6. **Cards that answer the next question.** Each place card shows why it fits (age group, indoor/outdoor, price known or not), then two clear actions: Website and Directions.
7. **Journeys as a timeline.** Departure and arrival large, changes as stops on a line, live delays as a badge.
8. **Trust is designed.** Where data comes from (sources), what is AI-generated, what will be sent before it is sent: shown, not hidden in a menu.
9. **Calm for the parent.** No streaks, points, countdowns or nagging. Joy comes from the content and the motion, not from pressure (4.2).

**The line we keep:** the app is for adults (1.1) and addresses parents only (5.4, UWG Annex
No. 28). Playful means warm, colourful and alive, like a good children's museum's adult signage,
not a game aimed at children. That rules out a mascot that speaks to children, game rewards, and
any wording addressed to a child (D3).

## 5. Information architecture

Mobile first, for phone, tablet and desktop: a bottom tab bar on the phone, a narrow side rail on
the tablet and a side rail on wide screens. The three layouts, their widths and the two rules for
every screen are in `DESIGN_SYSTEM.md` 4.1 (owner decision 2026-12-29).

| Tab | What | Rendering |
|---|---|---|
| **Discover** (home) | Greeting with city and weather strip (the city only from the fixed list of knowledge base cities, so no free text reaches Open-Meteo without the approval pause; its register row and About-page line come with slice 1, 2.6), category chips, "This weekend" cards from the knowledge base (no model call), a big "Ask for ideas" entry | Prerendered shell + client data |
| **Ask** | The agent chat: settings line ("Your next question uses: Leipzig · Child 1: 3-5 · Child 2: 6-9 · day trip off"), streamed progress, approval cards, answer cards, trip plan box, feedback | Client only (needs a session) |
| **Places** | The curated catalogue with filters in the URL (`/places/de/leipzig?age=3-5&indoor=1`); one page per place | **Prerendered** at build time from `data/knowledge_base.json` |
| **Trip** (day trip by train, DE) | Budget, adults, Deutschlandticket holders; the last trip plan; later saved trips (D6) | Client only |
| **More** | Family settings (children as age groups only), long-term memory switch and "Forget everything", About and privacy, Impressum, sources and licences | About, privacy, Impressum and licences prerendered |

The AI notice stays above the chat (4.1); Impressum and privacy are reachable from every screen
(7.1).

## 6. The back end

### 6.1 Shape: a modular monolith around today's core

```
kids-events-finder-v2/
  src/                         today's core, unchanged and at the root while Streamlit runs
                               (agent/ rag/ tools/ prompts/ privacy_check.py grounding.py ...);
                               whether it later moves into api/ is the layout question of T6.1
  app.py  views/               the Streamlit app, until slice 8
  api/                         Python 3.14, FastAPI; a package (api/__init__.py), run as
                               `uvicorn api.app.main:app`, so it never clashes with app.py
    app/
      main.py                  app factory: middleware, routers, lifespan (graph, index, cleaner)
      routers/                 conversations.py, places.py, trips.py, memory.py, feedback.py, meta.py
      schemas/                 Pydantic request and response models = the OpenAPI contract
      services/                ConversationService, PlaceService, TripService, MemoryService
      security/                sessions, CSRF/origin check, rate limits, spend guard, headers
      infra/                   checkpointer, store, database, HTTP client, cache, clock
      events.py                the stream's event types and SSE encoding
    tests/                     API tests (package api.tests, added to pytest's testpaths)
  tests/                       today's tests, unchanged
  web/                         TanStack Start app (section 3.3)
  packages/
    api-client/                generated from api's OpenAPI (CI fails if it is out of date)
    meta/                      meta.json: the public texts (AI notice, attributions, version),
                               exported from the API's model (CI fails if it is out of date)
    tokens/                    design tokens as JSON → CSS variables and later React Native
  docs/  .github/workflows/  Caddyfile  compose.yaml
```

Rules that carry over from `CLAUDE.md`: business logic in `src/` and `api/app/services/`,
routers only translate HTTP; settings and limits in `src/config.py`; model clients only from
`src/llm.py`;
one-line docstrings; tests mock every model and network call. A router never calls a tool or the
model directly; it calls a service, which calls the runner.

### 6.2 API surface (version 1)

All under `/api/v1`, JSON, same origin. State-changing calls need the session cookie, the
`X-Requested-With: kof` header and a matching `Origin` (section 7.2).

**Turn state stays on the server.** When a turn starts, the service stores with the conversation
the turn's `start_index` (from `TurnResult.start_index`) and its context (country, city, age
groups, trip), and passes `start_index` to `resume_turn`. The switches follow one rule:
`auto_approve` and `memory_on` are always read from the session's **current** settings on the
server at every step, never from a request body, as 2.8 and 2.11 say and today's app does. So
switching memory off wins at the next step, also during a pause; and a save that paused while
memory was off is decided by the switch at approval time (owner decision of 2026-11-26 in 2.11,
`tests/test_memory.py::test_switching_memory_on_during_a_pause_saves_the_approved_save`).

| Method and path | Purpose | Notes |
|---|---|---|
| `POST /session` | Create or refresh the anonymous session | Sets the `__Host-kof_session` cookie; no body |
| `GET /places?country=&city=&age=&indoor=&category=` | Catalogue search without a model | Public, cacheable; also used at build time to prerender |
| `GET /places/{id}` | One place | Public |
| `POST /conversations` | Start a conversation | Returns `{id}`; bound to the session |
| `GET /conversations/{id}` | The current state after a reload or a dropped stream: the open pause or the last answer | Bound to the session |
| `DELETE /conversations/{id}` | "New conversation" | Deletes the checkpoint at once (2.7) |
| `POST /conversations/{id}/turns` | Ask a question; **responds with an SSE stream** | Body: text, country, city, children (age groups), trip, memory_on, auto_approve |
| `POST /conversations/{id}/decisions` | Approve, edit or reject the paused steps; **responds with an SSE stream** | Body: `pause_id`, `call_ids`, action, edits, reason, mapped by the service to the runner's decision (`action`, `tool_calls` with their ids kept, `feedback`); `StaleDecision` → event `stale` |
| `POST /trips/compare-tickets` | Ticket comparison in code | No model; family from the session's settings |
| `POST /trips/budget-check` | Budget sums in code | No model |
| `GET /memory`, `DELETE /memory` | List and "Forget everything" | See D7 for where memory lives |
| `POST /feedback`, `DELETE /feedback/shared` | 👍/👎, optional shared text with consent | 90-day retention |
| `GET /meta` | AI notice text, attributions, limits, feature flags | Public |

### 6.3 The agent behind the API

LangGraph's graph is synchronous today (`_execute` streams chunks to a callback). The API runs a
turn in a worker thread (`anyio.to_thread.run_sync`) and bridges the callback into a memory object
stream that the SSE response drains. The callback hands each label to the event loop with
`anyio.from_thread.run(send_stream.send, label)` (or `loop.call_soon_threadsafe(queue.put_nowait,
label)`), never with `asyncio.Queue.put` from the thread, which only creates a coroutine that is
never awaited and drops every label without an error. The SSE generator closes the receive end of
the stream in a `finally` block, so after a disconnect the next `send` raises, `_report` drops the
callback and the worker thread runs on to the end of the turn instead of blocking forever; a
test disconnects a client mid-turn and checks that the lock is released when the turn ends.
The service catches `StaleDecision` before
`InputRejected`, its parent class, so a stale decision becomes a `stale` event and not a
`rejected_input` one.

```mermaid
sequenceDiagram
    participant P as Parent (web)
    participant A as FastAPI
    participant R as runner (src)
    participant G as LangGraph + checkpointer
    participant T as Outside tool
    P->>A: POST /conversations/{id}/turns (text, context)
    A->>A: session, origin, rate limit, spend guard, length + privacy check
    A->>R: start_turn(..., progress=queue.put)
    R->>G: stream until done or interrupt
    G-->>A: progress labels
    A-->>P: event: progress {label}
    G-->>R: interrupt (pause_id, tool calls)
    R-->>A: TurnResult needs_approval
    A-->>P: event: approval {pause_id, steps[fields, services]}
    P->>A: POST /decisions {pause_id, call_ids, action, edits}
    A->>A: checks: pause still current, edits only in editable fields, privacy check
    A->>R: resume_turn(..., expected_pause, expected_ids)
    R->>G: Command(resume=decision)
    G->>T: approved call (place names, dates only)
    G-->>R: answer + grounding
    R-->>A: TurnResult done
    A-->>P: event: answer {blocks, sources, calculations, grounding}
```

**The stream's events** (a discriminated union in `app/events.py`, exported as JSON Schema and
generated into TypeScript): `progress` (fixed labels from `config.PROGRESS_TOOL_LABELS`, `PROGRESS_START`, `PROGRESS_APPROVAL`, `PROGRESS_GROUNDING`, `PROGRESS_NEXT_STEP` and `PROGRESS_UNKNOWN_TOOL`),
`approval` (pause id and one entry per step: title, services contacted, editable fields with
types and limits), `answer`, `calculations` (ticket comparison, budget, from tool results),
`remembered`, `stale`, `rejected_input` (which kind of data, never the words, 1.4), `error`
(fixed message and an error type, no details). Every event has a sequence number; the client
ignores duplicates.

**Answers as blocks.** Today the answer is Markdown. The API returns it as typed blocks so the
front end can render joyful cards without trusting model text: `text` (sanitized Markdown, no
images or HTML), `place` (name, short description, age groups, indoor flag, **verified** website
URL, directions URL built in `src/geo.py`), `event`, `journey`, `weather`. Only URLs that passed
the grounding check appear; the block builder is server code, not the model. Building blocks from
tool results is T5.3's idea (trip plan box) carried to every answer.

**One run per conversation.** A per-conversation lock refuses a second turn or decision while one
runs (HTTP 409), which also closes double-click races. The lock is held until the worker thread
has really ended, not until the HTTP response ends: a thread cannot be cancelled, so a turn whose
client disconnects runs to its end (spending its tokens), and its result is read back from the
checkpoint with `GET /conversations/{id}` after a reload. The lock, the counters and the
checkpointer of phase 1 live in one process, so phase 1 runs **one uvicorn worker**; more workers
come only with PostgreSQL, a shared lock (an advisory lock) and shared counters.

### 6.4 Data and retention

| Data | Phase 1 | Phase 2 | Retention (2.7) |
|---|---|---|---|
| Sessions | SQLite | PostgreSQL | 2 h idle, as conversations |
| Conversation checkpoints | `langgraph-checkpoint-sqlite` | `langgraph-checkpoint-postgres` | Deleted on "New conversation" and after 2 h idle, by the background cleaner |
| Knowledge base index | Embedded Chroma (OpenRouter embeddings only), inside the API process, never on a port of its own (T2.6) | Same, or pgvector (D9) | Rebuilt after a knowledge base change |
| Feedback | SQLite | PostgreSQL | 90 days; shared text only with consent |
| Long-term memory | See D7 | | 30 days after last save; "Forget everything" |
| Rate and spend counters | SQLite / in-process | PostgreSQL (or Redis) | End of day |
| Logs | stdout, event names and error types only (2.10); uvicorn's access log off and Caddy without an access log, because request lines would carry query strings such as `?age=3-5` (2.7) | Same; an access log, if ever needed, logs the path without the query | A fixed period, set and recorded before any deployment |

No personal data is ever written to the browser's storage except what a feature the parent
switches on needs (3.2): the family settings stay in the server session by default; if the parent
asks to "remember these settings on this phone", they go to `localStorage` as age groups only.

## 7. Security

The app holds children's age groups, trip budgets and free text that could contain personal data,
and it spends money on every model call. Security is designed in layers, mapped to OWASP ASVS 5.0
for the web part **[verify chapter numbers]** and the OWASP Top 10 for LLM Applications 2025 for
the agent.

### 7.1 Sessions and identity
- Anonymous session: 256-bit random id in a cookie named `__Host-kof_session`: `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/`, no `Domain`, a session cookie with no lifetime beyond the 2-hour idle limit. The server stores only the id's hash. It is set only when the parent starts Ask or Trip, never on Discover, Places or About, so it is storage strictly necessary for a service the parent asked for (§ 25(2) No. 2 TDDDG, read 2026-12-15 by the legal review; a lawyer confirms before launch). Slice 2 adds a 3.2 line and the privacy text.
- Conversations are bound to the session: every request checks that `conversation_id` belongs to the session (no IDOR); ids are random UUIDs, never counters.
- No JWTs and no tokens in JavaScript or `localStorage`.
- Accounts later (D6): passkeys (WebAuthn) first, an email link as fallback; no social sign-in (it would add a processor and a third-country transfer).

### 7.2 The web layer
- **Same origin only:** Caddy serves the web build and proxies `/api`; CORS stays off.
- **CSRF:** `SameSite=Lax` plus a required custom header and an exact `Origin` check on every state-changing request.
- **A strict Content Security Policy enforces 3.4 in the browser:** `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'; require-trusted-types-for 'script'; upgrade-insecure-requests`. Any accidental load from another host is blocked and shows up in tests. If the prerendered HTML carries inline scripts (hydration data, **[verify]** for TanStack Start), a nonce is impossible on static files: the build computes their SHA-256 hashes and writes them into a generated file that the committed `Caddyfile` loads with `import`, so the committed file never drifts. Trusted Types get a named policy (`trusted-types kof`) created once by the app, with no `'allow-duplicates'`; a library that writes strings to a script sink must go through it or is replaced. Motion animates through inline style properties set from JavaScript, which `style-src 'self'` allows; check this in the first slice. Every Playwright run listens for `securitypolicyviolation` events and fails on any.
- Other headers, exact values: `Strict-Transport-Security: max-age=31536000; includeSubDomains` (preload later, and only on the real host name, never on `localhost`); `X-Content-Type-Options: nosniff`; **`Referrer-Policy: no-referrer`** (a venue's site does not learn which page or filters led there); `Permissions-Policy: accelerometer=(), autoplay=(), camera=(), display-capture=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), midi=(), payment=(), publickey-credentials-get=(), usb=(), xr-spatial-tracking=()` until a feature needs one; `Cross-Origin-Opener-Policy: same-origin`; `Cross-Origin-Resource-Policy: same-origin`.
- Local runs and CI use Caddy's internal certificate authority (`tls internal`) on `localhost`, so the headers are tested over HTTPS; the HSTS header is sent only by the production site block, so no developer's browser pins `localhost`.
- Outbound links: `rel="noopener noreferrer nofollow"`, `target="_blank"`; only grounded URLs; the link text never hides a different domain.
- Input: Pydantic models with `extra="forbid"`, strict types and the length limits of `src/config.py` on every field; request body size limit at Caddy and in FastAPI; the privacy check on every free-text field before anything is sent (2.6).
- Errors: fixed messages and an error type; no stack traces, URLs or tool errors that could hold a key (the Ticketmaster URL rule, THIRD_PARTY_TERMS rule 2).

### 7.3 Abuse and spend protection (OWASP LLM10)
- Rate limits per session and per (keyed, hashed, day-scoped) IP at the API; stricter limits on turns and decisions than on catalogue reads. The per-IP limit needs the owner's decision and a register row (T3.3 notes).
- A **spend guard**: a daily ceiling on model calls and tokens for the whole app, checked before every model call; over the ceiling the chat shows a fixed message and Browse keeps working.
- Invite codes before any public use (T3.3): hashes and counters only.
- Bot protection without a third party: a self-hosted proof-of-work challenge (for example ALTCHA, MIT **[verify]**) on session creation if abuse appears; no reCAPTCHA or similar (3.1, 3.4).
- Timeouts on every outside call and on the whole turn; `AGENT_RECURSION_LIMIT` stays.

### 7.4 The agent (OWASP Top 10 for LLM Applications 2025)

| Risk | Control in this design |
|---|---|
| LLM01 Prompt injection (direct and through retrieved text or tool results) | Today's checks stay in `src/`; tool arguments validated by schemas; place fields only through `check_place_name`; human approval before every outside call; the family and other known values injected from state, never written by the model |
| LLM02 Sensitive information disclosure | Privacy check on all free text; outside services get only place names, coordinates, country, dates and category; age groups only to the model (1.3) |
| LLM05 Improper output handling | Answers as server-built blocks; Markdown sanitized (no raw HTML, no images, no `javascript:` links); only grounded URLs; React escapes text by default; Trusted Types in the CSP |
| LLM06 Excessive agency | Tool allowlist; `TOOLS_ALWAYS_REVIEWED` (memory saves and the budget check); the decision endpoint accepts edits only to the fields the approval event listed, checked against the pause it names |
| LLM07 System prompt leakage | No secrets or internal URLs in the prompt; the prompt is public in the repository anyway |
| LLM10 Unbounded consumption | Rate limits, spend guard, token caps, timeouts, one run per conversation |

### 7.5 Secrets
- Keys only in the server's environment or the host's secret store, read only through `config.get_secret()`, which already falls back to the environment; it tries `st.secrets` first, so an API process started from the repository root would also read `.streamlit/secrets.toml`: slice 2 decides how the API reads keys from the environment only. Never in the web build, the client, logs, errors or tests (owner's rule 2).
- CI checks that the web build output contains no string that looks like a key and no URL of another host (a script scans `web/dist`).
- The web build gets only public settings, injected at build time from a typed allowlist.

### 7.6 Supply chain
- pnpm with a committed lockfile; install scripts of dependencies off by default (pnpm 10) and allowed one by one; a minimum release age for new versions **[verify the pnpm setting name]**; Dependabot or Renovate; `pip-audit` in CI. `pnpm audit` is not run in CI (owner decision 2026-12-15: npm's Open-Source Terms keep its results for our own use, and CI logs are public); GitHub's Dependabot alerts cover npm.
- A licence check in CI for every npm and Python dependency as an **allowlist** of declared licences: 6.4's licences plus the owner's recorded decisions, read from `data/licence_decisions.json`, referenced from 6.4 (once T2.3 creates `docs/THIRD_PARTY_LICENCES.md`, that register points to the file and a docs-layout test checks that the two agree, so the decisions have one record); any other declared licence fails, including LGPL, CC-BY or BlueOak. A checker sees only what packages declare: bundled parts stay with T2.3's offline listing. Packages whose decision is still open in T2.2 or T2.3 sit on a short pending list that the check reports on every run without failing, each line naming its ticket; a new dependency can never be added to it. A generated licences page in the app (the deployment checklist asks for one).
- An SBOM (CycloneDX) per release; the API image built from a pinned slim base, run as a non-root user with a read-only file system.
- Python dependencies locked with hashes (`uv lock` or `pip-compile --generate-hashes`).

### 7.7 Privacy by design in the front end
- No analytics, pixels or error-reporting services (3.1, 2.10); if usage numbers are wanted later, count events on the server without identifiers (an owner decision first, 3.3).
- No third-party embeds: maps only from self-hosted tiles (D8), no video embeds, no social buttons.
- `prefers-reduced-motion` and `prefers-color-scheme` are read in CSS only; no fingerprinting.
- The AI disclosure (4.1): notice above the chat, an "AI-generated" badge on every answer and the hidden `data-ai-generated="true"` marker on the answer element, tested in Playwright.

## 8. Deployment

Not before the "Before a public deployment" checklist in `docs/LEGAL_COMPLIANCE.md` is done: own
AI account with a DPA and zero data retention, a new embedding model, Impressum and
Datenschutzerklärung, hosting DPA with servers in Germany, Overpass and Transitous limits, invite
codes, and the rest of that list. Until then the app runs locally with synthetic data only (8).

The target shape: `compose.yaml` with two services, `api` (uvicorn, one or two workers, the Chroma
index on a volume that only the build step writes and `api` mounts read-only, opened embedded;
Chroma never gets a container or a port of its own until a chromadb release fixes its four
server advisories, T2.6) and `caddy` (TLS, security headers, static files with long cache for hashed
assets, `/api` proxy with request size and time limits). PostgreSQL as a managed EU database or a
third container in phase 2. Deploys from CI after all checks pass; database migrations with
Alembic.

## 9. Testing

| Level | Tool | What |
|---|---|---|
| Core | pytest (today's 2,215 tests) | Unchanged; they keep guarding the legal rules |
| API | pytest + httpx `AsyncClient`, fake model | Every endpoint, the SSE event sequence, stale decisions, session binding, CSRF and origin checks, limits, headers |
| Contract | Schemathesis on the OpenAPI schema **[verify licence]**; CI regenerates the client and fails on a diff | The front end and back end agree |
| Components | Vitest + Testing Library + MSW | Approval card, answer blocks, trip plan, forms, reduced-motion behaviour |
| End to end | Playwright against the API with a fake model | Ask → approve → answer; reject with reason; reload during a pause; AI marker present; no request to another host (Playwright records every request) |
| Screen sizes | Playwright on Chromium and, from slice 1, WebKit (Q6) | Every new screen on the phone, the tablet upright and sideways, and the desktop; turning the device keeps what the parent typed (`DESIGN_SYSTEM.md` 4.1) |
| Accessibility | axe-core in Playwright, keyboard-only runs | WCAG 2.2 AA on every screen, light and dark |
| Visual | Playwright screenshots of key states | Catches design drift |

## 10. Migration: vertical slices, Streamlit running until the end

The Capstone repository stays as submitted. The work happens in the new repository (D2), slice by
slice, each one a ticket with acceptance criteria approved by the owner, each runnable end to end.

| Slice | Goal (end to end) | Verified by |
|---|---|---|
| 0. Skeleton | Monorepo, CI (ruff, pytest, eslint, typecheck, vitest, licence check, build scan), Caddy with headers and CSP, `GET /meta`, a page that shows the AI notice | CI green; a test reads the headers; Playwright sees no outside request |
| 1. Places | Discover and Places screens from the knowledge base, prerendered, with the design system's first components and motion | Lighthouse and axe on the prerendered pages; filter state in the URL; the three screen sizes on Chromium and WebKit (T6.4) |
| 2. Ask, knowledge base only | Session, conversation, streamed progress and answer blocks with only `search_knowledge_base`; the AI badge and marker | API SSE tests; Playwright with a fake model |
| 3. One approval | The approval card for the weather tool: approve, edit, reject with reason, stale handling, reload during a pause | API and Playwright tests for every path |
| 4. All tools and the trip plan | Every tool, the trip settings, ticket comparison and budget as cards, the journey timeline, source credits | Tests per tool card; money only from `calculations` |
| 5. Memory and feedback | Long-term memory per D7, "Forget everything", feedback with consent | Legal-reviewer PASS; retention tests |
| 6. PWA | Installable, offline shell, update prompt | Playwright PWA checks; the lawyer question on 3.2 answered first |
| 7. Hardening | Rate limits, spend guard, invite codes, PostgreSQL, deployment rehearsal on a staging host with synthetic data | Security-reviewer report without High or Critical; the main flows tried by hand on a real iPhone and iPad against the staging host |
| 8. Switch | Parity checklist against the Streamlit app, then Streamlit retired | Owner sign-off |

## 11. Effort and learning path

A rough guess for one developer learning TypeScript with Claude Code: slices 0-3 about four to six
weeks, slices 4-7 another six to eight. The owner learns in the order the slices need it: TypeScript
basics and React components (slice 1), TanStack Router and Query (slices 1-2), streaming and forms
(slices 2-3), Motion (from slice 1, a little each time).

## 12. Risks

| Risk | Mitigation |
|---|---|
| TanStack Start is young; its static mode may change | Prerendering is only for public pages; the fallback is a plain Vite SPA with a small prerender script |
| Animation hurts performance or accessibility | Motion tokens with limits, `prefers-reduced-motion` honoured everywhere, animate only `transform` and `opacity`, performance budget in CI |
| The look drifts towards "for children" (1.1, 5.4) | `DESIGN_SYSTEM.md` rules; legal-reviewer on every UI ticket; wording addressed to parents only |
| Thread bridge between sync LangGraph and async SSE leaks or deadlocks | The receive stream closed in `finally`, so a disconnect makes the progress callback drop out; the turn runs to its end and its result is read from the checkpoint (a thread cannot be cancelled); a bound on steps (`AGENT_RECURSION_LIMIT`) and the model and HTTP timeouts; a test with a client that disconnects mid-turn |
| Two code bases double the review work | One monorepo, one CI, generated client, reviewers run on both parts |
| Self-hosted fonts or illustrations without a clear licence | Owner decision per item under 6.4; illustrations made for the project or openly licensed with attribution only |
| Scope grows before parity | Slices in order; nothing new until slice 8 except what the owner adds as tickets |

## 13. Decisions for the owner

**Accepted by the owner on 2026-12-15: all ten recommendations below, as written.**

| # | Question | Recommendation (accepted 2026-12-15) |
|---|---|---|
| D1 | Front-end framework | React + TypeScript with TanStack Start in static + SPA mode (section 3) |
| D2 | Where the code lives | A new repository cloned from the Capstone repository with its full history, then restructured into this folder's layout (as FitKompass did in T11.2); the Capstone repository stays as submitted |
| D3 | How playful | Joyful colours, rounded shapes, illustrations of places and things (balloon, sun, train, leaf), purposeful motion; **no mascot that addresses children, no game rewards** (1.1, 4.2, 5.4). The approved spec of 2026-11-26 said "calm and adult, no mascot": this replaces "calm" with "warm and lively" but keeps the rest |
| D4 | A small celebration when a trip plan fits the budget | Yes, once per plan, a short burst of a few shapes, off with reduced motion; never tied to booking or spending |
| D5 | Fonts | Self-hosted Nunito (headings, rounded) and Inter (body), both SIL OFL 1.1 with Vietnamese and German glyphs **[verify subsets]**; an owner decision under 6.4 |
| D6 | Accounts | Not in phase 1 (anonymous sessions); later passkeys for saved trips across devices, with a legal review first |
| D7 | Where long-term memory lives in the web app | On the parent's device (`localStorage`, fixed choices only), sent with each question only while the switch is on; the server never stores it. This fits 2.11's deployment note ("move the memory to the parent's device") |
| D8 | An embedded map | Later, only with self-hosted PMTiles, fonts and sprites (3.4 allows it then); the owner updates 3.4 first |
| D9 | Vector store in phase 2 | Keep embedded Chroma until there is a reason to move (pgvector would put the index in the same database) |
| D10 | Native app | Not before the PWA has users; then Expo in the same monorepo |

### Questions from review round 1 (2026-12-15)

**Accepted by the owner on 2026-12-15: all five recommendations below, as written** (Q5 became T6.2).

| # | Question | Recommendation (accepted 2026-12-15) |
|---|---|---|
| Q1 | Does 6.4 cover CI tool binaries (Playwright browsers, Caddy, Node.js)? | Yes for what is installed: install only Chromium for Playwright, record each tool's licence and source in the PR; they are never shipped to parents |
| Q2 | Does the Capstone repository stay public? | Yes: its code still calls Transitous, which the register allows only while the code is public |
| Q3 | Age groups in a shareable Places URL (`?age=3-5`) | Keep them: sharing a link is the parent's own choice, and the access logs never record query strings (6.4) |
| Q4 | The accent `#C43D2B` is close to red, and the approved spec says "no alarm colours" | Keep coral for actions and focus only, never for states or warnings; or shift it towards orange in slice 1 if the owner prefers |
| Q5 | The reviewer agents know ruff and pytest, not TypeScript, pnpm or Caddy | A ticket of its own before T6.1's review, with its own `security-reviewer` run (a change to `.claude/agents/`): T6.2 |

### Screen sizes and WebKit (2026-12-29)

**Decided by the owner on 2026-12-29:** the app is used on the web, on phones and on tablets, with
the layouts and rules of `DESIGN_SYSTEM.md` 4.1. D1 and D10 stay: one React web app, a PWA in
slice 6, a native app only later.

| # | Question | Decision |
|---|---|---|
| Q6 | Is Chromium enough for the browser tests (Q1)? | No: Safari on iPhone and iPad runs on WebKit, so CI also installs Playwright's WebKit from slice 1 (T6.4). This widens Q1. Parts of WebKit are under the LGPL (read on the project's licence page on 2026-12-29), which is not on 6.4's list: the owner allows it as a CI test tool only, unmodified and never shipped (Q1 in T6.4). Playwright's WebKit is not the same as Safari, so a real iPhone and iPad are tried in slice 7, before any release |

**Decided by the owner on 2026-12-29 with T6.4**, whose slice 1 differs from sections 5 and 6 in
these points (T6.4 updates those sections when it is built): the weather strip on Discover gets a ticket of its own (section 5; Q2 there); "Ideas to
start with" replaces "This weekend", since the data holds no dates; the greeting names no city, and
"Ask for ideas", Ask and Trip appear only with their slices; Places is prerendered from a file
exported from `src/knowledge.py`, and a place page is `/place/<id>`; the browser filters, so
`GET /places` waits (section 6.2; Q5 there).

## 14. Sources (accessed 2026-12-15)

Framework and library facts:
- Astro vs. Next.js vs. Vite vs. TanStack Start (2026): https://semakod.cz/en/blog/astro-vs-nextjs-vs-vite-vs-tanstack-start/
- Next.js alternatives in 2026: https://temps.sh/blog/nextjs-alternatives-2026
- Top React frameworks 2026: https://focusreactive.com/blog/react-frameworks-to-use/
- TanStack Start 1.0 is stable: https://tanstack.com/blog/tanstack-start-1-0 ; Netlify changelog 2026-10-13: https://www.netlify.com/changelog/2026-10-13-tanstack-start-1-0/ ; migration from the RC: https://tanstack.com/start/latest/docs/framework/react/migrate-from-release-candidate
- shadcn/ui Base UI default: https://ui.shadcn.com/docs/changelog/2026-07-base-ui-default ; Tailwind v4 guide: https://ui.shadcn.com/docs/tailwind-v4
- Animation tools 2026 (Rive, Lottie, Motion): https://www.youngju.dev/blog/culture/2026-05-16-web-animation-tools-2026-rive-lottie-spline-motion-gsap-mit-anime-js-theatre-deep-dive.en ; Rive review: https://makerstack.co/reviews/rive-review/
- PMTiles (BSD-3-Clause): https://github.com/protomaps/PMTiles ; MapLibre with PMTiles: https://docs.protomaps.com/pmtiles/maplibre
- Expo web and PWA: https://docs.expo.dev/guides/progressive-web-apps/ ; monorepo with web and Expo: https://expo.dev/blog/from-a-brownfield-react-native-and-next-js-stack-to-one-expo-app

Security:
- React2Shell (CVE-2025-55182), Vercel summary: https://vercel.com/changelog/summary-of-CVE-2025-55182 ; Next.js advisory: https://nextjs.org/blog/CVE-2025-66478 ; October 2026 out-of-band patch: https://thehackernews.com/2026/10/nextjs-ships-out-of-band-patch-for-two.html ; typed-array RSC flaw: https://radar.cloudflare.com/zero-wire/rsc-typed-array-rce
- OWASP Top 10 for LLM Applications 2025: https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/

Agent streaming:
- LangGraph interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts ; human-in-the-loop in the front end: https://docs.langchain.com/oss/python/langchain/frontend/human-in-the-loop ; FastAPI + LangGraph streaming guide: https://dev.to/kasi_viswanath/streaming-ai-agent-with-fastapi-langgraph-2025-26-guide-1nkn

Design principles (principles only, no look copied):
- Published illustration guidelines of a language-learning app (shape language, few colours): https://design.duolingo.com/illustration ; its art style article: https://blog.duolingo.com/shape-language-duolingos-art-style/
- An overview of a meditation app's brand guidelines: https://standards.site/examples/headspace
- Family activity app case studies: https://medium.com/gs-view/a-case-study-of-wonderzeits-mobile-app-1c4e2097fc27 ; https://medium.com/ux-designing/wanderfam-family-travel-app-case-study-63252ecd305a
