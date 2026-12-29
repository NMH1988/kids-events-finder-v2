# Progress log

What each PR did and why, newest first. This file is the index: one line per entry; each entry is a file of its own in `docs/progress/`. **Read this before starting a ticket**: this index, the open PRs (`gh pr list --state open`), and the entries of the tickets the new one builds on, changes or names as a follow-up, so earlier decisions and loose ends are not lost.

**Adding an entry:** every PR (Dependabot exempt) adds, in the same PR, so the log reaches `main` together with the work:
1. a file `docs/progress/<YYYY-MM-DD>-<ticket ID>.md` (e.g. `2026-11-23-T1.4.md`; `-2` added for a second entry of the same ticket on the same day), whose first line is the link back to this index (`[Progress log](../PROGRESS.md)`), then an empty line, then the entry in the format below;
2. one line at the top of the list below: `- [<the entry's heading without "## ">](progress/<file name>)`.

Keep the entry short and record what the code does not say: decisions, gotchas, what was not checked, follow-ups. `tests/test_docs_layout.py` checks that every entry file has its line here, with the same text as its heading, and every line its file. Parallel PRs all add a line at the top, so they conflict here: keep both lines (`.gitattributes` sets `merge=union` for this file, which handles local merges; GitHub's web conflict editor ignores it).

**Entry format**

```
## <YYYY-MM-DD> · <ticket ID> <ticket title> · PR #<n> (closes #<issue>)
- **Serves:** <Capstone requirement and legal sections, as in the ticket>
- **What:** <the changes, file by file where it helps>
- **Why:** <the reasons a reader of the code would not see>
- **Reviews:** <code-reviewer, legal-reviewer, security-reviewer: last round and verdict>
- **Decisions & gotchas:** <owner decisions, surprises, what was not checked>
- **Follow-ups:** <tickets or open points, or "none">
```

**Numbers with `#`:** in entries dated before 2026-12-15, `#<n>` is an issue or PR in https://github.com/NMH1988/kids-events-finder (the Capstone repository); from 2026-12-15 on, in https://github.com/NMH1988/kids-events-finder-v2.

## Entries

- [2026-12-29 · T6.3 Python lock file: CI installs exactly the versions tested and licence-checked · PR #<n> (closes #36)](progress/2026-12-29-T6.3.md)
- [2026-12-15 · T6.1 v2 skeleton: FastAPI meta endpoint, TanStack Start notice page, Caddy headers, CI · PR #4 (closes #1)](progress/2026-12-15-T6.1-2.md)
- [2026-12-29 · T6.4 Phone, tablet and desktop layouts, WebKit in CI, slice 1: ticket and criteria · PR #42 (refs #43)](progress/2026-12-29-T6.4.md)
- [2026-12-18 · T1.14 Per-reviewer shell command allowlist instead of the shell tripwire · PR #38 (closes #34)](progress/2026-12-18-T1.14.md)
- [2026-12-20 · T1.15 Invite-code store in the guard: ticket and criteria · PR #40 (refs #39)](progress/2026-12-20-T1.15.md)
- [2026-12-15 · T3.3 Invite codes and rate limits · PR #22 (closes #21)](progress/2026-12-15-T3.3.md)
- [2026-12-16 · T6.3 Python lock file: ticket and criteria · PR #37 (refs #36)](progress/2026-12-16-T6.3.md)
- [2026-12-15 · T1.7 Enforce the reviewers' never-open and allowlist rules with deny rules and hooks · PR #11 (closes #9)](progress/2026-12-15-T1.7.md)
- [2026-12-15 · T1.11 CI jobs and PR link check, T1.12 path-scoped rules, T1.13 app-tester: tickets and criteria · PR #26 (refs #23, #24, #25)](progress/2026-12-15-T1.11.md)
- [2026-12-15 · T5.20 Answer cannot pass itself off as the trip plan box: criterion for the app's own icons · PR #29 (refs #14)](progress/2026-12-15-T5.20-2.md)
- [2026-12-15 · T5.21 No live formula in a table's CSV download: ticket and criteria · PR #18 (refs #15)](progress/2026-12-15-T5.21.md)
- [2026-12-15 · T5.22 Runner checks while a pause waits, T5.23 stopped turns in the evaluation: tickets and criteria · PR #33 (refs #31, #32)](progress/2026-12-15-T5.22.md)
- [2026-12-15 · T6.2 Reviewer agents know the v2 stack: TypeScript, pnpm and Caddy · PR #5 (closes #3)](progress/2026-12-15-T6.2.md)
- [2026-12-15 · T2.6 Chroma stays embedded: the four chromadb server advisories, proven unused · PR #30 (closes #27)](progress/2026-12-15-T2.6.md)
- [2026-12-15 · T1.14 Per-reviewer shell command allowlist: ticket and criteria · PR #35 (refs #34)](progress/2026-12-15-T1.14.md)
- [2026-12-15 · T5.4 Clear messages when the agent stops · PR #19 (closes #6)](progress/2026-12-15-T5.4.md)
- [2026-12-15 · T2.2 Licence decision for numpy, pillow and regex · PR #28 (closes #10)](progress/2026-12-15-T2.2.md)
- [2026-12-15 · T2.4 Pin langgraph-sdk to the last orjson release instead of meteorjson · PR #20 (closes #13)](progress/2026-12-15-T2.4.md)
- [2026-12-15 · T5.20 Answer cannot pass itself off as the trip plan box: ticket and criteria · PR #17 (refs #14)](progress/2026-12-15-T5.20.md)
- [2026-12-15 · T5.3 Trip plan box from the tool results · PR #16 (closes #8)](progress/2026-12-15-T5.3.md)
- [2026-12-15 · T5.5 Source credits for data from earlier turns · PR #12 (closes #7)](progress/2026-12-15-T5.5.md)
- [2026-12-15 · T6.1 v2 target architecture and slice 0 skeleton: ticket and criteria · PR #2 (refs #1)](progress/2026-12-15-T6.1.md)
- [2026-11-28 · T2.3 Licences of bundled parts in every wheel: ticket and criteria · PR #59 (refs #58)](progress/2026-11-28-T2.3.md)
- [2026-11-28 · T2.2 Licence decision for numpy, pillow and regex: ticket and criteria · PR #57 (refs #56)](progress/2026-11-28-T2.2.md)
- [2026-11-28 · T5.19 Edited step token usage: ticket and criteria · PR #55 (refs #54)](progress/2026-11-28-T5.19.md)
- [2026-11-28 · T5.18 Every model step keeps its own message id · PR #53 (closes #51)](progress/2026-11-28-T5.18-2.md)
- [2026-11-28 · T5.18 Message ids: ticket and criteria · PR #52 (refs #51)](progress/2026-11-28-T5.18.md)
- [2026-11-27 · T5.17 Malformed model output: ticket and criteria; T5.3 hidden characters criterion · PR #50 (refs #49, #22, #23)](progress/2026-11-27-T5.17.md)
- [2026-11-27 · T5.7 Hidden characters in model output and the knowledge base caption · PR #48 (closes #30)](progress/2026-11-27-T5.7-2.md)
- [2026-11-27 · T5.7 Hidden characters: criteria approved · PR #47 (refs #30)](progress/2026-11-27-T5.7.md)
- [2026-11-27 · T5.16 Approval panel design: criteria approved · PR #46 (refs #44)](progress/2026-11-27-T5.16.md)
- [2026-11-27 · T5.3 Trip plan box: criteria from the T5.1 legal review · PR #45 (refs #22)](progress/2026-11-27-T5.3.md)
- [2026-11-24 · T5.2 Parent-friendly approval form instead of raw JSON · PR #31 (closes #21)](progress/2026-11-24-T5.2.md)
- [2026-11-24 · T1.8 Owner task O4: run the evaluations and fill docs/EVALUATION.md · PR #27 (closes #19)](progress/2026-11-24-T1.8.md)
- [2026-11-25 · T5.11 Long-term memory: the family's preferences across conversations · PR #38 (closes #35)](progress/2026-11-25-T5.11.md)
- [2026-11-26 · T5.12 UI design from the mockups into the Epic 5 tickets · PR #43 (closes #39)](progress/2026-11-26-T5.12.md)
- [2026-11-25 · T1.10 ui-designer agent: research and propose a legally safe UI design · PR #37 (closes #36)](progress/2026-11-25-T1.10.md)
- [2026-11-24 · T1.9 Third-party terms file and the owner's rules on outside services and keys · PR #29 (closes #28)](progress/2026-11-24-T1.9.md)
- [2026-11-24 · T5.1 Live progress while the agent works · PR #26 (closes #20)](progress/2026-11-24-T5.1.md)
- [2026-11-24 · T1.6 QRSPI workflow skill and stronger code and legal reviewers · PR #17 (closes #16)](progress/2026-11-24-T1.6.md)
- [2026-11-23 · T1.5 Owner review O1-O3: knowledge base, fares, prompt and evaluation questions · PR #15 (closes #14)](progress/2026-11-23-T1.5.md)
- [2026-11-23 · T1.4 Docs: ticket files, plan index and progress log · PR #13 (closes #12)](progress/2026-11-23-T1.4.md)
- [2026-11-20 · T2.1 Legal hardening group 1: privacy check, AI disclosure, money from code · PR #11 (closes #3)](progress/2026-11-20-T2.1.md)
- [2026-11-20 · T1.3 Budget day trips, age groups and legal compliance rules · PR #2](progress/2026-11-20-T1.3.md)
- [2026-11-19 · T1.2 CI: GitHub Actions for ruff and pytest · PR #1](progress/2026-11-19-T1.2.md)
- [2026-11-19 · T1.1 Initial scaffold: kids outing agent with HITL and advanced RAG · commit fd9b36a](progress/2026-11-19-T1.1.md)
