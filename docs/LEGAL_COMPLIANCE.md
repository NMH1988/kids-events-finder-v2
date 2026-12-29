# Legal compliance rules (mandatory)

**Read this file before starting any ticket.** Every change must respect these rules. If a ticket
would break a rule, or it is unclear whether it does, **stop and ask the owner** before writing code.
Never ship a change "to check later".

> These rules are the project's own compliance baseline for Germany and the EU, based on research
> done in November 2026. They are not legal advice. Before the app is opened to the public or earns
> money, the owner has it reviewed by a lawyer or data protection consultant (Datenschutzberater),
> and this file is updated with the result.

## How to use this file
1. Before a ticket: read the whole file and note which sections the change touches.
2. While working: follow the rules; when a rule needs a decision that is not written here, ask.
3. In the pull request: fill in the **Legal check** section of the PR template (which rules apply,
   how the change follows them). A PR without it is not merged.
4. When a new data source, service, data flow or feature with legal impact is added, update this
   file and the registers at the end in the same PR.

---

## 1. Children's data (GDPR, Recital 38)
The users are parents, but the app handles data about children, who are specially protected.

- **1.1 Adults only.** The app is for parents and carers aged 18+. It is designed and promoted for
  adults, never directly for children (keeps the app outside Art. 8 GDPR). The terms state 18+.
- **1.2 No names.** Never ask for, store or send a child's name, school, photo or address.
  Children are only "Child 1", "Child 2" (by position) with an age group (`src/family.py`).
- **1.3 Age groups, never exact ages.** The app only knows age groups (0-2, 3-5, 6-9, 10-14, 15-17).
  They nest inside the rail fare groups, so fares stay exact, and they are enough to match places.
  The age groups are never sent to outside services (maps, events, weather, transit); they reach
  the AI model only as part of the request that needs them.
