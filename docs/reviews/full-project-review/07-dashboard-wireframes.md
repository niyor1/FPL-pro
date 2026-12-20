# 07 · Dashboard wireframes and design system

[Index](README.md) · Critique and rationale in [06](06-dashboard-review.md). Interactive versions (fictional data, no network) are in [prototypes/](prototypes/index.html).

## 1. Navigation (all concepts)

```
Top bar:  [FPL Pro]  GW18 · deadline in 2d 14h · Data 3h old ⟳        [Team ▾] [Settings]
Views:    This week │ Plan │ Players │ Fixtures │ (Assistant β)
```

- **This week** is the decision card and captaincy (default).
- **Plan** is the 5–8 GW timeline, scenarios and chips.
- **Players** is search, filter, compare and replace.
- **Fixtures** is the team-strength heatmap.
- **Settings** holds the FT value, horizon, hit policy, locks/bans, data refresh and saved plans.

Routing uses hash routes (`#/week`, `#/plan`, `#/players/123`) so the back button and sharing work.

## 2. Concept A · Minimal "Deadline card" (casual managers)

### Desktop (≥1200 px): single centred column, max 720 px
```
┌──────────────────────────────────────────────────────────────┐
│ FPL Pro          GW18 · 2d 14h left · Data 3h old ⟳          │
├──────────────────────────────────────────────────────────────┤
│  THIS WEEK                                                   │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  ⇄  Sell Zubimendi (ARS)  →  Buy Gomez (BHA)          │    │
│  │     +1.9 pts this week · +6 over 5 weeks              │    │
│  │     Likely range −3 to +14 · Beats holding 64%        │    │
│  │     Why: Zubimendi 55% to start · Gomez 2 home games  │    │
│  │  [ See alternatives ]              [ Roll instead ]   │    │
│  └──────────────────────────────────────────────────────┘    │
│  CAPTAIN  ⓒ Haaland 7.1 xP   VICE ⓥ Barnes 5.8 xP            │
│  ALERTS   ⚠ Dominguez — muscular injury, back 30 Dec          │
│  ── Your XI (tap to expand pitch) ──────────────────────────  │
│  Free transfers: 1 → 1 next week · Bank £0.2m                 │
└──────────────────────────────────────────────────────────────┘
```
### Mobile (390 px)
```
┌──────────────────────┐
│ GW18 · 2d14h · 3h ⟳  │
├──────────────────────┤
│ ⇄ Zubimendi → Gomez  │
│ +1.9 this GW         │
│ +6 over 5 GW         │
│ 64% beats hold       │
│ [Alternatives][Roll] │
├──────────────────────┤
│ ⓒ Haaland  ⓥ Barnes  │
│ ⚠ Dominguez (30 Dec) │
├──────────────────────┤
│ [ Show my XI ▾ ]     │
└──────────────────────┘
```
**Components:** `TopBar` › `DecisionCard{Move, Gain, Range, Why, Actions}` › `CaptainRow` › `AlertList` › `XICollapsible`.
**Journey:** enter team ID once → card → done (under 30 s).
**Pros:** fastest; honest; mobile-first. **Cons:** no planning depth; experts leave. **Complexity:** S–M.

## 3. Concept B · Analyst workstation (experienced managers)

### Desktop (≥1440 px): three panes
```
┌───────────────┬──────────────────────────────────────────────┬──────────────────────┐
│ SQUAD (pitch) │ PLAN TIMELINE  GW18  GW19  GW20  GW21  GW22   │ DETAIL / COMPARE     │
│  GK  Pickford │ ┌────┐┌────┐┌────┐┌────┐┌────┐               │ Gomez vs Zubimendi   │
│  DEF ● ● ● ●  │ │⇄ 1 ││roll││⇄ 1 ││ BB ││⇄ 2 │  FT 1 2 1 1 0 │ xP/GW sparkline      │
│  MID ● ● ● ●  │ │+1.9││ 0  ││+2.4││+9.1││-4  │               │ P(start) 92% / 55%   │
│  FWD ● ●      │ └────┘└────┘└────┘└────┘└────┘               │ npxG/90 .21 / .09    │
│  bench 1 2 3  │ Scenario: [Recommended][Roll][Aggressive][WC] │ Fixtures heatmap     │
│ locks 🔒 bans ⛔│ Δ vs recommended: —   −1.2   +0.4   −3.0     │ λ team / λ opp       │
├───────────────┴──────────────────────────────────────────────┴──────────────────────┤
│ PLAYERS  [search…] pos[All▾] price[≤8.0] club[▾] sort[xP 5GW▾]   ⓘ calibrated xP     │
│ Name       Club  £    xP GW18 GW19 GW20 GW21 GW22  5GW   P(start)  Own%  EO   ⇄      │
│ Haaland    MCI  15.9  7.1  6.8  6.8  6.0  6.5  33.2   96%       61%   1.4  owned   │
│ Barnes     NEW   6.5  5.8  7.4  5.8  6.6  5.9  31.5   94%       22%   0.3  [buy]   │
│ …                                                                                   │
└──────────────────────────────────────────────────────────────────────────────────────┘
```
### Mobile
The three panes become tabs (`Squad | Plan | Players | Detail`) with a sticky "Solve" bar. Dense tables use horizontal scroll with a frozen name column.

