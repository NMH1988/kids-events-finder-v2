# Design system: "Sunny Day"

**Status:** written 2026-12-15; the owner accepted D3-D5 that day (with all of D1-D10) and
added section 4.1 (phone, tablet and desktop) on 2026-12-29; nothing is built. Companion to
[`TARGET_ARCHITECTURE.md`](TARGET_ARCHITECTURE.md) (section 4 for the research, section 13 for
the owner's decisions D3-D5).

**The idea in one line:** the joy of a good day out (sun, balloons, a train window, a meadow) in a
tool that parents trust. Warm and lively for adults, never a game for children.

## 1. Rules the design keeps

- **For parents (1.1, 5.4).** Every word addresses the parent. No mascot that talks to children,
  no characters with faces as the app's voice, no child photos (1.2, 6.1).
- **No pressure (4.2).** No streaks, points, badges for use, countdowns, "only 2 left", nagging
  notifications or confirm-shaming. Approve, "Run with my edits" and Reject weigh the same.
- **Colour is never the only signal.** Every badge and box has words; every icon that carries
  meaning has a text label.
- **Nothing from another host (3.4).** Fonts, icons, illustrations and animation files ship with
  the app; the CSP blocks anything else.
- **Original.** No other app's look, colours, icons, illustrations or wording (6.1, the owner's
  rule of 2026-11-25). Illustrations are made for the project or openly licensed with attribution.
- **WCAG 2.2 AA.** Text at least 4.5:1, large text and interface parts at least 3:1, touch targets
  at least 44 × 44 px, visible focus, full keyboard use, `prefers-reduced-motion` honoured.

## 2. Colour

### 2.1 Meanings (kept from the approved spec of 2026-11-26)

| Colour | Name here | Means |
|---|---|---|
| Blue | Sky | data goes to an outside service; journeys; neutral information |
| Green | Meadow | money that fits; done |
| Violet | Grape | the AI and what the AI model reads; the children's age groups |
| Orange | Tangerine | the day trip |
| Yellow | Sunshine | waiting or still unknown |
| Gray | Pebble | secondary facts |
| Coral | Balloon | the app's own accent: primary actions, focus ring, selected tab |

Red is not used for states (no alarm colours); errors use Pebble with an icon and words.

### 2.2 Light theme (contrast by the WCAG 2.2 formula, computed 2026-12-15)

| Token | Value | Lowest contrast and where |
|---|---|---|
| `--bg` page | `#FFFBF5` (warm cream) | |
| `--surface` cards | `#FFFFFF` | |
| `--sunken` wells, chips | `#FFF3E4` | |
| `--text` | `#1F1B2E` | 15.30 on sunken |
| `--text-muted` | `#575170` | 6.82 on sunken |
| `--accent` Balloon | `#C43D2B` | 4.74 on sunken; white text on it 5.19 |
| `--link` | `#1D63A8` | 5.64 on sunken |
| `--border` | `#8A8499` | 3.49 on page (3:1 needed) |
| Sky text / background | `#1D63A8` / `#E4F1FF` | 5.39 |
| Meadow | `#1E7346` / `#E1F5E9` | 5.13 |
| Grape | `#6B45BF` / `#F0E9FF` | 5.51 |
| Tangerine | `#AD4E0A` / `#FFEBD9` | 4.69 |
| Sunshine | `#735400` / `#FFF2C2` | 6.25 |
| Pebble | `#4E4A5E` / `#EEECF2` | 7.27 |

### 2.3 Dark theme ("Evening")

| Token | Value | Lowest contrast and where |
|---|---|---|
| `--bg` | `#16131F` (deep plum night) | |
| `--surface` | `#201C2C` | |
| `--sunken` | `#120F19` | |
| `--text` | `#F7F4FB` | 15.26 on surface |
| `--text-muted` | `#BDB6CC` | 8.49 on surface |
| `--accent` | `#FF8A75` | 7.24 on surface; dark text `#16131F` on it 7.97 |
| `--link` | `#8EC2FF` | 8.95 on surface |
| `--border` | `#7E778F` | 3.89 on surface |
| Sky | `#8EC2FF` / `#16283F` | 8.03 |
| Meadow | `#7FD8A4` / `#123222` | 8.15 |
| Grape | `#C6ADFF` / `#2A2142` | 7.76 |
| Tangerine | `#FFB173` / `#3A2414` | 8.17 |
| Sunshine | `#F5D46B` / `#34290B` | 9.89 |
| Pebble | `#C9C3D6` / `#2B2738` | 8.46 |

