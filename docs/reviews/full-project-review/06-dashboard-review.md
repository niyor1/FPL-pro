# 06 · Dashboard review

[Index](README.md) · [Wireframes and design system](07-dashboard-wireframes.md) · [Prototypes](prototypes/index.html)

**Method.** Two isolated instances were launched from a clone: demo on `:8791` and the real live GW17 capture on `:8792`. They were rendered in Microsoft Edge (Chromium) via Playwright at 1920×1080, 1366×768, 820×1180 and 390×844. Whole-squad and manual flows plus a free-text follow-up were exercised. Selected screenshots are in [screenshots/](screenshots/). Findings marked **[V]** come from the rendered UI and **[S]** from source inspection.

| | |
|---|---|
| ![desktop](screenshots/real-desktop-1920-above-fold.png) | ![mobile](screenshots/real-mobile-390-above-fold.png) |

## 1. Overall verdict

The visual layer is **better than typical hobby projects**: a coherent dark-teal/lime palette, tabular numerals, good type scale, no horizontal overflow at any viewport, and a sensible hero card. The **information architecture is the problem**. The screen answers "what does the solver output?" rather than "what should I do before Friday's deadline, and how sure is it?". Specific failures:

1. **[V] The headline and the hero number disagree in scope.** "Make 1 transfer" sits above **"+51.64 Net points vs hold"**, which is the 4-week total across *four* planned transfers, three of them in future weeks the user is not committing to. On the real GW17 sample, 51.6 points is an implausible number (the closed-loop replay realised +1.8 pts/week vs hold; see [04](04-optimisation-review.md)). It is the single most misleading element on the page.
2. **[V] Two contradictory recommendations on one screen in manual mode.** The hero says "Dominguez → Slater, +10.59 this move vs hold". Further down, "Whole squad vs hold" says "Sell Zubimendi, buy Gomez (+28.56)". The user is not told which to follow ([screenshot](screenshots/real-laptop-1366-manual-full.png)).
3. **[V] The week plan is a list of text blocks.** There is no per-transfer gain, no reason, no confidence, and the captain is hidden inside a collapsed `<details>`. "Free transfers 5 → 5" every week reads as a bug to a manager (it is correct only because the limit is 1 and +1 accrues).
4. **[V] On mobile, the inputs are at the bottom.** The squad editor, bank, FT, horizon and the primary button are below ~3,600 px of results ([screenshot](screenshots/real-mobile-390-full.png)). Any change requires scrolling past everything.
5. **[V/S] Slow with no feedback.** The default request (4 GW, limit 1) takes **6.8 s median** uncontended, and **34 s** for 8 GW (D8). Under load, first paint of a plan took 20–28 s. The UI shows a one-line status, with no progress, no cancel and no cached result. Any keystroke in the form hides all results (`app.js:950-955`).
6. **[V] Squad editing is 15 native `<select>`s** with the whole position pool alphabetically: **3,039 `<option>` elements** on real data, no search, no filtering by price or club, and two indistinguishable "Gomez" entries except by `#id`. "Edit squad" only focuses the bank field (`app.js:903`).
7. **[V] Research artefacts in the product.** "Local evaluation results" (LLM adapter scores) is shown to every user (`web/run.py:150-157`), along with a 4-line methodology footer.
8. **[V] Fake conversation.** "Ask about this recommendation" is a regex intent matcher (`app.js:340-524`). "Is Salah a good captain?" returned the help text. Presenting a text box that cannot answer free text damages trust more than having no box.
9. **[V] Staleness is invisible.** The live capture was 138 h before the deadline. The header shows "GW 17 · Deadline 26/12/2026, 11:00:00" (seconds included) and nothing warns that injury news may be stale.
10. **[V] The pitch shows names only.** There are no projected points, fixtures (only in a `title` tooltip, which is inaccessible on touch), bench order or vice-captain. Incoming players are marked by colour only (lime fill), which fails WCAG 1.4.1.

## 2. Visual design critique

