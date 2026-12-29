# Implementation plan

Epics, tickets, acceptance criteria, dependencies, order and status. This file and the progress log (`docs/PROGRESS.md`) are the record of the work that travels with the repo when it is copied to the course repository (GitHub issues and PRs do not), so keep each ticket's status current: every PR updates the status of its ticket.

**Where the tickets are:** this file is the index (owner tasks, the order table, and each epic's list of tickets); each ticket is a file of its own, `docs/tickets/T<x.y>.md`. A ticket's status is in two places, which change together: the heading in its file and its row in the order table. A new ticket gets:
1. its file, whose first line is the link back to this index and its epic (e.g. `[Implementation plan](../IMPLEMENTATION_PLAN.md) · Epic 1: Foundation`), then an empty line, then the ticket in the format below;
2. a row in the order table;
3. a line in its epic's list: `- [<the heading up to " · status:", without "### ">](tickets/T<x.y>.md)`.

`tests/test_docs_layout.py` checks that these agree.

**Status of this plan:** set up by T1.4 (issue #12) on 2026-11-23, following the layout of the owner's earlier project. T1.1-T1.3 and T2.1 were done before the plan existed; their tickets were written after the fact from their commits and PR descriptions. The open tickets come from the GitHub issues #4-#10 of 2026-11-20; their acceptance criteria were drafted by Claude: T3.1-T3.4's approved by the owner on 2026-11-23 (with the layout), T4.1-T4.3's still to be written. Epic 5 (T5.1-T5.6) was proposed by Claude at the owner's request on 2026-11-24; the owner approved the list and the acceptance criteria that day (T5.6 criteria 8-14, added in T1.8, have their scope approved and their wording confirmed when the ticket starts). T5.7 (issue #30) was added on 2026-11-24 from the T5.2 reviews at the owner's request; its acceptance criteria were approved by the owner on 2026-11-27. T5.8-T5.10 are follow-ups from the T1.8 evaluation, opened at the owner's request on 2026-11-24; their criteria were drafted by Claude and are approved by the owner before each starts. T5.11 (long-term memory) was added on 2026-11-25 after the owner asked to check the course topics (first numbered T5.7; renumbered before its first commit because open PRs already use T5.7-T5.10); the owner approved its acceptance criteria that day. T5.16 (issue #44) was added on 2026-11-26 from the reviews of the T5.2 merge, at the owner's request: it takes the approval panel's design that T5.12 had handed to PR #31; its criteria were drafted by Claude and approved by the owner on 2026-11-27. T5.17 (issue #49) was added on 2026-11-27 from the code and security reviews of T5.7 (round 1 of PR #48), at the owner's request; its criteria were drafted by Claude and approved by the owner that day. T5.18 (issue #51) was added on 2026-11-28 from security round 2 of PR #48 (T5.7), at the owner's request; its criteria were drafted by Claude and approved by the owner that day. T5.19 (issue #54) was added on 2026-11-28 from the code and security reviews of T5.18 (PR #53, round 1), at the owner's request; its criteria were drafted by Claude and approved by the owner that day. T2.2 (issue #56) was added on 2026-11-28 from the `legal-reviewer` licence listing on PR #53 and PR #55, at the owner's request; its criteria were drafted by Claude and approved by the owner that day. T2.3 (issue #58) was added on 2026-11-28 from the review of the T2.2 planning PR #57, at the owner's request; its criteria were drafted by Claude and approved by the owner that day. T5.20 (issue #14) was added on 2026-12-15 from security round 1 of T5.3, at the owner's request; its criteria were drafted by Claude and approved by the owner that day; a criterion on the app's own icons was added the same day from security round 7 on PR #5, at the owner's request (instead of a ticket of its own), and approved by the owner, with criteria 1, 2 and 8 widened for it after review round 1 of its planning PR (approved the same day). Epic 6 (the v2 front end and API) was added on 2026-12-15, after the Capstone was finished, at the owner's request: it builds `docs/TARGET_ARCHITECTURE.md` and `docs/DESIGN_SYSTEM.md`, whose decisions D1-D10 the owner accepted that day, in this repository, cloned from the Capstone repository with its full history (D2); T6.1's criteria were drafted by Claude, revised in four review rounds of PR #2 and approved by the owner on 2026-12-15, with the layout decision and Q1-Q5; T6.2 (issue #3) was added the same day from Q5; its criteria were drafted by Claude and approved by the owner that day, with three refinements to criteria 1 and 4 (no package manager, local runs only on a matching installed tree, Caddy and Playwright only in CI); after review round 2 the owner chose that the reviewers take every web check from CI and run none locally. T2.4 (issue #13) was added on 2026-12-15 from the reviews of T5.5 (PR #12), which found that langgraph-sdk 0.4.16 and later need meteorjson, whose compiled module Windows App Control blocks on the owner's computer; its criteria were drafted by Claude and approved by the owner that day with option A (pin langgraph-sdk 0.4.15), and criteria 3 and 7, widened after its security review, the same day. T2.2 was carried out in this repository from 2026-12-15, with issue #10 copying the Capstone repository's issue #56, where it was planned. T1.14 (issue #34) was added on 2026-12-15 from the owner's decision after T1.7's review round 4 (PR #11) that a positive command allowlist per reviewer replaces the shell tripwire; its criteria were drafted by Claude and approved by the owner that day, with the owner decisions Q1-Q3 as proposed, and revised after the reviews of its planning PR #35 with the owner decisions Q4 to Q6 the same day. T5.22 (issue #31) and T5.23 (issue #32) were added on 2026-12-15 from the `security-reviewer` questions on T5.4 (PR #19) that the owner left open, at the owner's request; their criteria were drafted by Claude and approved by the owner that day. T5.21 (issue #15) was added on 2026-12-15 from security round 1 of T5.3 (F5, a formula in a table's CSV download), at the owner's request; its criteria were drafted by Claude and approved by the owner that day (option A: data export off). T1.11-T1.13 (issues #23-#25) were added on 2026-12-15 at the owner's request, after comparing this repository's CI and `.claude/` folder with the owner's other project: CI jobs and a PR link check (T1.11), path-scoped rules (T1.12) and a bug-hunting agent on an offline demo mode (T1.13); T1.11's and T1.12's criteria were drafted by Claude and approved by the owner that day, T1.13 lists only its scope; after review rounds 1 to 3 of their planning PR #26 the owner approved revised criteria on 2026-12-18 (T1.11 follows T6.1's pip-audit policy, reuses its recorded terms and adds a `web` job and a rule for every Dependabot PR; T1.12 keeps the always-on rules, money and Transitous included, in `CLAUDE.md`). T1.7 (issue #9) continues issue #18 of the Capstone repository (security-reviewer High 1 on T1.6, deferred by the owner on 2026-11-24) and was carried out in this repository from 2026-12-15; its criteria were drafted by Claude and approved by the owner that day with the plan's defaults, and extended after review rounds 1 and 2 with the owner's decisions; after round 4 the owner closed its scope and moved the shell allowlist to T1.14. T6.3 (issue #36) was added on 2026-12-16 after T6.1's CI broke on new transitive releases (`tokenizers` 1.0.0, `tqdm` 4.70.2), at the owner's request: a lock file for the whole Python tree; its criteria were drafted by Claude and approved by the owner that day, with Q1 checked (uv runs under Windows App Control) and Q2-Q7 as proposed, and revised after review rounds 1 and 2 of its planning PR #37, the revisions and Q8-Q10 approved by the owner on 2026-12-18 (one hashed list for the CI tools that replaces T1.11's pip-audit list); it starts after T6.1. T1.15 (issue #39) was added on 2026-12-20 from the follow-up of T3.3's reviews on PR #22 (`legal-reviewer` NOTE 2, `security-reviewer` Low 2), deferred until after T6.2, at the owner's request: `data/invites/` among the never-open paths and no run of `scripts/invite_codes.py` by Claude; its criteria were drafted by Claude and approved by the owner that day, with Q1-Q3 as proposed (a ticket of its own after T1.14, every run of the script refused, the guard and the settings copied in by the owner), and revised after review rounds 1 and 2 of its planning PR #40 with R1 to R8 (R8 a stopping rule: later spellings go to 2.9's "Not covered"), approved by the owner the same day; it starts after T1.14 (PR #38) is merged. T6.4 (issue #43) was added on 2026-12-29 at the owner's request: slice 1 of the v2 plan, with the layouts for phone, tablet and desktop, the touch and three-size test rules and WebKit in CI, which the owner decided that day; its criteria were drafted by Claude, revised after review rounds 1 and 2 of its planning PR #42 and approved by the owner the same day, with Q1-Q6 as proposed (WebKit's LGPL parts allowed as a CI test tool only, the weather strip in a ticket of its own, one ticket with Places first, a filter bar on wider screens, filtering in the browser without a Places API, scroll restoration switched off in T6.1 before PR #4 is merged); it starts after T6.1.

## Status legend

`todo` · `in progress` · `in review` · `done` · `dropped` (with the reason)

## Ticket format

```
### T<epic>.<n> <title> (S/M/L) · status: todo · issue #<n>
**Serves:** Capstone (`docs/CAPSTONE_CHECKLIST.md`): <requirement> or none | beyond the brief (owner's request); Legal (`docs/LEGAL_COMPLIANCE.md`): <sections> or none
**Depends on:** T<x.y>, O<n>, ... or none
**Acceptance criteria**
- [ ] <testable criterion> - verified by <test or check>
**Notes:** files, risks, follow-ups
```

Sizes: S = up to half a day, M = about a day, L = more than a day. A ticket without a GitHub issue writes `issue none` (with its PR, if any); only the work from before this plan has none, every new ticket gets an issue. **Every ticket has testable acceptance criteria**, approved by the owner before it starts; a planned ticket far ahead (Epic 4) may list only its scope until then. Statuses come from the legend (checked by `tests/test_docs_layout.py`). **Issue numbers:** a ticket added before 2026-12-15 names an issue in https://github.com/NMH1988/kids-events-finder (the Capstone repository), unless its heading also gives a Capstone repository number, as T5.3, T5.4 and T5.5 do: then the first number is this repository's; a ticket added from 2026-12-15 on names an issue in https://github.com/NMH1988/kids-events-finder-v2 (so T5.8's issue #32 and T5.23's issue #32 are different issues).

## Owner tasks

The owner does these (from `docs/CAPSTONE_CHECKLIST.md`, "Owner's to-do before the review"); Claude reviews where asked. Synthetic data only (`docs/LEGAL_COMPLIANCE.md` 8).

| ID | Task | Needed by | Status |
|---|---|---|---|
| O1 | Add `OPENROUTER_API_KEY` (optionally `TICKETMASTER_API_KEY`) to `.streamlit/secrets.toml`, then `python -m scripts.build_index` | O4, live checks | done (2026-11-23: index built, 49 places; no Ticketmaster key) |
| O2 | Review and edit the drafts: the system prompt (`src/prompts/agent_system.md`) and `data/eval_questions.json`; the owner writes, Claude reviews | O4 | done (2026-11-23, T1.5: written by Claude at the owner's request, approved by the owner) |
| O3 | Check the curated entries in `data/knowledge_base.json`, run `python -m scripts.check_links`, re-check the prices in `data/fares.json` on bahn.de | O4 | done (2026-11-23, T1.5: 11 entries fixed, prices unchanged) |
| O4 | Run both evaluation scripts and fill the tables in `docs/EVALUATION.md` | Capstone review | done (2026-11-24, T1.8: run by Claude at the owner's request) |
| O5 | 3-5 user tests with made-up questions, adult testers who agreed beforehand; results written down, no screen or voice recordings, no testers' names with their feedback (`docs/LEGAL_COMPLIANCE.md` 8) | Capstone review | todo |
| O6 | Upload to showcase.turingcollege.com after Epic 5 and before booking the review, and add the link near the top of the README (the GitHub repository exists); update the entry after any later change. Screenshots or a recorded demo only: a publicly reachable copy of the app is a public deployment (`docs/LEGAL_COMPLIANCE.md` 8) | Capstone review | todo |
| O7 | Record a short demo and prepare the 10-minute talk (`docs/PRESENTATION.md`) | Capstone review (2026-12-16) | todo |

## Overview and order

Deadline: **2026-12-16** (Capstone review). The owner tasks O1-O7 come first for the Capstone. Epic 3 is needed only before a public deployment; Epic 4 is beyond the Capstone. The order below is a proposal; the owner sets it.

| Ticket | Title | Size | Depends on | Status |
|---|---|---|---|---|
| [T1.1](tickets/T1.1.md) | Initial scaffold: kids outing agent with HITL and advanced RAG | L | none | done |
| [T1.2](tickets/T1.2.md) | CI: GitHub Actions for ruff and pytest | S | T1.1 | done |
| [T1.3](tickets/T1.3.md) | Budget day trips, age groups and legal compliance rules | L | T1.2 | done |
| [T2.1](tickets/T2.1.md) | Legal hardening group 1: privacy check, AI disclosure, money from code | L | T1.3 | done |
| [T1.4](tickets/T1.4.md) | Docs: ticket files, plan index and progress log | M | none | done |
| [T1.5](tickets/T1.5.md) | Owner review O1-O3: knowledge base, fares, prompt and evaluation questions | M | O1 | done |
| [T1.6](tickets/T1.6.md) | QRSPI workflow skill and stronger code and legal reviewers | S | none | done |
| [T1.7](tickets/T1.7.md) | Enforce the reviewers' never-open and allowlist rules with deny rules and hooks | S | T1.6 | done |
| [T1.8](tickets/T1.8.md) | Owner task O4: run the evaluations and fill docs/EVALUATION.md | S | T1.5 | done |
| [T1.9](tickets/T1.9.md) | Third-party terms file and the owner's rules on outside services and keys | S | none | done |
| [T1.10](tickets/T1.10.md) | ui-designer agent: research and propose a legally safe UI design | S | none | done |
| [T5.1](tickets/T5.1.md) | Live progress while the agent works | M | none | done |
| [T5.11](tickets/T5.11.md) | Long-term memory: the family's preferences across conversations | M | none | done |
| [T5.2](tickets/T5.2.md) | Parent-friendly approval form instead of raw JSON | M | T5.1 | done |
| [T5.6](tickets/T5.6.md) | Offline red-team tests: injection checks, answer checks and the approval gate | L | none | todo |
| [T5.8](tickets/T5.8.md) | Wrong-country measure by website, and a re-run | S | T1.8 | todo |
| [T5.9](tickets/T5.9.md) | Faster answers: under 30 seconds on average | M | T1.8 | todo |
| [T5.10](tickets/T5.10.md) | Harder retrieval evaluation set | M | T1.8 | todo |
| [T5.4](tickets/T5.4.md) | Clear messages when the agent stops | S | T5.1 | done |
| [T5.3](tickets/T5.3.md) | Trip plan box from the tool results | L | none | done |
| [T5.20](tickets/T5.20.md) | The answer cannot pass itself off as the trip plan box | S | T5.3 | todo |
| [T5.22](tickets/T5.22.md) | The runner refuses a new question while a pause waits, and an edit for calls it does not hold | S | T5.4 | todo |
| [T5.23](tickets/T5.23.md) | The agent evaluation keeps going when a turn stops, and counts it | S | T5.4 | todo |
| [T5.5](tickets/T5.5.md) | Source credits for data from earlier turns | M | none | done |
| [T5.7](tickets/T5.7.md) | Hidden characters in model output and the knowledge base caption | M | T5.2 | done |
| [T5.17](tickets/T5.17.md) | Malformed model output does not break the conversation | M | T5.7 | todo |
| [T5.18](tickets/T5.18.md) | Every model step keeps its own message id | S | T5.7 | done |
| [T5.19](tickets/T5.19.md) | An edited step keeps its token usage | S | T5.18 | todo |
| [T5.21](tickets/T5.21.md) | No live formula in a table's CSV download | S | none | todo |
| [T2.2](tickets/T2.2.md) | Licence decision for numpy, pillow and regex | M | none | done |
| [T2.3](tickets/T2.3.md) | Licences of the bundled parts in every installed wheel | L | T2.2 | todo |
| [T2.4](tickets/T2.4.md) | Pin langgraph-sdk to the last orjson release instead of meteorjson | S | none | done |
| [T2.6](tickets/T2.6.md) | Chroma stays embedded: the four chromadb server advisories, proven unused | S | none | done |
| [T5.12](tickets/T5.12.md) | UI design from the mockups into the Epic 5 tickets | S | T1.10 | done |
| [T5.15](tickets/T5.15.md) | Light and dark colour theme with tested contrast | S | T5.12, T5.2 | todo |
| [T5.16](tickets/T5.16.md) | Approval panel design from the mockups | M | T5.2, T5.12 | todo |
| [T5.13](tickets/T5.13.md) | Settings line above the chat and the sidebar in family-first order | M | T5.12, T5.11 | todo |
| [T5.14](tickets/T5.14.md) | Feedback row with an honest share state | S | T5.12 | todo |
| [T3.1](tickets/T3.1.md) | Before a public deployment: AI provider with a DPA | M | none | todo |
| [T3.2](tickets/T3.2.md) | Datenschutzerklärung and Impressum | M | T3.1 | todo |
| [T3.3](tickets/T3.3.md) | Invite codes and rate limits | M | none | done |
| [T3.4](tickets/T3.4.md) | Replace Transitous, then decide on a private repository | L | none | todo |
| [T4.1](tickets/T4.1.md) | Switch the front end to a PWA | L | none | todo |
| [T4.2](tickets/T4.2.md) | Activity variety suggestions | L | T4.1 | todo |
| [T4.3](tickets/T4.3.md) | Live train data and Web Push notifications | L | T3.4, T4.1 | todo |
| [T6.1](tickets/T6.1.md) | v2 skeleton: monorepo, CI, security headers and the AI notice page | L | none (review: T6.2) | in progress |
| [T6.2](tickets/T6.2.md) | Reviewer agents know the v2 stack: TypeScript, pnpm and Caddy | S | none | done |
| [T1.11](tickets/T1.11.md) | CI: lint, test and security jobs, a PR link check and Dependabot for Actions | M | none | todo |
| [T1.12](tickets/T1.12.md) | Path-scoped project rules in .claude/rules | S | none | todo |
| [T1.13](tickets/T1.13.md) | app-tester agent with an offline demo mode | M | T1.7 | todo |
| [T1.14](tickets/T1.14.md) | Per-reviewer shell command allowlist instead of the shell tripwire | L | T1.7, T6.2 | done |
| [T6.3](tickets/T6.3.md) | Python lock file: CI installs exactly the versions tested and licence-checked | M | T6.1 | todo |
| [T1.15](tickets/T1.15.md) | The guard keeps Claude out of the invite-code store and its script | S | T3.3, T1.7, T1.14 | todo |
| [T6.4](tickets/T6.4.md) | v2 slice 1: Discover and Places on phone, tablet and desktop | L | T6.1 | todo |

## Epic 1: Foundation

The app, CI and the project's working rules.

- [T1.1 Initial scaffold: kids outing agent with HITL and advanced RAG (L)](tickets/T1.1.md)
- [T1.2 CI: GitHub Actions for ruff and pytest (S)](tickets/T1.2.md)
- [T1.3 Budget day trips, age groups and legal compliance rules (L)](tickets/T1.3.md)
- [T1.4 Docs: ticket files, plan index and progress log (M)](tickets/T1.4.md)
- [T1.5 Owner review O1-O3: knowledge base, fares, prompt and evaluation questions (M)](tickets/T1.5.md)
- [T1.6 QRSPI workflow skill and stronger code and legal reviewers (S)](tickets/T1.6.md)
- [T1.7 Enforce the reviewers' never-open and allowlist rules with deny rules and hooks (S)](tickets/T1.7.md)
- [T1.8 Owner task O4: run the evaluations and fill docs/EVALUATION.md (S)](tickets/T1.8.md)
- [T1.9 Third-party terms file and the owner's rules on outside services and keys (S)](tickets/T1.9.md)
- [T1.10 ui-designer agent: research and propose a legally safe UI design (S)](tickets/T1.10.md)
- [T1.11 CI: lint, test and security jobs, a PR link check and Dependabot for Actions (M)](tickets/T1.11.md)
- [T1.12 Path-scoped project rules in .claude/rules (S)](tickets/T1.12.md)
- [T1.13 app-tester agent with an offline demo mode (M)](tickets/T1.13.md)
- [T1.14 Per-reviewer shell command allowlist instead of the shell tripwire (L)](tickets/T1.14.md)
- [T1.15 The guard keeps Claude out of the invite-code store and its script (S)](tickets/T1.15.md)

## Epic 2: Legal hardening

Bringing the app in line with `docs/LEGAL_COMPLIANCE.md` for the Capstone demo with synthetic data.

- [T2.1 Legal hardening group 1: privacy check, AI disclosure, money from code (L)](tickets/T2.1.md)
- [T2.2 Licence decision for numpy, pillow and regex (M)](tickets/T2.2.md)
- [T2.3 Licences of the bundled parts in every installed wheel (L)](tickets/T2.3.md)
- [T2.4 Pin langgraph-sdk to the last orjson release instead of meteorjson (S)](tickets/T2.4.md)
- [T2.6 Chroma stays embedded: the four chromadb server advisories, proven unused (S)](tickets/T2.6.md)

## Epic 3: Before a public deployment

Needed before real users, hosting or income (`docs/LEGAL_COMPLIANCE.md`, "Before a public deployment"); none of it blocks the local Capstone demo. These tickets cover only part of that checklist: the rest (hosting DPA with servers in Germany, Overpass instance and caching, the Transitous request counter, coordinates from OpenStreetMap, re-checking fares and the knowledge base) is tracked there until it gets a ticket.

- [T3.1 Before a public deployment: AI provider with a DPA (M)](tickets/T3.1.md)
- [T3.2 Datenschutzerklärung and Impressum (M)](tickets/T3.2.md)
- [T3.3 Invite codes and rate limits (M)](tickets/T3.3.md)
- [T3.4 Replace Transitous, then decide on a private repository (L)](tickets/T3.4.md)

## Epic 4: Beyond the Capstone

The owner's plans for the app after the Capstone (owner's request).

- [T4.1 Switch the front end to a PWA (L)](tickets/T4.1.md)
- [T4.2 Activity variety suggestions (L)](tickets/T4.2.md)
- [T4.3 Live train data and Web Push notifications (L)](tickets/T4.3.md)

## Epic 5: Capstone demo: UI and agent

Interface and agent improvements before the Capstone review (2026-12-16), for the evaluation criteria "user interface and interaction quality" and "accuracy and responsiveness" (`docs/CAPSTONE_CHECKLIST.md`). Order: T5.1, then T5.11 (merged before T5.2, which must keep the memory save limited to topic and feeling in its new approval form), then T5.2, so the user tests (O5) and the showcase entry (O6) see the new interface and the long-term memory; O4 is done (T1.8). The look of the UI tickets follows `docs/design/ui-design-spec.md`, the owner-approved mockups of 2026-11-26 (T5.12).

- [T5.1 Live progress while the agent works (M)](tickets/T5.1.md)
- [T5.2 Parent-friendly approval form instead of raw JSON (M)](tickets/T5.2.md)
- [T5.3 Trip plan box from the tool results (L)](tickets/T5.3.md)
- [T5.4 Clear messages when the agent stops (S)](tickets/T5.4.md)
- [T5.5 Source credits for data from earlier turns (M)](tickets/T5.5.md)
- [T5.6 Offline red-team tests: injection checks, answer checks and the approval gate (L)](tickets/T5.6.md)
- [T5.7 Hidden characters in model output and the knowledge base caption (M)](tickets/T5.7.md)
- [T5.8 Wrong-country measure by website, and a re-run (S)](tickets/T5.8.md)
- [T5.9 Faster answers: under 30 seconds on average (M)](tickets/T5.9.md)
- [T5.10 Harder retrieval evaluation set (M)](tickets/T5.10.md)
- [T5.11 Long-term memory: the family's preferences across conversations (M)](tickets/T5.11.md)
- [T5.12 UI design from the mockups into the Epic 5 tickets (S)](tickets/T5.12.md)
- [T5.13 Settings line above the chat and the sidebar in family-first order (M)](tickets/T5.13.md)
- [T5.14 Feedback row with an honest share state (S)](tickets/T5.14.md)
- [T5.15 Light and dark colour theme with tested contrast (S)](tickets/T5.15.md)
- [T5.16 Approval panel design from the mockups (M)](tickets/T5.16.md)
- [T5.17 Malformed model output does not break the conversation (M)](tickets/T5.17.md)
- [T5.18 Every model step keeps its own message id (S)](tickets/T5.18.md)
- [T5.19 An edited step keeps its token usage (S)](tickets/T5.19.md)
- [T5.20 The answer cannot pass itself off as the trip plan box (S)](tickets/T5.20.md)
- [T5.21 No live formula in a table's CSV download (S)](tickets/T5.21.md)
- [T5.22 The runner refuses a new question while a pause waits, and an edit for calls it does not hold (S)](tickets/T5.22.md)
- [T5.23 The agent evaluation keeps going when a turn stops, and counts it (S)](tickets/T5.23.md)

## Epic 6: v2 front end and API

The owner's rebuild after the Capstone (owner's request, 2026-12-15): a TypeScript front end (React, TanStack Start, Tailwind CSS, shadcn/ui, Motion) on a FastAPI back end that wraps `src/`, as designed in `docs/TARGET_ARCHITECTURE.md` (decisions D1-D10 accepted by the owner on 2026-12-15) with the look of `docs/DESIGN_SYSTEM.md`. It carries out T4.1's scope in vertical slices (TARGET_ARCHITECTURE section 10), each a ticket of its own, written when the slice before it is done: 0 skeleton (T6.1), 1 places, 2 ask with the knowledge base only, 3 one approval, 4 all tools and the trip plan, 5 memory and feedback, 6 PWA, 7 hardening, 8 switch from Streamlit. The Streamlit app keeps running until slice 8.

- [T6.1 v2 skeleton: monorepo, CI, security headers and the AI notice page (L)](tickets/T6.1.md)
- [T6.2 Reviewer agents know the v2 stack: TypeScript, pnpm and Caddy (S)](tickets/T6.2.md)
- [T6.3 Python lock file: CI installs exactly the versions tested and licence-checked (M)](tickets/T6.3.md)
- [T6.4 v2 slice 1: Discover and Places on phone, tablet and desktop (L)](tickets/T6.4.md)