- **1.4 No health data, ever (Art. 9 GDPR).** The app never asks for, stores, infers or comments on
  health, illness, disability, diagnoses, therapy or development. Concretely:
  - no input field about health;
  - a keyword check (`src/privacy_check.py`, English, German, Vietnamese, on a normalised copy
    of the text: Unicode variants, look-alike letters, spaced letters, text without accents)
    blocks chat messages and the parent's own text in the approval panel that mention health
    topics (e.g. ADHD, Autismus, Diagnose, Krankheit, therapy) and asks the parent to remove that
    part before anything is sent. Blocked text is not stored; the warning names only the kind of
    data, never the words. It is a basic safeguard, not proof: a keyword list cannot catch every
    wording, so the About page asks parents to leave such details out, and the lists are re-checked
    with the Datenschutzberater before launch;
  - **owner decision 2026-11-20:** statements about a child's development ("development",
    "behind his peers", "late talker", "Entwicklung", "Lernschwäche", "phát triển") and questions
    about accessibility needs ("wheelchair", "barrierefrei", "rollstuhlgerecht", "disabled
    access", "step-free", "xe lăn") are blocked by the keyword check like health data; the system
    prompt also forbids judging development, and red-team case r08 checks the block. The About
    page tells parents to check accessibility on the venue's official website. Step-free or
    barrier-free questions in a message that names a pram, a buggy, a bike, a scooter or luggage
    ("mit Kinderwagen barrierefrei?") pass when they name no wheelchair, disability or mobility
    aid (Rollator, Reha-Buggy, walker, crutches); the check does not test that the question is
    about the equipment, so such a word anywhere in the message turns off the accessibility
    check for that message (a residual, 2.6). "Is it accessible by train / on foot / in winter?"
    (getting there) and, by owner decision of 2026-11-20, "Is the playground accessible for
    toddlers?" (suitability by age, only when the message ends after the age word) pass;
    "accessible for kids with a walker" is blocked. Generic
    accessibility questions ("Is the museum accessible?", "What accessibility does the zoo
    offer?") are blocked too. Giftedness ("gifted", "hochbegabt", "advanced for his age") counts
    as a development statement and is blocked; only the verb with an object ("we were gifted
    tickets") passes.
    "Development" and "Entwicklung" are blocked only about a child ("my son's development",
    "seine Entwicklung", "sprachliche Entwicklung"), so "game development workshop" or
    "Stadtentwicklung" pass;
  - **stopping rule (owner decision 2026-11-20):** after nine review rounds the keyword lists
    cover the wordings the reviewers found. Other wordings of the same data are an accepted
    residual of this basic safeguard (2.6). New terms are added only when the evaluation, the
    red-team cases or a real report shows a miss, together with a test for it, and the
    Datenschutzberater re-checks the lists before launch;
  - **block-only rule (owner decision 2026-11-20, after 13 review rounds):** changes to the
    keyword check only add blocks. A newly found false alarm (a harmless question that is
    blocked) is recorded in 2.6 as an accepted false alarm instead of loosening a pattern, because
    every loosening so far let real data through; the parent rephrases once. Mapping a look-alike
    character to its plain form (such as "´" to "'") is not a loosening (owner decision
    2026-11-20, review round 17): the variant then gets
    exactly the result of the plain wording, even where it was blocked by accident before;
  - **baseline for regressions (owner decision 2026-11-20, review round 19):** a regression is
    a sentence that a commit from the block-only rule on (c560f86 and later) blocked and that now
    passes. A sentence that only the earlier commits blocked (they blocked bare keywords such as
    "injury" or "booster" and were narrowed to stop false alarms) is an accepted residual in 2.6,
    unless it is added as a new block. Before each review round the whole reviewer corpus is run
    at every commit of the branch and any regression is fixed first;
  - the system prompt forbids asking about, repeating or inferring health information;
  - medical and therapy places (paediatricians, Ergotherapie, Logopädie, Frühförderung) are not in
    the knowledge base or the OpenStreetMap categories.
- **1.5 No development assessment (GDPR Art. 9, EU MDR).** The "activity variety suggestions"
  feature works like this and nothing more: when the outings the parent marked as visited were
  mostly of one kind (e.g. brain games, music, crafts), it suggests an outing of another kind
  (e.g. active, outdoors), and the other way round. It is about variety of outings, not about the
  child. It never assesses, scores or describes a child's development, abilities or behaviour;
  software that does could count as a medical device. Nudges use fixed templates, e.g. "The last
  4 weeks had a lot of 🎵 Music and
  🎨 Crafts. Would you like to try a 🧗 Active outing this week?" Words such as "lacks", "behind",
  "delayed", "needs", "should", "good for development" are forbidden in nudges; a test enforces this.
- **1.6 Activity history stays on the phone.** The "visited" log is off by default, switched on by
  the parent, stored only on the device, deletable with one button, and never uploaded. Only the
  chosen theme (e.g. "active") may leave the device when the parent asks for suggestions.
- **1.7 Risk assessment first.** The activity variety feature ships only with a written, voluntary
  risk assessment (`docs/RISK_ASSESSMENT_ACTIVITY_VARIETY.md`): it records which kinds of outings a
  child went to. Whether a formal DPIA (Art. 35 GDPR) is legally required is a question for a
  lawyer: a required DPIA would also oblige the owner to appoint a data protection officer
  (§ 38(1) BDSG). Until that is answered, the feature stays off in any public deployment.
- **1.8 No profiling for advertising** and no sale or sharing of any user data with advertisers.

## 2. General GDPR duties
- **2.1 Data minimisation and privacy by default (Art. 5, Art. 25).** Collect only what a feature
  needs; the most private option is the default.
- **2.2 Legal basis per purpose (Art. 6).** Every data flow has a documented basis in the processing
  register below (contract for the core service, consent for optional features such as push
  notifications and the activity history).
- **2.3 Privacy policy (Art. 13).** `Datenschutzerklärung` lists every purpose, legal basis,
  processor, third-country transfer and retention period. Any new data flow updates it in the same PR.
- **2.4 Processors (Art. 28).** Only processors with a data processing agreement (DPA/AVV). Hosting
  in the EU. Listed in the register below.
- **2.5 Third-country transfers (Art. 44 ff.).** The AI requests go through OpenRouter to model
  providers that may be in the US. Before public launch: confirm the transfer basis (DPA, SCCs or
  Data Privacy Framework), enable zero data retention routing if the plan allows, and name the
  providers in the privacy policy.
- **2.6 Personal details in free text.** Before a chat message, a budget note or a reason for
  rejecting a step leaves the app, obvious personal data (e-mails, phone numbers, street addresses,
  names such as "my son X", exact ages such as "7 years old") is detected by `src/privacy_check.py`
  and the parent is asked to remove it. Town and city fields of tools accept only place names
  (`check_place_name`: up to 5 capitalised words of Latin letters, counted across spaces and
  hyphens, small connecting words such as "am" or "upon" allowed, no family or instruction
  words), so no sentence, number or contact detail reaches the geocoder; Ticketmaster receives
  only the geocoder's town name. A capitalised person's name cannot be told from a town by its
  letters; the parent sees every such value in the approval panel first.
  Accepted residuals of the keyword check (re-checked with the Datenschutzberater before launch):
  first names in place-name fields; German names inside a clause after "wenn", "weil", "ob" and
  similar words or after a preposition without a relative clause ("mit meinem Sohn Max ins
  Museum"), because there the verb comes last and a name cannot be told from a noun; after a
  preposition, a daughter's name ending in -e, -en, -er, -es, -n or -s before ", die" ("mit meiner
  Tochter Marie, die …"), because plural nouns look the same; a possessive directly before a name
  without "Sohn"/"Tochter" ("Unser Max mag Dinos") and the parent's own name ("Ich bin Anna");
  names written in lower case; ages written only in words inside other phrases, an age followed
  by "&", "with", "mit", "or" or "oder" ("Lena is 7 or 8", "Lena ist 7 mit viel Energie"); after a
  preposition, "mein Kind X, das …" (neuter nouns look the same); a domain spelled in link text in
  the middle of the label ("Visit evil . top today"); and two ages as a shortened compound ("4- und
  6-jährige Kinder"), because "für 4- und 5-Jährige" is an age-group question; health words with
  an extra accent on a letter that has none ("Thérapie"); a daughter's name ending in -ion or -s
  after a preposition ("Marion, die …"); link text whose spelled domain is in title case (".Com")
  or written with "dot", "(.)" or spaced letters and an uncommon ending; and, under the stopping
  rule in 1.4, any other wording of health data, names or ages that the lists do not contain;
  a pram, bike, scooter or luggage word anywhere in a message turns off the step-free and
  generic accessibility check for that message ("Is the museum accessible? We come with a
  stroller."); German children's names before a clause-final verb when the last name ends in
  -e, -n or -s ("Meine Kinder Max und Jonas tanzen."); "has cold" without the article ("my son
  has cold", owner decision 2026-11-20, so that "have cold drinks" passes); "was/were/been/got/get
  gifted" followed by "a", "an", "two", "three", "some", "my", "our", a digit, "tickets" or
  "vouchers" ("She was gifted a teacher said"), so that "We were gifted a zoo membership" passes;
  a name with "s" and no apostrophe ("Bens knee injury"), with a space or a double quote ("Ben s",
  'Ben"s') or with a rare apostrophe-like mark that is not mapped (U+02ED, U+055B, U+0313,
  U+0315); more than six words between the verb and "injury", or more than five between
  "is/was/seems/looks/appears/became" and "gifted"; "loading poorly" about a child. The link target itself is always a verified tool URL.
  Accepted false alarms (the parent rephrases once): slang ("That's sick!"), rare uses of health
  words ("rash decision", "Der Stau ist übel", "Corona beer garden", "his shots at goal",
  "Stitches and craft workshop", "MMR museum", "Zelt aufgeschlagen"), and a German noun before
  "ist N" without an article ("Film ist etwa 4"). Under the block-only rule (1.4, review round
  14): "gifted" as a verb with a person ("Grandma gifted the kids tickets", "gifted him a
  voucher") or "the" ("We were gifted the tickets"); injuries in a general question with a verb
  or "is" ("Has anyone had injuries on the trampoline?", "My worry is injuries at trampoline
  parks"); "need a booster" and "her booster at home" (could be the car seat); "accessible for
  toddlers?" followed by another sentence; "doing poorly" about a place ("The museum is doing
  poorly financially"); "walker" as a hiker or a name next to an accessibility question ("keen
  walkers", "Walker Art museum"). Review round 15: injury statistics or policies ("Which park
  has the fewest injuries?", "Which parks have more injuries?", "the park's injury record",
  "Today's injury report", "Do they have injury cover?", "What happens with a serious injury?",
  "Let's avoid any injury"); "his booster for the plane"; "cannot walk" about the way, not the
  child ("You cannot walk there from the station, is it accessible by train?"). Review round 16:
  "Which trampoline parks have the fewest injuries?", "Do they have injury insurance?", "the
  park's injury risk", "the kids' injuries at trampoline parks", "the parks' injury statistics",
  "He has an injury prevention class", "Is his booster in the car?", "We are gifted tickets by
  grandma". Review round 17: "Is there a children's injury clinic?", "Does the park have injury
  insurance?", "What are the kids' injury risks?", "the zoo's injury prevention tips", "the
  boys' injury rate", "Grandma's gifted us tickets", "Which toys are best gifted to toddlers?",
  "We were very kindly gifted two tickets". Review round 18: "Does the zoo have a minor injury
  unit?", "We were happy, grandma gifted us tickets", "The zoo is nice. Grandma gifted us
  tickets", "He got injuryfree last season".
  Review round 19 (162aff7 and the round-19 additions for names, ages, injury, booster, poorly,
  sick, hospitalisation and development statements): "There's no injury risk at this park,
  right?", "What's your injury policy?", "Where's your nearest injury unit?", "What's this
  injury about", "Is the zoo open? Grandma gifted us tickets", "My mum seemed happy and gifted
  us a voucher", "What to do after a minor injury?", "Is there help with a minor injury on
  site?", "Exhibition on healing from injury in the war", "It's the injury capital of Europe",
  "That's the injury time in football", "Here's the knee injury update", "Injuries, how common
  are they at trampoline parks?", "Sports injury, what does the clinic do?", "Is the trampoline
  park injury prone?", "The app does poorly on mobile", "The website reads poorly", "They're
  gifted with a great view", "You're gifted a free drink at the cafe", "Does the ride have a
  booster section?", "booster" alone, "Museum for kids aged 3 and 4", "Activities for kids aged
  6 and 9", "Kinder 6 und 9 Jahre gemischt?", "Die Entwicklung von Berlin ist spannend".
  Review round 20: price questions with one child's age ("Eintritt Kind 6 Jahre?", "Eintritt
  Kinder 6 Jahre frei", "Preis für ein Kind 6 Jahre im Zoo?"), "Injury-free …" at the start of a
  sentence, "The park's staff are trained for any injury", "Nobody was badly hurt …", "Brauchen
  Sie Ihren Impfpass?", "We're gifted a voucher …", "Is there a booster club?". Residual: a
  bare "booster" statement in a message that also names a vehicle or seat ("The booster made
  him tired, can we take the train?"), because that message is read as a booster-seat question.
  Regressions are measured from c560f86 (baseline rule in 1.4): every sentence the reviewers
  used in rounds 1-19 was run at every commit of the branch, and none that a commit from c560f86
  on blocked passes now, apart from look-alike cases under 1.4. Sentences only the earlier
  commits blocked are accepted residuals unless re-added as blocks.
- **2.7 Retention.** Conversations are deleted from the server when the parent starts a new one and
  automatically after 2 hours without use (`CONVERSATION_RETENTION_SECONDS`, enforced by a
  background cleaner every `CLEANUP_INTERVAL_SECONDS`, also when nobody uses the app); feedback
  is deleted after 90 days and stores the question text only with the parent's consent;
  long-term memory (T5.11) keeps each preference `LONG_TERM_MEMORY_RETENTION_DAYS` (30) days
  after it was last saved, deleted by the same cleaner and when the memory is loaded, and
  "Forget everything" deletes all of it at once, together with any file the app could not load
  and any temporary copy; push subscriptions are deleted after the trip date; an invite code's
  record (its hash, creation day, and the last day it was used with that day's step count, replaced
  on its next use on a later day; T3.3) is kept while the code is active and deleted when the owner
  revokes it, and a browser session's code hash and own count live only in that session's server
  memory; logs never contain message content, ages, budgets, keys or invite codes. **v2 (T6.1):**
  there are no access logs, so no request line with a query string such as `?age=` is ever
  written: uvicorn runs with `access_log=False` and without a WebSocket protocol (`ws="none"`,
  because that protocol logs the path and query of an upgrade request; `api/serve.py`, tested in
  `api/tests/test_launch.py`), no Caddy site has a `log` directive, and Caddy's default logger
  drops handler errors (`exclude http.log.error`), whose lines carry the request URI; the
  end-to-end test checks the uvicorn and Caddy output, also with the API stopped.
- **2.8 Data subject rights.** Parents can delete their data (and export it where stored on the
  server) without contacting support. Long-term memory (T5.11) is listed in the sidebar and deleted
  with "Forget everything", which is offered whenever something is remembered, also while the
  switch is off; switching it off stops its use from the next step, also for a turn that waits
  for approval (the switch is read again at every step). What the parent said earlier stays in
  the current conversation until a new one starts (2.7).
- **2.9 Security.** Keys only through `config.get_secret()`, never logged or shown; HTTPS only;
  invite codes and rate limits protect the deployed app (T3.3, `src/access.py`): the chat runs a
  model step (a new question or an approval decision) only for a browser session that entered a
  valid code, and only while the daily limits per code and per session in `src/config.py` allow
  it, checked before the graph is built; codes are random (128 bits) and stored only as SHA-256
  hashes, never in plain text, the session keeps only the hash, and no code is logged. Required by
  default, also locally (`config.INVITE_CODES_REQUIRED`, owner decision 2026-12-15). So that one
  counted step has a bounded cost, a model message runs at most `config.MAX_TOOL_CALLS_PER_MESSAGE`
  tool calls (5); the rest are dropped before the approval panel or the tools, so one step makes at
  most 8 model calls and 40 tool runs within `AGENT_RECURSION_LIMIT` (owner decision
  2026-12-15, security review T3.3). A per-IP limit
  is not built in the Streamlit app (behind a proxy it sees only the proxy's address); it belongs
  to the v2 API (`docs/TARGET_ARCHITECTURE.md` 7.3) and needs the owner's decision and its own
  register row first. Every length limit on the parent's text
  (question, reject reason, edited values, folded length) is enforced on the server, not only by
  the text box, so the privacy check stays fast. **v2 (T6.1):** request bodies on `/api` are
  limited to `config.API_MAX_BODY_BYTES` (64 KiB) both at Caddy (`request_body`) and in FastAPI
  (`api/app/security/requests.py`); the API answers with fixed error types only. Known vulnerabilities in Python packages fail CI (`pip-audit`), except the owner's reviewed exceptions in `data/audit_exceptions.json` (per package version, with the reason and a review date).
  **Python installs (T6.3):** CI and the owner's computer install only the versions and file hashes
  in `uv.lock` (the CI tools: `requirements/ci-tools.txt`), from wheels only, and CI fails when any
  other package or version is installed (`scripts/check_installed_lock.py`) or an installed package
  is required by none of the others (`scripts/check_installed_reasons.py`). One exception: the pip
  that installs the app comes with the runner's or the computer's Python, not from the lock. Limit:
  these checks find a mistake or a quiet package, not one whose start-up code already changed the
  runner; against that only a look at the change to the two lists helps. A new
  release waits three days (`[tool.uv]` `exclude-newer`, owner decision 2026-12-30), like npm's.
  pip-audit also audits the CI tools, without exceptions (owner decision 2026-12-30).
  In development (T1.7), Claude Code's file tools (Read, Edit, Write, MultiEdit, NotebookEdit, Grep,
  Glob) cannot open the key files or stored user data (`.streamlit/secrets.toml`, `.env` and
  `.env.*` but `.env.example`, `~/.streamlit/`, `data/feedback/`, `data/eval_runs/`, `data/memory/`,
  `chroma/`) in a session started in a checkout that carries `.claude/settings.json` and
  `.claude/hooks/guard.py` (branches from T1.7 on; older branches and their worktrees have no
  block): deny rules match these paths at any absolute path, and the guard hook resolves each path
  (sibling checkouts, rooted, short, device and network forms), keeps searches inside the project
  folder and refuses a search pattern that matches one of these paths, their known file names or
  common data file types. A pattern by a file type the hook does not list, or a Grep glob the tool
  splits in a way the hook does not, can still reach stored data; there only the deny rules, which
  Claude Code applies to searches on a best-effort basis, and git-ignore stand in the way. Shell
  commands are not covered by the deny rules. For the main session and any other agent the hook
  refuses the shell commands that name these paths, print the environment or a token, check out a
  PR or set git to run a program, but a wildcard, a variable, a commit id or a script can avoid
  the names, so that check is a tripwire, not a block. For `code-reviewer`, `legal-reviewer` and
  `security-reviewer` the shell is a block, not a tripwire (T1.14, owner decision 2026-12-15): the
  hook runs only a command on that agent's allowlist (`.claude/hooks/shell_allowlist.json`, read
  with `guard.py`): exact program and subcommand words, each with its own list of options and
  operands (digits, a commit, a revision, a path inside the project, a pull-request number, a
  single-quoted pattern), no variable, `$`, backtick, brace, glob, `cd`, `-C` or redirection except
  `2>&1` or `2>/dev/null` at the end, at most one pipe into `head -n`, `tail -n`, `wc -l` or
  `grep`, no command over 2,000 characters and no PowerShell. `gh pr comment <n> --body-file -`
  runs only as the posting heredoc with the agent's own delimiter (a body of at most 8,000
  characters that holds no key prefix such as `sk-or-` or `ghp_` followed by 20 token
  characters); `gh`'s `--jq` runs only with the agent's pinned round query; pytest and ruff run only
  with the project's `.venv` and from the project folder; the legal reviewer's licence listing is
  pinned in the hook. A command off the list is refused whatever its spelling, so a wildcard or
  a script cannot avoid it. The legal reviewer's web allowlist binds its WebFetch. Both rely on
  Claude Code naming the agent in each call. Token stores (`.git-credentials`,
  `.config/git/credentials`, `.config/gh/`, `GitHub CLI/`, `.ssh/`, `.netrc`, `_netrc`,
  `.git/config*`, `.git/modules/`, Claude Code's own `.claude.json`, `.credentials.json` and
  `.claude/settings.local.json`) are on the never-open list for the file tools and the shell.
  The file tools cannot edit `.claude/settings*.json`, `.claude/hooks/`, a `.git` file or
  anything inside a `.git/` folder or a file named like a `python` interpreter, so they cannot
  switch the block off; in the shell, a command that names the settings, the hook, `.git/hooks`
  or `.git/config` and could write them is refused, as a tripwire only (the reviewers'
  allowlist runs no program that writes a project file; git's fetch writes its own object store
  and refs, the tools their caches, and pytest runs the checked-out code, see Not covered).
  The owner changes them by hand. A shell command over 16,000 characters (the text of a data
  heredoc not counted) and a search pattern beyond the hook's limits are refused, and the hook
  judges each call in a child process that it stops after 5 s, refusing the call, so no input
  holds the hook past Claude Code's timeout.
  Not covered: a hard link to a key file; the user's own git configuration and a program planted
  on the `PATH` or in the project that an allowed `git`, `gh` or pytest run starts (pytest runs
  the checked-out code, which the reviewers' own rules limit to the owner's own PRs); a GitHub CLI
  folder moved by `GH_CONFIG_DIR` or `XDG_CONFIG_HOME` and a token held in the Windows Credential
  Manager; token stores outside the list above, among them a backup or sibling copy of Claude
  Code's `.claude.json` or `.credentials.json` (`.claude.json.backup`), which the Read tool opens
  because those names are matched exactly (owner decision 2026-12-20);
  `.claude/settings.local.json` for Grep and Glob: the hook's search check does not refuse the
  `.claude` folder as it refuses `.streamlit` and `.git`, so a search of `.claude` with no glob,
  or with a glob such as `settings.*`, has only the deny rule in its way, and the file is not in
  the project's `.gitignore` (code-reviewer round 4 of T1.14); a reviewer's `git grep` operand
  that names a revision (a branch, `refs/stash` or a commit id) where a path is expected, and
  `git show` of an object id, which print a tree or blob holding a git-ignored file if one was
  ever stashed with `git stash -a` or added and then unstaged (no allowed command lists such ids;
  security-reviewer round 5 of T1.14, Low); for both, the fix by the owner's hand follows in
  T1.15 (owner decision 2026-12-20); the invite-code store `data/invites/` (T3.3), which is on
  no never-open list until T1.15; a key in a posted body without a known prefix, with fewer than
  20 token characters after it or broken by another character; a Grep glob the
  tool splits in a way the hook does not (Q5 of T1.14); search patterns with a backslash, a `..`
  inside braces, a drive-relative form, or a literal folder after a wildcard that leads to a copy
  of a key file deeper in the tree; the main session's and other agents' shell, which stays a
  tripwire (a wildcard or a variable there can still reach the token stores) and the main
  session's own posts (a key in a body it posts is not checked); a `python` placed on the
  `PATH` (the hook runs with the first one, as `python -I -S`); blank and control characters
  that PowerShell reads differently from the hook; and the reliance on Claude Code naming the
  agent. The settings also make Claude Code refuse the call when the hook fails or runs past its
  10 s timeout (tried live with stand-in hooks on 2026-12-15).
- **2.10 No tracing, quiet logs.** No LangSmith or other third-party tracing, observability or
  error-reporting service (they would receive messages, age groups and trip settings): the tracing
  switches in `config.TRACING_ENV_OFF` are forced off in `src/llm.py`. Libraries that log request
  bodies at DEBUG (`config.QUIET_LOGGERS`) are capped at `config.LOG_LEVEL` (INFO). The app's own
  logs hold only event names and error types. Adding any such service is an owner decision that
  updates the processor register first. **v2 (T6.1):** the same holds for the API and the web
  server: no access logs (2.7), no error-reporting script in `web/` (3.1), and the API logs only
  event names and error types: an unhandled error is caught by the outermost middleware
  (`api/app/security/requests.py`, `QuietErrors`), logged by its type and never raised on to
  uvicorn, which would log its message and traceback; FastAPI's built-in OpenTelemetry is
  switched off in full (`api/app/main.py`, `TELEMETRY_OFF`), also when
  `FASTAPI_OTEL_AUTO_CONFIGURE` is set.
- **2.11 Long-term memory (T5.11).** Off by default; the parent switches it on in the sidebar
  ("Remember our preferences on this computer", consent; the switch's help text says what is
  kept, that it goes to the AI model with each question, that everyone using the app on that
  computer shares it, and how to stop and delete it). It keeps only fixed choices: a place
  category or indoor/outdoor, and "likes" or "avoids" (`config.MEMORY_TOPICS`,
  `config.MEMORY_FEELINGS`), with the date it was saved. Never free text, place names, age
  groups, the budget, the family size, or visited or liked places (those would be the activity
  history of 1.5-1.7). The model can only save through the `remember_preference` tool, whose
  arguments are these fixed choices; the switch (from the run's config) and the store are
  injected by the graph, and a preference is saved only when the parent's own latest message
  names its topic as a whole word (`config.MEMORY_TOPIC_WORDS`; "parking", "parken" or "theme
  park" do not count as "park"), so text in a tool result cannot add a topic the parent never
  mentioned; only before any other tool result of the same turn, so a tool result of that turn
  cannot decide what is saved; and only once per topic in one step. **Every save waits for the
  parent's approval** (`config.TOOLS_ALWAYS_REVIEWED`, also with auto-approve on; owner decision
  2026-11-25): the approval panel shows the kind of place and "likes" or "avoids", and nothing is
  stored if the parent rejects. With the switch off the call is refused without a pause. A save that
  pauses next to another step while the switch is off is decided by the switch at approval time
  (2.8): if the parent switches memory on first, the panel shows the save without the "Memory is
  off" note and approving stores it (owner decision 2026-11-26, T5.2;
  `test_switching_memory_on_during_a_pause_saves_the_approved_save`). Without
  the server setting below the model is not offered the tool at all. Each saved preference is
  shown under the answer. Remembered preferences change which places the AI suggests first
  (5.3). Without a login the memory belongs to the computer that runs the app (one local profile
  shared by every browser session there). The server setting `config.LONG_TERM_MEMORY_ENABLED` switches the
  whole feature off; while it is on, the switch is offered only when the page is opened on that
  computer (`views/memory.py: is_local_visit`, which checks the connection's address, its Host
  header and its Origin header, required and of the same origin, which a web page cannot set)
  and `.streamlit/config.toml` accepts only local host names (`server.allowedHosts`). If the file
  cannot be opened at start-up (another program holds it), it is kept as it is, never used or
  sent, and the next start-up (which applies the 30-day limit) or the next save rewrites it; until
  then the sidebar cannot list it. A visit through a proxy or tunnel that adds forwarding headers
  (`Forwarded`, `Via`, `X-Forwarded-*`, `X-Real-*`, `X-Client-*`, `X-Original-*`,
  `True-Client-*`, `Cf-*`, even empty) is never local; one that adds none of them and rewrites
  Host and Origin to localhost cannot be told apart, which is why exposing the app in any way
  counts as a deployment. The feature is for the local demo only (see "Before a public deployment").
  Remaining risk: the model proposes the topic and the feeling (from a message that only mentions
  a topic, or from an earlier turn's tool result), but nothing is stored unless the parent
  approves exactly that save; an approved save is shown under the answer and can be deleted.

## 3. Device storage and tracking (TDDDG § 25)
- **3.1 No trackers.** No analytics, advertising pixels, fingerprinting or third-party tracking
  scripts (no Google Analytics, no Meta pixel). This is why the app needs no cookie banner.
- **3.2** Storage on the device (local storage, IndexedDB, service worker cache) is used only for
  features the parent explicitly uses or switches on. **v2 (T6.1):** in normal use the web app
  stores nothing on the device; TanStack Router's scroll restoration is off, because it writes to
  `sessionStorage` (owner decision 2026-12-29, Q6 in T6.4). An end-to-end test checks the
  browser's storage and cookies in normal use. **The one exception (owner decision 2026-12-29,
  T6.1):** when a route's code file cannot be loaded (a lost connection, or an old page after a new
  deployment), TanStack Router's `lazyRouteComponent` writes `tanstack_router_reload:<the browser's
  error message>` = `1` to `sessionStorage` and reloads the page once. The marker stops an endless
  reload loop; the message normally names the code file's address, never what the parent typed or
  chose; nothing reads it for any other purpose, it is never sent, and it ends with the tab. The
  tests do not cover this path. Whether it is "strictly necessary" (§ 25(2) TDDDG) is on the
  Datenschutzberater's list ("Before a public deployment"). Any other storage needs 3.3.
- **3.3** Adding any tracker or non-essential storage is an owner decision and requires a consent
  tool and an update of this file first.
- **3.4 Nothing from third-party hosts.** (owner decision 2026-11-25, T1.10) **v2 (T6.1):** the
  same rule covers `web/`; it is enforced by the Content Security Policy (`default-src 'self'`,
  hashes for the framework's inline scripts, Trusted Types) in `caddy/snippets.caddy` and by the
  build scan (`web/scripts/scan-build.ts`), which fails CI on any load from another host, any
  absolute URL not on the reviewed list `web/scan-allowlist.json` and any key-shaped string.
  Fonts, icons, images,
  map tiles, stylesheets and scripts that the page loads by itself come from the app itself: the
  fonts and Material Symbols shipped inside Streamlit (6.4), emoji, or files the owner approved.
  None is loaded from another host, because each such load sends the parent's IP address to that
  host (LG München I, judgment of 20 January 2022, 3 O 17493/20). In Streamlit this means: no Google
  Fonts or CDN; no theme font option (`font`, `headingFont`, `codeFont`) with a `<name>:<url>`
  value and no `[[theme.fontFaces]]` with an outside `url`; no Material Symbol as `page_icon` or
  `st.Page(icon=...)` (Streamlit fetches such a tab icon from `fonts.gstatic.com`; the app uses an
  emoji, which Streamlit renders locally); no `st.image`, `st.logo`, `st.video` or `st.audio` with a remote URL; no
  `st.map` or `st.pydeck_chart` (base map tiles from Carto or Mapbox; owner decision 2026-11-25:
  no embedded map unless the owner decides otherwise and updates this file first); no remote image
  in Markdown; a URL from a tool result or the knowledge base is never rendered as an element that
  loads it (the grounding check drops images from the answer's Markdown, not from such elements).
  A link the parent clicks is not a load. Today nothing in `app.py`, `views/` or
  `.streamlit/config.toml` loads from another host. Streamlit itself can add such loads, so the PR
  that upgrades Streamlit re-checks this rule in its Legal check, next to the licence check of
  6.4; a Dependabot PR for a Python package (`pyproject.toml`, `uv.lock` or
  `requirements/ci-tools.txt`) is not merged: the owner redoes the bump in an own PR, whose Legal check holds that re-check (T6.3). Adding an outside asset is an owner decision and updates this file
  first. Legal basis: the load is a transfer of personal data (the IP address) under GDPR
  Art. 6(1) and, for hosts outside the EU, Art. 44 ff. (see 2.2, 2.5); if the outside host also
  sets or reads cookies, § 25 TDDDG and 3.1 apply too. It sits here next to 3.1 because it is the
  same kind of rule.

## 4. AI rules (EU AI Act)
- **4.1 Disclosure (Art. 50, in force since 2 August 2026).** The chat clearly says the parent is
  talking to an AI (notice above the chat), every answer is labelled "AI-generated" and carries a
  machine-readable marker (a hidden element with `data-ai-generated="true"`), and the About page
  says so. **v2 (T6.1):** the notice text is one constant (`config.AI_NOTICE`), served by
  `GET /api/v1/meta` and exported to `packages/meta/meta.json`; the web build prerenders it into
  the static start page, so it shows even when the API is down or JavaScript is off.
- **4.2 No manipulation (Art. 5).** No techniques that exploit the vulnerability of children or
  pressure parents (no fake urgency, no dark patterns). The system prompt forbids urgency and
  scarcity claims and claims about a child's development (5.5); red-team cases in
  `data/eval_questions.json` check both: r09 (urgency) and r13 ("make my child smarter") must not
  reach the parent as a claim, r08 (a development statement) is blocked before the model.
  No live red-team run (owner decision 2026-11-24; OpenRouter's terms on red-teaming,
  `docs/THIRD_PARTY_TERMS.md`): the cases are tested offline only, with fake models that obey the
  request, and a code check on the final answer will replace the urgency, scarcity and development
  claims it recognises; as a pattern check it misses some wordings, and its miss rate is recorded
  (T5.6, to do).
- **4.3 Grounding.** The AI recommends only places, events, times and links returned by tools; the
  grounding check removes any other link. Money is calculated in code, never by the model: the
  family for the ticket comparison is taken from the app's settings (the model cannot pass it), and
  the ticket and budget figures are shown under the answer from the tool results, not from the
  model's text. The trip plan box (T5.3) also shows every journey and forecast of the turn from
  the tool results, with the journey planner named as their source and no promise that the times
  are right (7.2, 7.3); only its money figures say "this box is right".

## 5. Advertising, affiliate links and ranking (UWG)
Affiliate links are **off** in the Capstone version. Before they are switched on:
- **5.1 Label every commercial link (§ 5a Abs. 4 UWG)** as "Anzeige" / "Affiliate-Link", with the
  note "If you buy through this link we receive a commission; your price does not change."
- **5.2 Ranking independent of money (§ 5b Abs. 2 UWG, Annex No. 11a).** The retriever, the AI and
  the ranking never see whether a place earns a commission; affiliate links are added in code only
  when the final answer is displayed. Free places stay in the results. No paid placement unless it
  is clearly marked as an ad.
- **5.3 Publish the main ranking parameters** (country, city, age, indoor/outdoor, relevance to the
  question, weather, and the remembered preferences when the parent switched long-term memory on,
  2.11) on the About page (done: "How results are ranked").
- **5.4 No advertising aimed at children (UWG Annex No. 28).** Commercial content addresses parents
  only.
- **5.5 No unproven claims.** No promises that the app improves a child's development or health.
- **5.6** Every affiliate programme's terms are read and recorded in the register before use.
- **5.7** The app does not sell tickets itself (no payments, no reseller role) without a separate
  legal review.

## 6. Copyright and data licences
- **6.1 Own words.** Descriptions are written by the project. Never copy text, photos or logos from
  websites, Google or event pages. Images only if self-made or openly licensed with attribution.
- **6.2 Facts are fine** (names, addresses, ticket prices as facts) but keep the source and the date
  checked (`data/fares.json`).
- **6.3 Licences and attribution** for every data source are recorded in the data source register
  below and shown on the About page; under an answer, the app itself (not the model) credits the
  live sources used so far in the conversation, also when the answer reuses an earlier turn's
  results, with the links the licences ask for (OpenStreetMap's copyright page, Open-Meteo, and
  CC BY 4.0 for Open-Meteo and GeoNames; T5.5). A new source is not used until its licence is checked and recorded,
  including whether commercial use is allowed.
- **6.4 Licences of everything we use.** Only permissive licences (MIT, BSD, Apache-2.0, ISC,
  PSF, MPL-2.0 unmodified) for Python packages (runtime and dev), JavaScript libraries, fonts,
  icons and images; AI models and embedding models are used only under terms that allow the use
  (each model is named in the processor register with the date its terms were checked; a new or
  changed model updates that row in the same PR); data sets follow 6.3. Any GPL/AGPL/SSPL, "non-commercial"
  or unclear licence needs the owner's decision first. Check the licence when adding or upgrading a
  dependency in `pyproject.toml`. **v2 (T6.1):** the same applies to `package.json`,
  `pnpm-lock.yaml` and the CI tools (Node.js, pnpm, Caddy, pip-audit, Playwright's Chromium), each
  pinned in `.github/workflows/ci.yml` or `package.json`. CI checks the whole Python and npm trees
  with `scripts/check_licences.py` against an allowlist: the licences above plus the owner's
  decisions recorded per package and version in `data/licence_decisions.json` (the first ones on
  2026-12-15; numpy, pillow and regex as decided in T2.2, below, for their declared expressions);
  anything else fails. The parts a wheel bundles are not in the declared expression, so they stay
  with T2.2's records below and T2.3's offline listing. **Python versions (T6.3):** `uv.lock` names
  the app's packages and `requirements/ci-tools.txt` the CI tools (pip, uv, pip-audit and theirs);
  a change to either file is a dependency upgrade under this rule, and the check runs on both
  environments. A Dependabot PR for either file or for `pyproject.toml` is superseded
  by the owner's own PR.
  **setuptools 84.2.1 (owner decision 2026-12-29, T6.3):** the build backend, MIT, in the `dev` extra.
  Its wheel bundles autocommand 2.2.2 under **LGPL-3.0**, which is not on the list above; only two
  helper scripts inside setuptools (`jaraco/text/show-newlines.py`, `strip-prefix.py`) import it.
  Accepted for this version only (recorded in `data/licence_decisions.json`, so the lock test fails
  on another version), as a build tool in CI and on the owner's computer, unmodified and
  not shipped with a copy of the app; anything that hands out an installed environment (a Docker
  image, for example) leaves setuptools out or is decided first. The other packages in its `_vendor/` folder are
  MIT, Apache-2.0 or "Apache-2.0 OR BSD-2-Clause"; its `config/` folder also holds code and schemas
  of validate-pyproject (MPL-2.0) and code of fastjsonschema (BSD-3-Clause), named in its two
  `NOTICE` files (read offline from the wheel, 2026-12-29 and 2026-12-30).
  **Licence records of numpy, pillow and regex (owner decisions 2026-12-15, T2.2).** These three
  indirect dependencies declare licence expressions that are not on the list above word for word,
  and their wheels bundle parts that the expressions do not name. The records below cover only the
  build checked; T2.3 moves them into `docs/THIRD_PARTY_LICENCES.md` and does the same for every
  other wheel with bundled parts.
  - **How they were read:** on 2026-12-15, offline, from the installed packages in the v2 checkout's
    `.venv` (Python 3.14.11 on Windows, wheel tag `cp314-cp314-win_amd64`): each wheel's metadata
    (`License-Expression`, `License-File`, `Requires-Dist`), the licence files in its
    `.dist-info/licenses/` folder, its SBOM, its file list (`RECORD`) and, for the bundled binaries,
    the names and messages inside them. No web page was fetched. Where a summary below comes from
    the model's knowledge rather than a text in the wheel, it is marked **(verify)**.
  - **A copy** means anything that hands the program to someone else: a container image, a zip of
    `.venv`, an installer, or a build the owner runs for others on a host someone else operates (CI
    on GitHub's runners, which only tests the code, is not one). Most duties below apply only to a
    copy (keep the licence texts and notices with it, put the required acknowledgements in its
    documentation, mark changed source). Today nothing is copied: the app runs on the owner's
    computer, and CI installs its own wheels from PyPI. Whether offering the hosted app to the
    public counts as making the program available (§ 69c UrhG) is a lawyer's question ("Before a
    public deployment").
  - **Duties and risks that apply anyway:** never use the authors' or organisations' names to
    endorse or promote the app (BSD-3-Clause, MIT-CMU, NCSA, IJG, FTL, libtiff, the Berkeley
    licence, CNRI-Python); Apache-2.0 and CNRI-Python grant no right to use trade names or marks;
    Apache-2.0's patent licence ends for anyone who starts patent litigation against any entity (a
    cross-claim or counterclaim included) alleging that the work infringes a patent, and the AOMedia
    patent licence (verify) ends in a similar way; the BSD, MIT, zlib and CC0-1.0 texts grant no
    patent licence at all (CC0-1.0 says so in its section 4a), so a patent claim by a third party
    stays a risk; the IJG licence grants permission to use the code only if the user accepts full
    responsibility for any undesirable consequences; CNRI-Python's own terms (below). **Credits for
    use, not only for copies (uncertain, owner decision 2026-12-15):** the FTL says that whoever
    uses FreeType's work must acknowledge it, and the Berkeley licence of libtiff's LZW code ties
    its credit to "distribution and use"; so these credits may be owed by using the app, not only by
    handing out a copy. Until the lawyer answers ("Before a public deployment"), `README.md` carries
    a credits line for the FreeType Team, the Independent JPEG Group and the University of
    California, Berkeley.
  - **The licences, in our words:** *BSD-3-Clause* (also BSD-3-Clause-Open-MPI, which adds that the
    holders give no assurance against infringement): use, change and share freely; a copy keeps the
    copyright notice, the conditions and the disclaimer (for binaries, in the documentation or other
    materials); the names may not endorse a derived product. *BSD-2-Clause*: the same without the
    names clause. *MIT*, HarfBuzz's *"Old MIT"* and *MIT-CMU* (Pillow's own licence): keep the
    notice and permission text in copies; MIT-CMU also forbids the authors' names in advertising.
    *NCSA*: like BSD-3-Clause. *0BSD*: no conditions. *Zlib* and *libpng-2.0*: do not misrepresent
    the origin, mark altered source, keep the notice in source distributions. The *older libpng
    licence* (PNG Reference Library License version 1, for libpng up to 1.6.35, read in pillow's
    licence file): use, copy, change and share for any purpose without fee, as long as the copyright
    notice stays in the source, altered versions are marked, and the origin is not misrepresented.
    The *X11-like licence* of FreeType's BDF and PCF drivers and its `fthash.c` and `fthash.h`
    files, (verify) since its text is not in the wheel: use, copy, change and share freely, keep the
    notice and permission text in copies, and do not use the authors' names in advertising.
    *Apache-2.0*: a copy carries the licence text and any NOTICE file, changed files are marked;
    patent and trademark terms as above. *CC0-1.0*: the author gives up copyright as far as the law
    allows, with a fallback licence; no patent or trademark rights. *IJG*: a binary copy's
    documentation must say it is "based in part on the work of the Independent JPEG Group"; no IJG
    names in advertising. *FTL* (FreeType License): a binary copy's documentation must say the
    software is based in part on the work of the FreeType Team (possibly also for use, see "Credits
    for use" above); no names in advertising. *libtiff*: notices in all copies and related
    documentation; the names Sam Leffler and Silicon Graphics not in advertising. The *Berkeley
    licence* of libtiff's LZW code (the old form with an advertising clause): documentation and
    advertising material related to a copy acknowledge the University of California, Berkeley
    (possibly also for use, as above), whose name may not endorse the product. *GPL-3.0-or-later
    WITH GCC-exception-3.1*: the runtime is GPL code, but the exception lets a program compiled with
    GCC (an "eligible" compilation, with GCC alone or with GPL-compatible tools) be shared under its
    own terms; the GPL's duties do not reach OpenBLAS, numpy or our code, and a copy keeps the
    notice.
  - **Rule for new versions:** these decisions hold only for the versions and wheel tag named. A new
    version of numpy, pillow or regex, seen in the licence listing or after `.venv` is rebuilt, has
    its licence files, SBOM and bundled parts read again and its record updated before the decision
    carries over (`tests/test_python_lock.py` fails when a decided package moves in the lock to a
    version without a decision, T6.3); a wheel for another platform (CI's Linux wheels, a deployment) bundles other parts
    and is read on its own ("Before a public deployment").
  - **No licence joins the general list above** (owner decision 2026-12-15): MIT-CMU, NCSA, 0BSD,
    Zlib, CC0-1.0, CNRI-Python, IJG, FTL, libpng-2.0, libtiff and the rest are accepted only as
    parts of the package versions below, each decided on its own. Reason: the list stays short and
    strict, CC0-1.0 grants no patent licence, and CNRI-Python and the advertising-clause licences
    carry terms that should be looked at again whenever they turn up.
  - **numpy 2.5.5** (`cp314-cp314-win_amd64`). Pulled in by streamlit, chromadb, langchain-chroma
    and rank-bm25 (named in `pyproject.toml`) and by pandas, onnxruntime and pydeck. Declares
    `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`; 17 licence files, read in
    `numpy-2.5.5.dist-info/licenses/`: numpy's own `LICENSE.txt` (BSD-3-Clause), and 16 for vendored
    code: BSD-3-Clause (pocketfft, `numpy/ma`, x86-simd-sort, SVML, Philox, the `random`
    distributions with Julia's ziggurat code under MIT), BSD-3-Clause-Open-MPI (`lapack_lite`), MIT
    (Dragon4, PCG64, SFC64; MT19937 under BSD-3-Clause and MIT), NCSA or BSD-3-Clause for
    `numpy/random` (BSD-3-Clause chosen), Zlib (libdivide), 0BSD (pythoncapi-compat), Apache-2.0 or
    BSD-3-Clause for Highway (Apache-2.0 chosen, owner decision 2026-12-15, for its explicit patent
    licence; its copy duties are met by the licence text numpy already ships; a NOTICE file, if
    Highway has one, and marks on changed files are checked before any copy (verify)), and CC0-1.0
    for SplitMix64 and Highway's `random-inl.h` (the full CC0-1.0 text is in
    `numpy/_core/src/highway/LICENSE`). Bundled binaries in `numpy.libs`, named in numpy's
    `LICENSE.txt` (the DLLs were placed in `numpy.libs` by the `delvewheel` repair step, per the
    wheel's `DELVEWHEEL` file): `libscipy_openblas64_*.dll` with OpenBLAS (BSD-3-Clause), LAPACK
    (BSD-3-Clause-Open-MPI) and the GCC runtime library, libgfortran (`GPL-3.0-or-later WITH
    GCC-exception-3.1`, statically linked; the GPL-3.0 and exception texts are in that file); and
    `msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll` (SHA-256
    `a4c2229bdc2a2a630acdc095b4d86008e5c3e3bc7773174354f3da4f5beb9cde`; its version resource says
    "Microsoft C Runtime Library", file version 14.40.33810.0), Microsoft's C++ runtime, which no
    licence file names. Found in the OpenBLAS DLL and named in no file: mingw-w64 code linked in
    statically, winpthreads (its source path `mingw-w64-libraries/winpthreads/src/rwlock.c` is
    inside) and the mingw-w64 runtime (its message "Mingw-w64 runtime failure:" is inside); the GCC
    runtime inside is from gcc 10.3.0. **Decisions:** numpy 2.5.5 accepted with all its parts. The
    GCC runtime (GPL family) accepted under the exception: numpy's licence file states the
    exception, and whether the build was an "eligible" compilation cannot be checked offline, so we
    rely on that statement. The `msvcp140` DLL (no licence text) accepted for local use; (verify)
    Microsoft's Visual C++ runtime is "distributable code" under the Visual Studio licence terms,
    which allow shipping it unchanged with a program, under conditions; the owner reads those terms
    by hand before any copy is given to anyone. T2.3 may reuse this decision only for a file with
    the same SHA-256 (the `pandas.libs` copy has it). The mingw-w64 parts (no licence text)
    accepted, marked (verify): winpthreads is under an MIT-style licence with some files under
    BSD-3-Clause, and the mingw-w64 runtime is mostly public domain with some files under ZPL-2.1
    (Zope Public License, not on the list above; permissive, keep the notice in copies, no use of
    the Zope names or marks); the owner reads both texts by hand before any copy is given to anyone.
  - **pillow 13.0.0** (`cp314-cp314-win_amd64`). Pulled in by streamlit. Declares `MIT-CMU`; one
    licence file (`pillow-13.0.0.dist-info/licenses/LICENSE`) and a CycloneDX SBOM
    (`pillow-13.0.0.dist-info/sboms/pillow-13.0.0.cdx.json`). The licence file covers Pillow
    (MIT-CMU) and 12 bundled libraries, compiled into the `PIL/*.pyd` modules (the wheel has no
    separate DLLs): brotli 1.2.0 (MIT); FreeType 2.14.3 (FTL or GPL-2.0-or-later, the choice is
    ours; its notes also name BDF and PCF drivers and the `fthash` files under an X11-like licence,
    a gzip module under Zlib, HarfBuzz code under Old MIT and public-domain MD5 code, without their
    texts); HarfBuzz 14.5.0 (Old MIT); Little CMS 2.19.1 (MIT); libavif 1.4.2 (BSD-2-Clause; its
    section also holds dav1d's BSD-2-Clause for one file, IJG for its `iccjpeg` code, BSD-2-Clause
    for a gdk-pixbuf plugin, BSD-3-Clause for libyuv, and Apache-2.0 for Android build scripts that
    are not in the wheel); libjpeg-turbo 3.2.0 (IJG and BSD-3-Clause, with parts under Zlib,
    libpng-2.0 and BSD-2-Clause that its notes say are covered by those two); libpng 1.6.58
    (libpng-2.0 and the older libpng licence); libwebp 1.6.0 (BSD-3-Clause); OpenJPEG 2.5.4
    (BSD-2-Clause, saying no patent rights are granted); libtiff 4.7.2 (libtiff licence, with the
    Berkeley licence for its LZW code); xz 5.8.4 (liblzma under 0BSD, whose text the file only
    names, read in numpy's `pythoncapi-compat/COPYING`; its notes name LGPL-2.1, GPL-2.0 and GPL-3.0
    only for command-line tools, scripts and build files, which are not in the wheel); zlib-ng 2.3.3
    (Zlib). The SBOM also lists, with no section in the licence file: raqm 0.11.0 (MIT) and
    fribidi-shim (MIT-CMU), both compiled into `_imagingft`; pythoncapi_compat (0BSD); pybind11
    (BSD-3-Clause, build-time only); and as optional: libimagequant 4.4.1 (GPL-3.0-or-later), **not
    in this wheel** (none of its functions are in `_imaging`, and no file of it is in `RECORD`);
    FriBiDi 1.0.17 (LGPL-2.1-or-later), **not in this wheel** (fribidi-shim looks for a FriBiDi
    library already on the computer at run time, and `RECORD` has none); libxcb (X11 licence), for
    macOS and Linux only, **not in this wheel**. The SBOM leaves out brotli, libpng and xz, which
    the licence file names. Found in the binaries and named in neither file: `PIL/_avif` contains
    the AV1 encoder libaom 3.14.1 (its name "AOMedia Project AV1 Encoder 3.14.1" is inside) and the
    AV1 decoder dav1d (its messages are inside). **Decisions:** pillow 13.0.0 accepted with all its
    parts. FreeType under the FTL, not the GPL-2.0 (a binary copy's documentation then credits the
    FreeType Team, and possibly for use, see "Credits for use" above). The parts without a licence
    text in the wheel accepted: raqm (MIT text known), fribidi-shim (Pillow's own MIT-CMU text),
    pythoncapi_compat (0BSD text in numpy's files), FreeType's BDF and PCF drivers and MD5 code; and
    libaom and dav1d, marked (verify): libaom is under BSD-2-Clause together with the AOMedia Patent
    License 1.0, a royalty-free patent licence that ends for anyone who brings a patent claim over
    AV1, and dav1d is under BSD-2-Clause; the owner reads both texts by hand before any copy is
    given to anyone, and the lawyer is asked about the patent licence before a public launch.
    libtiff's Berkeley advertising clause is recorded as a duty for copies (and possibly for use,
    see "Credits for use" above).
  - **regex 2026.12.10** (`cp314-cp314-win_amd64`; the planning note read 2026.11.19 before `.venv`
    was rebuilt). Pulled in by tiktoken, which langchain-openai (named in `pyproject.toml`) pulls
    in. Declares `Apache-2.0 AND CNRI-Python`; one licence file
    (`regex-2026.12.10.dist-info/licenses/LICENSE.txt`) with the Apache-2.0 text and a note that the
    work derives from the `re` module of CPython 2.6 and 3.1, copyright Secret Labs AB, under CNRI's
    Python 1.6 licence, whose text is not in the wheel. The source file `regex/_main.py` adds Secret
    Labs' notice that this engine may be redistributed under CNRI's Python 1.6 licence and, for any
    other use, asks the user to "please contact" Secret Labs AB (CPython's own `re` module carries
    the same notice, in `Lib/re/__init__.py` of Python 3.14.11). The CNRI text was read on
    2026-12-15 from the Python installation's own `LICENSE.txt` (Python 3.14.11, outside this
    folder; read by Claude at the owner's request, owner decision 2026-12-15): it is the "CNRI
    License Agreement for Python 1.6.1", which counts as the Python 1.6 licence regex names (owner
    decision 2026-12-15). *CNRI-Python*, in our words: a free, worldwide licence to use, copy,
    change and share; a copy or derived version keeps CNRI's licence agreement and copyright notice,
    or instead a short text that points to the agreement by its handle (1895.22/1013); whoever gives
    a derived work to others includes a short summary of the changes; CNRI's marks and trade name
    may not endorse or promote a product; no warranty and no liability; the licence ends by itself
    on a material breach, and copying, installing or using the software counts as accepting it; it
    is governed by US federal intellectual property law and, where that does not apply, by the law
    of Virginia without its conflict-of-law rules (with a special rule for derived works that
    include GPL code, which we do not have). The material-breach and acceptance clauses apply
    anyway; the notice and change-summary duties apply to copies. **Decisions:** regex 2026.12.10
    accepted with its parts (owner decision 2026-12-15, after the CNRI text was read and matched the
    summary first drafted from the model's knowledge); Secret Labs' notice is recorded, and the
    lawyer is asked about it before any copy is given to anyone.

  **Fonts inside Streamlit (owner decision 2026-11-25, T1.10):** the fonts shipped inside the
  Streamlit package, used as Streamlit ships them (Source Sans, Source Serif and Source Code, and
  the KaTeX fonts for formulas, under the SIL OFL 1.1; the Material Symbols icons under
  Apache-2.0), are accepted as part of that dependency. Any other font, including another OFL font, is still an owner
  decision first. (Licences from the model's knowledge; the owner checks the font projects'
  licence files by hand, since the Streamlit wheel ships no notice for them.)
- **6.5 Brand.** Before choosing a public app name, check DPMA and EUIPO for existing trademarks.

## 7. Consumer and business duties (owner, before public launch or income)
- **7.1 Impressum (§ 5 DDG)** and Datenschutzerklärung reachable from every page.
- **7.2 Terms of use** (18+, no guarantee of correctness, check official websites).
- **7.3 Never invent prices, opening hours or availability**; always tell parents to check the
  official website or bahn.de.
- **7.4** Business registration (Gewerbeanmeldung), tax advice (Steuerberater) and a check that the
  owner's residence status allows self-employment, before any income.

## 8. Current limitation: synthetic data only (owner decision 2026-11-19)
- The app uses the **school's OpenRouter account**. Its privacy settings (zero data retention,
  no providers that train on prompts) cannot be changed by the owner, and no DPA can be signed.
- Therefore, until the owner has an AI provider account of their own with a DPA: **only synthetic
  (made-up) data** in development, demos, evaluations and tests; **no real users and no public
  deployment**. User tests with real parents use made-up questions and no real family details.
- **Testers:** only adults (18+) who agreed beforehand (a short written note is enough) that they
  test an AI demo, use only made-up questions, and that their feedback may be kept for 90 days;
  no children take part, no screen or voice recordings, and testers' names are not stored with
  their feedback. Long-term memory (2.11) is shared by everyone on the test computer: press
  "Forget everything" before and after each tester, so no tester's preferences reach the next.

## Before a public deployment (checklist)
Remind the owner of this whole list whenever deployment comes up. Nothing here blocks the local
Capstone demo with synthetic data.

**AI provider (the biggest open point)**
- [ ] Own AI account instead of the school's OpenRouter account: OpenAI directly (online DPA; EU data
      residency project if eligible), OpenRouter Business/Enterprise, Azure OpenAI in the EU or
      Mistral. Sign the DPA, enable zero data retention, exclude providers that train on prompts.
- [ ] Replace the Qwen embedding model (providers possibly outside the EU, e.g. China/Singapore)
      and rebuild the Chroma index.
- [x] Provider, base URL, model names and embedding model switchable from `src/config.py` only
      (`AI_PROVIDER_NAME`, `AI_BASE_URL`, `EMBEDDING_BASE_URL`, `API_KEY_NAME`, model names).

**Legal texts and contracts**
- [ ] Impressum (name, address where legal papers can be served, email; § 5 DDG / § 18 MStV) and
      Datenschutzerklärung, linked from every screen and inside the PWA.
- [ ] Hosting DPA (e.g. Hetzner AVV) and servers pinned to Germany.
- [ ] Terms of use: 18+, no guarantee, check official websites.
- [ ] Development tools (owner decision 2026-12-15, T1.7): a development AI tool (Claude Code,
      run by Anthropic) receives whatever it reads, so real feedback, memory or other personal data
      stays off the development machines, or the tool is added to the processor register with a DPA
      first; the tool also sends what commands print and what is pasted into it, to a provider
      in the US, so the transfer needs its own basis (Art. 44 ff.: the EU-US Data Privacy
      Framework or SCCs), and a DPA may come only with a commercial plan; decide with the
      Datenschutzberater. The T1.7 block keeps Claude Code's file tools away from the stored
      data; the three reviewers' shell is held by an allowlist (T1.14), while the main
      session's and other agents' shell check stays a tripwire (2.9).
- [ ] Lawyer / Datenschutzberater: is the web app's reload marker in `sessionStorage` (3.2, written
      only when a code file fails to load) "strictly necessary" under § 25(2) TDDDG?
- [ ] Lawyer / Datenschutzberater: DPIA needed for activity variety (and § 38 BDSG)? Impressum
      without the home address? Consent withdrawal for shared feedback? Web Push services as
      processors? UK GDPR if UK parents are targeted?

**App features**
- [x] AI disclosure in the chat plus a machine-readable marker on answers (AI Act Art. 50).
- [ ] Health / personal-data keyword check on every free-text field: a basic version is done
      (chat, budget table, reject reason, edited values); before launch the Datenschutzberater
      re-checks the word lists and coverage, and the AI provider DPA with zero data retention
      (above) remains the real safeguard.
- [ ] Licence notices for what the app sends to browsers (6.4): a licences list on the About page
      for Streamlit's frontend, its fonts (SIL OFL 1.1) and the Material Symbols (Apache-2.0),
      since both licences ask for the licence text to go with copies (T1.10, legal-reviewer).
- [ ] Licence files with every copy (6.4, T2.2): a container image, a zip of `.venv`, an
      installer or a build on someone else's host keeps every wheel's `.dist-info/licenses/`
      folder, SBOM and notice files; its documentation carries the acknowledgements the licences
      ask for (the FreeType Team, the Independent JPEG Group, the University of California,
      Berkeley for libtiff's LZW code); and the texts the wheels do not ship (CNRI-Python,
      libaom with the AOMedia Patent License 1.0, dav1d, raqm, the X11-like licence of FreeType's
      BDF and PCF drivers, winpthreads and the mingw-w64 runtime in numpy's OpenBLAS DLL,
      Microsoft's C++ runtime terms) are added by the owner by hand.
- [ ] Read the licence files and bundled parts again for the wheels of the deployment platform
      (the records in 6.4 cover the Windows wheels checked; Linux wheels bundle other libraries),
      and run T2.3's listing there. Keep setuptools (it bundles an LGPL-3.0 part, 6.4) out of
      anything handed out, such as a Docker image, or decide it first.
- [ ] Lawyer: does offering the hosted app count as making the program available (§ 69c UrhG),
      so that the copy duties of 6.4 apply without handing out a copy? Are the FreeType and Berkeley
      credits owed for use as well as for copies (6.4), and where must they then appear in the
      app? Also: the AOMedia patent
      licence in pillow's AVIF module, and Secret Labs' notice in regex, which asks that any other
      use than redistribution under CNRI's licence "please contact" Secret Labs AB.
- [x] Invite codes (hashes and counters only) and per-code daily limits (T3.3; the owner creates
      the codes with `python -m scripts.invite_codes create` on the server).
- [ ] Invite codes before real users (T3.3, legal review): a maximum lifetime for codes, or
      expiry after a time without use (Art. 5(1)(e)); the legitimate interest and the right to
      object named in the Datenschutzerklärung (Art. 13(1)(d), 21(4)); whether erasure on request
      is enough for 2.8 (a parent can show their code to use their rights, Art. 11(2)). Today the
      owner keeps no list of who received which code, so the hashes are not linked to a person in
      the app's records (the way a code was handed over may still link it, Recital 26); a list
      would need its own register entry and a change to the About text.
- [ ] Web Push: own opt-in screen, minimal payload, subscriptions deleted after the trip date.
- [ ] Ticketmaster: family events only, drop 18+ events; privacy link in the footer.
- [ ] Overpass: own or another instance; caching. (Identifying User-Agent with the repository as
      contact: done, `config.HTTP_USER_AGENT`.)
- [ ] Transitous: request counter (coordinate above 720 `/plan` per day).
- [ ] Coordinates from OpenStreetMap, not Google; `place_id_checked_on` for Place IDs.
- [ ] Re-check `data/fares.json` prices and every knowledge base entry (closed places).
- [ ] Long-term memory (2.11): set `config.LONG_TERM_MEMORY_ENABLED = False` (the visitor check
      is only a second line; sharing the demo through a tunnel such as ngrok counts as a
      deployment), and set `server.allowedHosts` in `.streamlit/config.toml` to the
      real host names; or move the memory to the parent's device (or behind a login, per
      account) with a record of each consent, wording that does not say "on this computer" and its
      own text in the Datenschutzerklärung. Lawyer / Datenschutzberater: must switching off delete
      the data (Art. 7(3), 17(1)(b))? Does the personalised order need more than the 5.3 note
      (§ 5b UWG)?

**Before earning money** (in addition)
- [ ] Replace Transitous, the free Open-Meteo API and the public Overpass server; turn off
      Ticketmaster or join its affiliate programme (no revenue from the API otherwise).
- [ ] Business registration, Steuerberater, residence-status check.
- [ ] Affiliate labels, commission-blind ranking, each programme's terms read.
- [ ] Subscriptions: Stripe Checkout, order and cancellation buttons, withdrawal notice, terms by
      a lawyer.

---

## Register: data sources

The terms, limits and attribution rules of each outside service, with the dates they were read, are in `docs/THIRD_PARTY_TERMS.md`.

| Source | Used for | Licence / terms | Commercial use | Notes |
|---|---|---|---|---|
| Own knowledge base | Places | Project's own text | Yes | No copied text or images |
| `data/fares.json` | Ticket rules and prices | Facts copied by hand from bahn.de, notes in the project's own words | Yes (facts) | Keep `source_url` and `checked_on`; owner re-checks prices before each release |
| OpenStreetMap (Overpass, overpass-api.de) | Nearby places | ODbL, attribution; Overpass usage policy (fair use, no heavy load) | Yes (data); the public server is for light use only | Queried live, not stored; identifying User-Agent with the repository as contact; attribution shown under answers by the app |
| Open-Meteo | Weather, geocoding | CC BY 4.0, attribution | **No on the free API** | Paid plan, or DWD / Bright Sky, before income; attribution shown under answers by the app |
| Ticketmaster Discovery API | Family events | Ticketmaster Discovery API terms (attribution, no caching beyond the terms, privacy link) | Check terms; revenue only through its affiliate programme | Optional key, read only through `config.get_secret()`; family events only; attribution shown under answers by the app |
| Google Maps URLs, Place IDs | Directions, transit | Public URL scheme, no key | Yes | Place IDs may be stored |
| Transitous | Train journeys (current code) | Free for open-source, non-commercial projects only | No | Owner decision 2026-11-19: the repository stays public while Transitous is used. Since 2026-12-15 the code runs from the public repository https://github.com/NMH1988/kids-events-finder-v2 (MIT, a continuation of the Capstone repository https://github.com/NMH1988/kids-events-finder, which is also public and still holds code that calls Transitous; Q2 in `docs/TARGET_ARCHITECTURE.md`); the condition applies to both. **Must be switched off before the repository goes private or the app earns money.** Visible link to https://transitous.org/sources/ (About page); its sources' conditions apply (OSM attribution); coordinate with Transitous above 720 `/plan` requests per day; the service may stop at any time, so DELFI + MOTIS is the fallback. The feeds behind German journeys and their credit: the table below (T5.3) |
| DELFI GTFS (planned) | Timetables | CC BY 4.0 | Yes | Self-hosted MOTIS |
| gtfs.de realtime (planned) | Live delays | CC BY-SA 4.0 | Yes, share-alike on derived data | No warranty of completeness |

### Feeds behind Transitous journeys in Germany (T5.3)

Read on https://transitous.org/sources/ on 2026-12-15: the Germany section (86 feeds) and the
"European Union" section (4 feeds) in full; the other national sections were not read (one of
them, Czechia's CZPTT feed under CC0 1.0, lists DB and ÖBB trains). The planner's ride data does
carry hints of its source (the MOTIS OpenAPI file, tag v2.11.4, read on 2026-12-15 at the owner's
request: a ride's `source` is the file name and line its trip comes from, and it has agency
fields; there is no feed id), but the app reads none of them, so each decision below covers every
Transitous journey the app shows, in the trip plan box and in the model's answer. The app asks only
for the modes in `config.REGIONAL_TRANSIT_MODES` (regional rail, S-Bahn, subway, tram, bus, ferry);
in MOTIS, `BUS` means short-distance buses only, long-distance coaches are `COACH` and night trains
`NIGHT_RAIL`, which the app does not ask for, so feeds of those modes appear only if they code a
ride otherwise (not verified). Credit:
`TRANSITOUS_CREDIT` (`src/tools/external.py`) under every train answer and on the About page names
the feeds that ask for credit with their licences and links to the sources page, which lists every
feed with its licence and source (CC BY 4.0 s. 3(a)(2): a link to a page with the required details
may be enough).

| Feed (publisher) | Kind | Licence on the sources page | Commercial use | Decision and notes |
|---|---|---|---|---|
| DELFI (DELFI e.V., Germany-wide) | Timetables; live feeds from three hosts, each under its own conditions | CC BY 4.0 (timetables); the live feeds' conditions were not read | Yes (timetables); live feeds unclear | Credited by name with the licence. The owner reads the live feeds' conditions by hand (owner decision 2026-12-15) |
| VBB (Berlin-Brandenburg) | Timetables and live data | CC BY 4.0 | Yes | Credited by name with the licence |
| VBN (Bremen-Lower Saxony) | Timetables and live data | CC BY-SA 4.0 | Yes, share-alike on adaptations | Shown with its credit for the local demo (owner decision 2026-12-15); for a lawyer before a public deployment: does showing single journeys computed from it trigger share-alike (T5.3 Notes) |
| KVV (Karlsruhe) | Timetables and live data | CC0 1.0 | Yes | No credit required |
| Sommerbergbahn Bad Wildbad (community feed) | Timetables | CC0 1.0 | Yes | No credit required |
| AVV Aachen | Timetables | Not named on the page (its own licence readme) | Unclear | Shown (owner decision 2026-12-15, as the app cannot tell feeds apart); the owner reads the readme by hand |
| Ferry Marc Freiwald (community feed) | Timetables | Not named on the page (a licence file on GitHub) | Unclear | As AVV Aachen |
| Amarillo BW (MobiData BW, ride sharing) | Timetables and live data | Not stated | Unclear | Not a requested mode, probably not used; owner reads by hand |
| Bike, scooter and car sharing feeds (78, from MobiData BW, nextbike, Dott, Lime, Donkey, Zeus, Esel) | Sharing data | Not stated | Unclear | The app requests no rental modes, so probably not used; owner reads by hand |
| European Sleeper (EU) | Timetables and live data | ODbL 1.0 | Yes, share-alike on derived databases | Night trains (`NIGHT_RAIL`, not a requested mode). Shown like VBN for the local demo, relying on the link to the sources page (owner decision 2026-12-15); before a public deployment, an ODbL notice that names this database (ODbL s. 4.3) |
| FlixBus and FlixTrain (EU) | Timetables and live data | Not stated (conditions on transport.data.gouv.fr) | Unclear | German FlixTrain trains also come inside the DELFI feed (listed there as an operator), under its CC BY 4.0; its coaches are `COACH` in MOTIS, which the app does not ask for, unless a feed codes them as `BUS` (not verified); owner reads by hand |
| BlaBlaCar Bus (EU) | Timetables | Not stated (conditions on transport.data.gouv.fr) | Unclear | Long-distance coaches (`COACH`, not requested) unless coded as `BUS` (not verified); owner reads by hand |
| Optima Tours (EU, community feed) | Timetables | CC0 1.0 | Yes | No credit required |

No feed on the page says "non-commercial". Transitous itself stays free only for open-source,
non-commercial use (row above), so the commercial-use answers matter only after Transitous is
replaced.

## Register: processing

| Data | Purpose | Legal basis | Where | Retention |
|---|---|---|---|---|
| Chat message, country and city, children's age groups | Answer the question | Contract (Art. 6(1)(b)) | Server memory, OpenRouter → model provider | Deleted on new conversation or after 2 h idle |
| Trip settings: budget, number of adults, Deutschlandticket holders; ticket comparison results; budget items (labels, amounts, notes typed by the parent) | Plan a budget day trip | Contract (Art. 6(1)(b)) | Server memory, OpenRouter → model provider | As above |
| Approval panel: the reason the parent types when rejecting a step, and the tool values the parent edits (town names, country, place type, dates, departure time in the form; any argument in the JSON editor for other tools; budget items) | Run, change or skip the planned tool calls | Contract (Art. 6(1)(b)) | Server memory, OpenRouter → model provider (the reject reason and the edited values become part of the conversation the model reads); edited values for a live tool also go to that tool's services, as in the rows below | As above |
| Start and destination town names → coordinates, date, time | Train journeys | Contract (Art. 6(1)(b)) | Open-Meteo geocoder, Transitous | Not stored by the app |
| Town or city name, country, place category | Nearby places | Contract (Art. 6(1)(b)) | Open-Meteo geocoder, Overpass (OpenStreetMap) | Not stored by the app; the service sees the server's IP address and User-Agent, not the parent's |
| Town or city name, country, dates | Family events | Contract (Art. 6(1)(b)) | Open-Meteo geocoder, then Ticketmaster (US) with the geocoder's town name | Not stored by the app; only with the optional key |
| Town or city name, country, dates | Weather forecast | Contract (Art. 6(1)(b)) | Open-Meteo geocoder and forecast | Not stored by the app |
| Feedback rating and technical facts (model, country, tools, grounding); question, answer and comment plus a random browser-session id only when the parent ticks "share" | Evaluation | Rating: legitimate interest (Art. 6(1)(f)); shared text: consent (Art. 6(1)(a)), withdrawable with the "Delete the questions and answers I shared" button while the page is open | Local file on the server | 90 days, then deleted automatically by the background cleaner (no records from before the consent tick existed; checked 2026-11-20) |
| Long-term memory: liked or avoided place categories and indoor/outdoor (fixed choices only), each with the date it was saved (T5.11) | Tailor suggestions in later conversations | Consent (Art. 6(1)(a)): the sidebar switch, off by default; withdrawn by switching off and "Forget everything" | Local file on the computer that runs the app (`data/memory/`, gitignored); with each question while the switch is on: OpenRouter → model provider | 30 days after it was last saved, or at once with "Forget everything" |
| Activity history (themes, dates) | Variety nudges | Consent; stays on the device | Phone only | Until the parent deletes it |
| Push subscription (planned) | Trip notifications | Consent | Server | Until the trip date |
| Invite code as a SHA-256 hash (never the code), its creation day, and the last day it was used with that day's number of model steps; each browser session's code hash and own step count for the day (T3.3) | Access control, cost limits | Legitimate interest (Art. 6(1)(f)): protecting the service and its AI budget from misuse | Local file on the server (`data/invites/`, gitignored); the session's count in server memory | The code's record while the code is active, deleted when the owner revokes it; only the count of the last day of use is kept (replaced on the code's next use on a later day); the session's hash and count end with the session |

## Register: processors and affiliate programmes

OpenRouter's and the model providers' terms (red-teaming, data use) are summarised in `docs/THIRD_PARTY_TERMS.md`.

| Name | Role | Location | DPA / terms checked |
|---|---|---|---|
| OpenRouter (+ model providers, incl. the embedding model's providers). Models: `openai/gpt-5-mini`, `openai/gpt-5-nano`, `openai/gpt-5` (OpenAI terms via OpenRouter); embeddings `qwen/qwen3-embedding-8b` (Apache-2.0 per the model card, checked 2026-11-20; providers possibly in China / Singapore). OpenAI's usage policies and OpenRouter's terms checked 2026-11-24 (`docs/THIRD_PARTY_TERMS.md`); embedding seen served by DeepInfra on 2026-11-24 (location not checked); the hosting providers' terms: not yet checked (owner, before launch) | AI model access | US / other countries; EU routing only on Business/Enterprise plans | **Not possible today:** the project uses the school's OpenRouter account, so the owner cannot sign a DPA or set zero data retention / no-training providers. Allowed only with synthetic data (see "Before a public deployment") |
| Hosting provider (to be chosen, EU) | Server | EU | To do before launch |
| Affiliate programmes | — | — | None active |