**Components:** `AppShell` › `SquadPane{Pitch, Bench, LockBanChips}` › `PlanPane{Timeline, ScenarioTabs, DeltaRow}` › `DetailPane{Compare, Sparkline, FixtureHeatmap}` › `PlayerGrid{Filters, VirtualTable}`.
**Journey:** filter → lock/ban → solve → compare scenarios → export plan.
**Pros:** power, density, transparency. **Cons:** intimidating; weak on mobile; needs a projections API and solver constraints. **Complexity:** L.

## 4. Concept C · Progressive (recommended)

Layer 1 is Concept A's card. Layer 2 is the timeline strip. Layer 3 is a drawer with Concept B's tools. One codebase, one data model.

### Desktop
```
┌───────────────────────────────────────────────────────────────────────────────────┐
│ FPL Pro   This week │ Plan │ Players │ Fixtures          GW18 · 2d14h · Data 3h ⟳ │
├─────────────────────────────────────────────┬─────────────────────────────────────┤
│ RECOMMENDATION                              │  YOUR XI · GW18          [GW ◂ ▸]    │
│ ⇄ Zubimendi → Gomez                         │        Pickford 4.1                  │
│ +1.9 this GW · +6 over 5 GW (−3…+14)        │  Mukiele Van den Berg Coyle Greaves   │
│ Beats holding in 64% of simulations         │   4.0      3.6        3.2   3.1       │
│ Why ▸ minutes 55%→92% · 2 home fixtures     │  Gomez(new)ⓒ Enzo  Eze  Yarmoliuk     │
│ [Alternatives (3)] [Roll the FT] [Why?]     │   6.2        4.4   4.9   3.0          │
├─────────────────────────────────────────────┤        Delap 3.9   Cherif 3.0         │
│ PLAN  GW18   GW19   GW20   GW21   GW22      │  Bench: Henderson · Walle Egeli ·     │
│      ⇄1     roll    ⇄1     BB?     ⇄2(-4)   │         Dominguez⚠ · Bard             │
│      +1.9   0       +2.4   +9.1    +1.1     │  ⓥ Enzo                               │
│ FT    1→1   1→2    2→2     2→2     2→0      │                                      │
│ [Open plan ▸]                               │                                      │
├─────────────────────────────────────────────┴─────────────────────────────────────┤
│ ⚙ Advanced ▾  horizon [3|5|8]  FT value [1.5]  hits [never|if ≥ +2 net]  locks/bans │
└───────────────────────────────────────────────────────────────────────────────────┘
```

### Mobile
```
┌──────────────────────┐
│ GW18 · 2d14h · 3h ⟳  │
├──────────────────────┤
│ ⇄ Zubimendi → Gomez  │
│ +1.9 · +6/5GW        │
│ 64% beats hold       │
│ [Alt][Roll][Why]     │
├──────────────────────┤
│ ◂ GW18 GW19 GW20 ▸   │  ← swipeable timeline chips
│  ⇄1   roll   ⇄1      │
├──────────────────────┤
│ Pitch (compact rows) │
│ ⓒ Haaland ⓥ Barnes   │
├──────────────────────┤
│ [⚙ Advanced]  [Plan] │  ← sticky bottom bar
└──────────────────────┘
```

### Above the fold, expandable, removed

| Always visible | Expandable | Removed |
|---|---|---|
| This week's move or "roll", gain this GW, 5-GW gain with range, captain/vice, data freshness, deadline countdown, alerts | Why (minutes, fixtures, xG share), alternatives, full timeline, pitch for other GWs, fixture heatmap, player compare, advanced solver settings | "Local evaluation results", regex follow-up box, 15-select squad editor (replaced by import + search-to-replace), methodology footer (move to an About page), "Recent comparisons" text list (replaced by saved plans) |