| Aspect | Observation | Recommendation |
|---|---|---|
| Palette | 6 CSS variables plus ~16 hard-coded hex values (`style.css`), coherent teal/lime | Formalise as tokens (see [07](07-dashboard-wireframes.md#design-system)); add semantic colours for gain/loss/risk |
| Typography | System UI, H1 clamp 30–44 px, 11 px uppercase labels | Good; raise micro-labels to 12 px; add a numeric display style for KPIs |
| Spacing | Card padding 24, gaps 18–22, consistent | Fine; adopt a 4-px scale |
| Hierarchy | The hero is strong; everything below has equal weight | Make the timeline the second-level hero; demote history and research |
| Density | Low on desktop: a 1920 viewport shows one recommendation and 4 inputs | A 3-column desktop layout: squad pitch, plan timeline, detail |
| Tables | Shortlist table is clear, with tabular numbers | Add sort, sticky header and a mini fixture strip per row |
| Charts | `<meter>` bars inside table cells for fixtures | Replace with a fixture heatmap and an xP-by-week sparkline |
| Icons | One arrow glyph | Minimal icon set for transfer in/out, captain, chip, injury |
| Accessibility | Labels present on inputs; 8 controls under 32 px tall; colour-only state on the pitch; tooltip-only fixtures | 44 px touch targets; text or icon alongside colour; visible fixture text |
| Responsiveness | No overflow; stacks to one column | On mobile, put the controls first (sticky action bar) and collapse results into tabs |

## 3. User-journey audit

| Step | Today | Friction | Fix |
|---|---|---|---|
| 1. Open | Sample squad auto-plans (6.8 s on real data) | Waits on a squad that is not the user's | Open on an empty state with "Import your team" and a demo link |
| 2. Import team | `<details>` "Import a public FPL team", last GW picks | Hidden behind a disclosure; selling prices set to market; FT blank | Make it the primary CTA; derive selling prices from public transfer history; infer FT from the transfer history |
| 3. Review squad | Native selects | No points, fixtures or status in the editor | Pitch view with status chips and xP |
| 4. Selling prices / funds | Manual £m inputs ×15 | Error-prone, tedious | Auto-derive; edit only on exception |
| 5. Horizon | Number input 1–8 | No guidance; 8 → 34 s | Segmented 1/3/5/8, default 5 with decay |
| 6. Transfer limit | Number input 1–5 "per week" | Conflates the FT budget with a hits policy | Replace with "Hits: never / if worth ≥ X" and an FT-value preference |
| 7. Generate | Button at the bottom of the form (on mobile, at the page bottom) | Hidden on mobile; slow | Sticky action bar; progressive results |
| 8. Weekly transfers | Text list | No why, no gain per move | Timeline cards with in/out avatars, gain, confidence |
| 9. Compare strategies | Only "moves now vs wait one week" totals, as text | No real alternatives | Scenario tabs: Recommended, Roll FT, Aggressive (-4), Chip |
| 10. Projected points | Totals tile "121.67 → 173.31" | False precision (2 dp) and no uncertainty | Round to 0.5 and show a band |
| 11. Captaincy | Inside collapsed details | Key weekly decision hidden | Captain/vice card per GW with top-3 alternatives |
| 12. Follow-ups | Regex box | Cannot answer free text | Remove until a tool-calling assistant exists |
| 13. Save / revisit | Text-only "recent comparisons" in localStorage | Not reloadable | Saved plans with the snapshot hash, reload, diff |

**Can a new user understand it without documentation?** Partly. The hero is understandable, but the scope mismatch (1 transfer vs 4-week, 4-transfer gain), "Transfer limit", "Optimise whole squad vs Replace one player" and the conflicting manual-mode recommendations all require reading `docs/planner.md`.

## 4. Transfer-planning communication checklist

| Must communicate | Present? | Where / gap |
|---|---|---|
| Who to sell / buy | ✔ | Hero + week list |
| When | ✔ | Week list |
| **Why** | ✘ | No per-move reason; one generic sentence |
| When to hold | ◐ | Only if no positive move; never "roll the FT" |
| Expected gain per move | ✘ | Only whole-window total |
| Gain after hits | ◐ | Totals only |
| Remaining bank | ✔ | Per week |
| Remaining FTs | ✔ (confusingly) | "5 → 5" |
| Future flexibility | ✘ | No FT value, no team value |
| Injury concerns | ✔ | Availability banner |
| Captain & vice | ◐ / ✘ | Captain hidden; no vice |
| Alternatives | ✘ | None in auto mode |
| Confidence / uncertainty | ✘ | None |

## 5. Feature assessment (value to a manager's decision, not commonness)

| Feature | Exists? | Value | Verdict |
|---|---|---|---|
| Deadline overview ("this week: do X, captain Y, confidence Z") | Partial (hero) | **Very high** | Build as the default view |
| Interactive pitch with xP and fixtures | Partial (names only) | High | Improve |
| Transfer timeline with per-move gain and reason | Partial (text) | **Very high** | Redesign |
| Scenario comparison (roll FT / hit / chip) | Minimal | **High** | Build |
| Captaincy comparison (top 3 with P(haul)) | No | High | Build after the distributional forecast |
| Player search, filter and compare | No (selects only) | High | Build (replaces the select editor) |
| Fixture difficulty heatmap (team-strength based) | No | Medium–High | Build |
| Expected minutes visualisation | Partial (hidden table) | Medium | Surface as a P(start) chip |
| Injury and suspension alerts | ✔ | High | Keep; add "news age" |
| Data freshness indicator | ✘ | High (trust) | Build: "captured 5d 18h before deadline, refresh" |
| Confidence intervals / risk | ✘ | Medium–High | After calibration (03) |
| Chip planning calendar | Partial (one chip, user-chosen week) | Medium | After the joint MILP chip search |
| Saved plans | Weak | Medium | Build |
| Manager preferences (risk, FT value, locks/bans) | ✘ | High for experienced users | Build as solver parameters |
| Ownership / differentials / EO, rank tracking | ✘ | Medium (experienced users) | Later; needs EO data |
| Drag-and-drop squad editing | ✘ | Low–Medium | Use search-to-replace instead; drag is poor on mobile |
| Price-change scenarios | Flat stress | Low | Keep minimal |
| Historical team performance | ✘ | Low | Skip |
| Conversational assistant | Fake | Medium (if real) | Remove now; add later as a tool-calling assistant (05) |

## 6. Ideal design, independent of the current one

A manager opens the app 1–3 times between deadlines with one question: *"What should I do this week, and what am I giving up?"* The ideal application:

1. **Knows my team** (one-time team ID; derives selling prices, bank, FTs and chips).
2. **Leads with a decision card:** "Roll your free transfer" or "Salah → Palmer (+2.1 xP over 5 GW, 64% chance it beats holding)", with captain and vice, data freshness and a deadline countdown.
3. **Shows the plan as a timeline** of 5–6 gameweeks, with each card showing moves, FT state, chip and captain, and expandable to the pitch.
4. **Offers 3 alternatives** with honest deltas (roll / aggressive / chip).
5. **Lets me constrain** (lock, ban, no hits, chip week) in plain language or with toggles, and re-plans in under 1 s.
6. **Explains with evidence:** fixtures, minutes probability, xG share and the team-strength λ behind each number.
7. **Remembers** my plans and shows what changed since my last visit ("Palmer flagged 75%").

The current app does (2) partially and (3) as text, and does none of (1), (4), (5), (7) well.

## 7. Three concepts

Full wireframes, component trees and interaction specs are in [07](07-dashboard-wireframes.md). Interactive prototypes with fictional data: [prototypes/](prototypes/index.html).

| | A · Minimal "Deadline card" | B · Analyst workstation | C · Progressive (recommended) |
|---|---|---|---|
| Audience | Casual | Experienced / data-heavy | Both |
| Primary journey | Import → read card → done | Filter → compare → constrain → solve → scenario diff | Card → expand timeline → advanced drawer |
| Above the fold | Decision, captain, confidence, freshness | Projections grid + solver panel | Decision card + 5-GW timeline strip |
| Strength | Fastest to value; mobile-first | Power, density | Serves both without mode switches |
| Weakness | Hides trade-offs; experts outgrow it | Intimidating; heavy on mobile | More design work |
| Build complexity | S–M | L | M–L |
| Fit with current backend | High | Needs projections API, constraints | High (incremental) |

**Recommendation: C (progressive).** It keeps the current hero concept, adds the missing decision information (why, alternatives, confidence, freshness) and makes advanced controls discoverable without forcing them on casual users. It can be built incrementally on the existing API, starting with the decision card and timeline. A rewrite of the dashboard is justified (the structure, not the styling, is wrong), but it should be **staged**, not big-bang.

## 8. <a id="framework"></a>Framework decision

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Keep vanilla single file (current) | Zero deps, no build | 1,000-line file with state in the DOM; already has state bugs (follow-up focus, chip history) | Not sustainable for C |
| Vanilla ES modules + tiny store | No build, no deps | Hand-rolled reactivity, more code | OK for A only |
| **Preact + htm, vendored (no build step)** | ~10 KB, components and state, no npm at runtime, fits a Python-served static app | One vendored file to update | **Recommended** |
| Svelte / React with a Vite build | Best DX, ecosystem (charts, a11y libs) | Adds a Node toolchain to a Python project; CI complexity | Choose if the project becomes multi-user or SaaS |

## 9. Wording improvements (examples)

| Current | Proposed |
|---|---|
| "Make 1 transfer" + "+51.64 Net points vs hold" | "This week: Zubimendi → Gomez · +1.9 pts this GW · +6 over 5 GWs (likely range −3 to +14)" |
| "Free transfers 5 → 5 · Hit 0 pts" | "Uses 1 of 5 free transfers · 5 available next week" |
| "Hold · No transfers" | "Roll the transfer · next week you'll have 2 free transfers (worth ~1.5 pts)" |
| "Transfer limit" | "Max transfers per week" (plus a separate "Allow −4 hits?" toggle) |
| "Optimise whole squad / Replace one player" | Tabs: "Best plan" / "Replace a specific player" |
| "Ask about this recommendation" | Remove, or later "Ask the assistant (beta)" |
| "Snapshot 20/12/2026, 16:32:24." (footer) | Header chip: "Data 5 days old · injury news may be out of date · Refresh" |
| "Local evaluation results" | Remove from the product |