### 2.4 Decoration colours (fills and illustrations only, never text on the page)

`#FFC93C` sun, `#FF6B57` balloon, `#4FB3FF` sky, `#5ED39A` meadow, `#9B7BFF` grape. Dark text
`#1F1B2E` on each of them is at least 5.32:1, so a filled chip may carry text.

Category tiles use one decoration colour each, always with an emoji or icon and a word:
🏛️ Museums (grape) · 🛝 Playgrounds (sun) · 🦁 Animals (meadow) · 🏊 Water (sky) · 🎭 Shows
(balloon) · 🚆 Day trips (tangerine) · ☔ Indoor (pebble).

## 3. Typography

- **Headings:** Nunito (rounded terminals), weights 700 and 800. **Body and interface:** Inter,
  weights 400, 500, 600. Both SIL OFL 1.1, self-hosted from `@fontsource`, Latin + Latin
  Extended + Vietnamese subsets **[verify]**; an owner decision under 6.4 (D5).
- Scale (mobile / desktop): display 32/44, h1 26/34, h2 21/26, h3 18/20, body 16/16, small 14/14.
  Line height 1.5 for body, 1.2 for headings. Large figures (times, prices, temperatures) use
  Inter with tabular numbers.
- Words: short, warm, concrete. "3 sunny ideas near Leipzig" rather than "Results". No
  exclamation marks in warnings; no jokes about safety, money or children.

## 4. Shape, space and depth

- **Radius:** 10 px controls, 16 px cards, 24 px sheets and dialogs, full pills for chips and
  badges. No sharp corners anywhere.
- **Space:** a 4 px grid; 16 px page padding on phones, 24 px on desktop; cards 16-20 px inside.
- **Depth:** soft, warm shadows (`0 1px 2px rgb(31 27 46 / 6%), 0 6px 16px rgb(31 27 46 / 8%)`);
  a pressed card sinks 2 px and loses its shadow. Dark theme uses lighter surfaces instead of
  shadows.
- **Illustration style:** flat shapes with rounded joins, two to four decoration colours each, a
  thin `--text` outline optional; subjects are places and things (balloon, sun, cloud, tree,
  train, ticket, map pin, museum, slide), never children's faces.

### 4.1 Phone, tablet and desktop (owner decision 2026-12-29)

One web app serves all three. The layout follows the **width of the window** in CSS pixels, never
the device's name or User-Agent, so a tablet in split view gets the phone layout.

| Layout | Window width | Navigation | Place cards | Filters | Ask |
|---|---|---|---|---|---|
| **Phone** | under 768 px | Bottom tab bar | 1 column | In a sheet | Chat only; the trip plan follows in the chat |
| **Tablet** | 768-1023 px | Narrow side rail | 2 columns | Set in the ticket that builds the screen | Chat only, as on the phone |
| **Desktop**, also a tablet held sideways | from 1024 px | Side rail | 3 columns | Set in the ticket that builds the screen | The chat and the trip plan may stand side by side |