### Interaction design
- **Import:** a team ID field in the empty state → fetch picks + transfer history → derive selling prices → show a confirmation sheet listing only uncertain fields (FTs if inferred, chips).
- **Optimistic and progressive results:** show this week's best single move from enumeration (<100 ms) immediately, then replace it with the multi-week plan when the MILP returns (~1 s). There is no blocking spinner.
- **Any setting change** re-solves with a debounce of 400 ms, keeping the old plan visible but dimmed with a "Updating…" chip. Results never disappear.
- **Alternatives** are a bottom sheet (mobile) or popover (desktop) with three plan cards and deltas relative to the recommended plan.
- **Click a player anywhere** → a side panel with xP per GW, P(start), fixtures, and "Replace…" (search sorted by net gain).
- **Locks/bans:** long-press (mobile) or right-click/menu (desktop) on a pitch player → lock / ban / sell now.
- **Saved plans:** "Save" stores the plan + snapshot hash. The plans list shows "2 changes since saved" when news changes.
- **Keyboard:** `/` focuses search, `g w`/`g p` switch views, `Esc` closes panels.

## 5. <a id="design-system"></a>Design system

### Colour tokens (light, then dark)
```css
:root {
  /* brand */
  --c-brand-900:#0f2a27; --c-brand-700:#00654f; --c-brand-500:#13876b; --c-accent:#c5fc72;
  /* neutrals */
  --c-bg:#f4f6f2; --c-surface:#ffffff; --c-surface-2:#eef2ec; --c-border:#d8e0d9;
  --c-text:#112e2b; --c-text-2:#4c625d; --c-text-3:#6f827d;
  /* semantic */
  --c-gain:#137a3f; --c-loss:#b3261e; --c-warn:#9a5b00; --c-warn-bg:#fff4d6;
  --c-info:#1d5fa8; --c-captain:#0f2a27; --c-new:#c5fc72;
  /* data viz: fixture heatmap (easy → hard), diverging around neutral */
  --v-1:#1a7f4b; --v-2:#5fae6e; --v-3:#d9dcd3; --v-4:#e58e6b; --v-5:#b3261e;
}
[data-theme="dark"] {
  --c-bg:#0c1715; --c-surface:#132321; --c-surface-2:#1a2e2b; --c-border:#24403b;
  --c-text:#e8f0ec; --c-text-2:#a9bcb6; --c-text-3:#7f948e;
  --c-gain:#4cc27e; --c-loss:#ff6b5e; --c-warn:#f0b44c; --c-warn-bg:#2e2410;
}
```
Never rely on colour alone. Gain and loss always carry a sign (+/−), incoming players carry an "IN" badge, and heatmap cells carry the FDR or λ number.

### Typography
`--font: system-ui, "Segoe UI", Roboto, sans-serif; font-variant-numeric: tabular-nums;`

| Token | Size / line | Weight | Use |
|---|---|---|---|
| display | 32/38 | 750 | Decision headline |
| kpi | 28/32 | 700 | Gains |
| h2 | 20/26 | 700 | Section titles |
| body | 15/22 | 400 | Text |
| small | 13/18 | 500 | Meta |
| label | 12/16, +0.06em, uppercase | 700 | Micro-labels (min 12 px) |

### Spacing and shape
4-px scale: `4 8 12 16 24 32 48`. Radius: `6` (inputs), `12` (cards), `999` (chips). Elevation: border-only on light, `0 1px 2px rgb(0 0 0 / .3)` on dark.

### Components
- **Buttons:** primary (brand-700 bg, white), secondary (surface + border), ghost (text-only), danger. Height 44 px touch / 36 px desktop dense. A visible focus ring is 3 px `--c-info` at 40%.
- **Inputs:** 44 px, label above, helper text below, error text in `--c-loss` with an icon.
- **Segmented control** for horizon and hit policy; **toggle** for booleans; **chips** for status (`Fit`, `75%`, `Out`), with text, not colour only.
- **DecisionCard**, **TimelineChip** (GW, action icon, gain, FT before → after), **PitchPlayer** (name, club, xP, captain/vice/IN badges, status chip), **PlayerRow**, **ScenarioCard**, **FreshnessChip**.
- **Charts:** sparklines for xP by GW (no axes, endpoint labels); a fixture heatmap (team × GW) with the λ or FDR number in each cell; a range bar for gain intervals. Never show more than 1 decimal for points. Use 0.5 steps in headlines.

### Responsive layout
| Breakpoint | Layout |
|---|---|
| ≥1440 | 3 columns (concept C: card+plan / pitch / detail drawer) |
| 1024–1439 | 2 columns (card+plan / pitch); detail as an overlay drawer |
| 640–1023 | 1 column, pitch below the card; sticky top bar |
| <640 | 1 column, sticky bottom action bar, timeline as swipeable chips, tables → cards |

### Light/dark
Justified: managers check the app at night around deadlines. Respect `prefers-color-scheme` and offer a manual toggle.