The filters on the tablet and the desktop are Q4 of T6.4. A phone held sideways can be wide enough
for the tablet layout but is only about 390 px high, so the rail and the first card must fit there
too (added after review round 1 of PR #42; the owner confirms it with T6.4).

Two rules for every screen:

1. **Everything works by touch.** Nothing appears only on hover: a hover effect may decorate, but
   never holds information or an action. Turning the device loses nothing the parent typed or chose,
   and no screen is locked to one orientation (WCAG 2.2, 1.3.4).
2. **Every new screen is tested at all three sizes**, the tablet both upright and sideways
   (`TARGET_ARCHITECTURE.md` section 9).

## 5. Motion

### 5.1 Principles
1. **Every motion has a reason:** something appeared, moved, changed state or finished.
2. **Fast for controls, a little slower for delight.** Never block reading or input.
3. **Physical, not mechanical.** Springs for things the parent touches; easing for things that
   appear.
4. **Animate `transform` and `opacity` only**; no layout thrash, 60 fps on a mid-range phone.
5. **Reduced motion is a first-class mode:** with `prefers-reduced-motion: reduce`, movement
   becomes a short fade, loops stop, the celebration does not play.
6. **No flashing** more than three times a second (WCAG 2.3.1); no autoplaying sound.

### 5.2 Tokens

| Token | Value | Use |
|---|---|---|
| `duration.instant` | 120 ms | press, toggle, checkbox |
| `duration.quick` | 200 ms | chips, badges, tooltips |
| `duration.base` | 320 ms | cards entering, sheets |
| `duration.gentle` | 500 ms | page transitions, the trip timeline drawing |
| `ease.out` | `cubic-bezier(0.22, 1, 0.36, 1)` | things appearing |
| `ease.inOut` | `cubic-bezier(0.65, 0, 0.35, 1)` | things moving between places |
| `spring.press` | stiffness 500, damping 30 | buttons and cards under the finger |
| `spring.bouncy` | stiffness 260, damping 14 | chips selected, the budget meter settling |
| `stagger.list` | 40 ms, at most 8 items | result cards |

### 5.3 Signature interactions

| Moment | What happens | Reduced motion |
|---|---|---|
| **The agent is working** | A small illustrated hot-air balloon drifts along a dotted path across the top of the chat; each progress label ("Checking the weather in Leipzig") pops in as a chip under it and ticks when done (Rive animation driven by the stream's progress events) | Static balloon, chips fade in |
| **A step needs approval** | The approval card slides up from below with a soft spring; the Sky badge "Sends data to an outside service" shows the service icons, which nod once; the chat box below dims with the text "Answer the steps above first" | Card fades in |
| **Buttons** | Scale to 0.97 on press with `spring.press`; the three approval buttons share one style (4.2) | Colour change only |
| **Answer cards** | Stagger in from 8 px below; on hover (desktop) lift 2 px; "Directions" nudges its arrow 2 px to the right on hover | Fade in together |
| **Category chips** | Selected chip pops (`spring.bouncy`) and its emoji does a small hop; the results reflow with layout animation | Instant switch |
| **Trip plan** | The journey line draws from departure to arrival; times count up into place; the budget meter fills with `spring.bouncy`; "Within budget" shows a small burst of five shapes once (D4) | Everything appears at its end state |
| **Weather card** | Sun rays turn slowly, rain drops fall for two seconds, then rest | Static icon |
| **Empty and error states** | Illustrated scenes (a balloon caught in a tree for "No results nearby", a parked train for "Train data is not available") with one clear next action | Static illustration |
| **Page changes** | Native View Transitions: the tapped place card grows into the place page **[verify browser support]** | Cross-fade |
| **Pull to refresh (phone)** | The balloon inflates as the parent pulls, floats up on release | Spinner |

## 6. Components (built on shadcn/ui + Base UI, restyled with these tokens)

Button (primary Balloon, secondary outline, quiet), Chip (filter, category), Badge (one per colour
meaning, always with words), Card (place, event, journey, weather, ticket, budget), Approval card
(step title, services, editable fields, reason, three equal buttons), Settings line, Bottom tab bar
/ side rail, Sheet (filters, family settings), Dialog (only for "Forget everything" and "New
conversation" confirmations), Toast (saved, shared, deleted; never for marketing), Skeleton
(shimmer off under reduced motion), Empty state, AI badge with the hidden marker.

Each component gets: its states (default, hover, pressed, focus, disabled, loading), its light and
dark tokens, its motion, its accessible name and keyboard behaviour, and a Playwright screenshot
and axe check (`TARGET_ARCHITECTURE.md` section 9).

## 7. Decisions and open points

Accepted by the owner on 2026-12-15:
- D3: the level of playfulness and the "no mascot" line, as written in section 1.
- D4: the small celebration on "Within budget", once per plan, off under reduced motion.
- D5: Nunito and Inter, self-hosted (subsets and licence files checked in the ticket that adds them).

Still open:
- Who draws the illustrations and Rive animations: the owner, a commissioned illustrator with a
  written grant of exclusive usage rights covering editing, every medium (web, PWA, native app)
  and sublicensing, the contract checked by a lawyer (copyright itself cannot be transferred
  under § 29 UrhG, only usage rights granted, § 31), or openly licensed sets with attribution;
  recorded under 6.1 and 6.4. Rive's terms on exported files are read by hand first, and its
  runtime's WASM file is self-hosted (3.4).
- Q4 in `TARGET_ARCHITECTURE.md`: the coral accent stays for actions and focus only, never for
  states or warnings, unless the owner prefers a shift towards orange.
