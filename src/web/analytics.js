"use strict";
const $ = (id) => document.getElementById(id);
const node = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const names = {
  baseline: "Original formula",
  adjusted: "Opponent only",
  minutes: "Minutes only",
  B: "Opponent + minutes",
  C: "Direct ML",
  D: "Two-stage ML",
  E1: "Formula + direct ML",
  E2: "Direct + two-stage ML",
  E3: "Equal blend",
  E4: "Learned blend",
  hold: "Hold squad",
  adjusted_1: "Opponent · 1 week",
  direct_1: "Direct ML · 1 week",
  adjusted_4: "Opponent · 4 weeks",
  direct_4: "Direct ML · 4 weeks",
};
const codes = { baseline: "A", adjusted: "Opp", minutes: "Min", hold: "—" };
const code = (id) => codes[id] || id;
const label = (id) =>
  id in codes || id.includes("_") ? names[id] : id + " · " + names[id];
const fields = {
  baseline: "baseline",
  adjusted: "adjusted",
  minutes: "minutes_only",
  B: "improved",
  C: "prediction",
  D: "two_stage",
};
const fmt = (n, k = 1) => Number(n).toFixed(k);
const signed = (n, k = 1) => (n > 0 ? "+" : "") + fmt(n, k);
const pct = (n) => fmt(n * 100, 0) + "%";
const date = (s) =>
  new Date(s).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  }) + " UTC";
const total = (a) => a.reduce((x, y) => x + y, 0);
const year = () => $("season").value;
const block = () => data[year()];
const which = () =>
  document.querySelector("nav [aria-current=page]")?.dataset.page;
let data,
  model = "E2",
  cursor,
  latest,
  offset = 0;
const pageSize = 15;
const cache = new Map();
async function get(path) {
  const res = await fetch("/analytics/" + path);
  const body = await res.json();
  if (!res.ok) throw Error(body.error);
  return body;
}
function message(text = "") {
  $("message").textContent = text;
  $("message").hidden = !text;
}
function options(id, keys, description = label, selected) {
  $(id).replaceChildren(
    ...keys.map((key) => new Option(description(key), key)),
  );
  if (selected != null) $(id).value = selected;
}
function table(id, head, rows, selected = -1, highlight = {}) {
  const table = node("table"),
    headers = table.createTHead().insertRow(),
    body = table.createTBody();
  head.forEach((k) => headers.append(node("th", k)));
  rows.forEach((cells, i) => {
    const row = body.insertRow();
    if (i === selected) row.className = "active";
    cells.forEach((value, j) =>
      row.append(node("td", value, highlight[j] === i ? "best" : "")),
    );
  });
  $(id).replaceChildren(table);
}
function standings(id, rows) {
  table(
    id,
    ["Strategy", "Net points", "Captain bonus", "Transfers", "Hit cost"],
    Object.entries(rows)
      .sort((a, b) => b[1].net - a[1].net)
      .map(([key, r]) => [
        label(key),
        fmt(r.net),
        fmt(r.captain_bonus),
        fmt(r.transfers),
        fmt(r.hit_points),
      ]),
  );
}
function renderPerformance() {
  const d = block(),
    s = d.standings[model];
  const ranked = Object.keys(d.standings).sort(
    (a, b) => d.standings[b].net - d.standings[a].net,
  );
  $("ranking").replaceChildren(
    ...ranked.map((id, i) => {
      const b = node("button", null, "rank");
      b.setAttribute("aria-pressed", model === id);
      b.append(
        node("span", i + 1, "num"),
        node("span", code(id), "code"),
        node("span", names[id]),
        node("strong", fmt(d.standings[id].net)),
      );
      b.onclick = () => {
        model = id;
        renderPerformance();
        $("ranking").children[i].focus({ preventScroll: true });
      };
      return b;
    }),
  );
  $("overline").textContent =
    (model === "hold" ? "CONTROL" : "MODEL " + code(model).toUpperCase()) +
    "   /   RANK " +
    (ranked.indexOf(model) + 1) +
    " OF " +
    ranked.length;
  $("method").textContent = names[model];
  const stats = [
    ["Net points", fmt(s.net)],
    ["vs formula A", signed(s.net - d.standings.baseline.net)],
    ["Transfers", fmt(s.transfers)],
    ["Hit cost", fmt(s.hit_points)],
  ];
  $("highlights").replaceChildren(
    ...stats.map(([title, val]) => {
      const stat = node("div", title, "stat");
      stat.append(node("strong", val));
      return stat;
    }),
  );
  const measures = data.methods;
  const orders = [
    (key) => d.active[key].mae,
    (key) => d.active[key].rmse,
    (key) => -d.top_five[key],
  ];
  const best = {};
  orders.forEach(
    (v, j) =>
      (best[j + 1] = measures.indexOf(
        [...measures].sort((a, b) => v(a) - v(b))[0],
      )),
  );
  $("samples").textContent =
    d.active.n.toLocaleString("en-GB") + " player-weeks";
  table(
    "accuracy",
    [
      "Forecast",
      "MAE ↓",
      "RMSE ↓",
      "Top picks ↑",
      "Net points",
      "Captain bonus",
      "Hit cost",
    ],
    measures.map((k) => [
      label(k),
      fmt(d.active[k].mae, 3),
      fmt(d.active[k].rmse, 3),
      fmt(d.top_five[k], 3),
      fmt(d.standings[k].net),
      fmt(d.standings[k].captain_bonus),
      fmt(d.standings[k].hit_points),
    ]),
    measures.indexOf(model),
    best,
  );
  $("about").textContent =
    "E1 averages B and C. E2 averages C and D. E3 gives equal weight to B, C and D. E4 learns from earlier 2025/26 forecasts. Its fixed 2026/27 weights are " +
    data.weights
      .map((v, i) => fmt(v * 100, 1) + "% " + ["B", "C", "D"][i])
      .join(", ") +
    ". Errors cover available players with prior minutes.";
  const h = data.horizon[year()];
  $("long-note").textContent =
    "GW" +
    h.weeks[0] +
    "–" +
    h.weeks.at(-1) +
    " · The opponent-adjusted formula and direct ML use the same transfer rules across both horizons. Only the first week's decisions count before replanning.";
  standings("long", h.standings);
  if (model === $("against").value)
    $("against").value = model === "C" ? "B" : "C";
  for (const option of $("against").options)
    option.disabled = option.value === model;
  $("measure").querySelector('[value="mae"]').disabled = model === "hold";
  if (model === "hold" && $("measure").value === "mae")
    $("measure").value = "net";
  cursor = d.weeks.length - 1;
  draw();
}
function svg(tag, attrs, text) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text != null) el.textContent = text;
  return el;
}
function draw() {
  if (!data || which() !== "performance") return;
  const plot = $("plot"),
    d = block(),
    weeks = d.weeks,
    kind = $("measure").value;
  const width = plot.clientWidth,
    height = plot.clientHeight;
  if (!width || !height) return;
  const other = $("against").value;
  const series = [model, other].map((id) => {
    let sum = 0;
    return weeks.map((g) => {
      const w = d.weekly[g];
      if (kind === "mae") return w.errors[id].mae;
      if (kind === "week") return w.net[id];
      sum += w.net[id] - (kind === "gain" ? w.net.baseline : 0);
      return sum;
    });
  });
  $("chart-title").textContent =
    kind === "mae"
      ? "Average absolute error"
      : kind === "gain"
        ? "Cumulative lead"
        : "Points over time";
  $("legend").replaceChildren(
    ...[model, other].map((k) => node("span", label(k), "key")),
  );
  const picture = svg("svg", {
    viewBox: "0 0 " + width + " " + height,
    "aria-hidden": true,
  });
  const left = 43,
    right = width - 18,
    bottom = height - 25,
    top = 13;
  const values = series.flat();
  const lo = Math.min(...values, kind === "mae" ? Infinity : 0),
    hi = Math.max(...values, 0);
  const step = Math.max(
    kind === "mae" ? 0.1 : 1,
    Math.ceil((hi - lo) / (kind === "mae" ? 0.4 : 4)) *
      (kind === "mae" ? 0.1 : 1),
  );
  const min = Math.floor(lo / step) * step,
    max = Math.max(min + step, Math.ceil(hi / step) * step);
  const X = (i) => left + ((right - left) * i) / (weeks.length - 1);
  const Y = (v) => bottom - ((bottom - top) * (v - min)) / (max - min);
  for (let i = 0; i <= Math.round((max - min) / step); i++) {
    const v = min + i * step,
      y = Y(v);
    picture.append(
      svg("line", {
        x1: left,
        y1: y,
        x2: right,
        y2: y,
        stroke: Math.abs(v) < 1e-8 ? "#93aea5" : "#e4ece9",
      }),
      svg(
        "text",
        { x: left - 8, y: y + 4, "text-anchor": "end" },
        fmt(v, kind === "mae" ? 1 : 0),
      ),
    );
  }
  const labels = Math.min(
    weeks.length,
    Math.max(2, Math.floor((right - left) / 53)),
  );
  for (let j = 0; j < labels; j++) {
    const i = Math.round((j * (weeks.length - 1)) / (labels - 1));
    picture.append(
      svg(
        "text",
        { x: X(i), y: height - 4, "text-anchor": "middle" },
        "GW" + weeks[i],
      ),
    );
  }
  const at = cursor ?? weeks.length - 1;
  picture.append(
    svg("line", {
      x1: X(at),
      x2: X(at),
      y1: top,
      y2: bottom,
      stroke: "#91aaa4",
      "stroke-dasharray": "3 4",
    }),
  );
  series.forEach((line, j) => {
    const stroke = j ? "#7756bb" : "#006953";
    picture.append(
      svg("polyline", {
        points: line.map((v, i) => X(i) + "," + Y(v)).join(" "),
        fill: "none",
        stroke,
        "stroke-width": j ? 2.4 : 3,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
        "stroke-dasharray": j ? "6 4" : "none",
      }),
    );
    line.forEach((v, i) =>
      picture.append(
        svg("circle", {
          cx: X(i),
          cy: Y(v),
          r: i === at ? 5 : weeks.length < 15 ? 3 : 1.8,
          fill: stroke,
          stroke: "white",
          "stroke-width": i === at ? 2 : 0,
        }),
      ),
    );
  });
  plot.replaceChildren(picture);
  $("readout").textContent =
    "GW" +
    weeks[at] +
    "   ·   " +
    [model, other]
      .map(
        (k, j) =>
          code(k) +
          " " +
          (kind === "gain"
            ? signed(series[j][at])
            : fmt(series[j][at], kind === "mae" ? 3 : 1)),
      )
      .join("    /    ");
  plot.onpointermove = (e) => {
    const next = Math.max(
      0,
      Math.min(
        weeks.length - 1,
        Math.round(
          ((e.clientX - plot.getBoundingClientRect().left - left) /
            (right - left)) *
            (weeks.length - 1),
        ),
      ),
    );
    if (next !== cursor) {
      cursor = next;
      draw();
    }
  };
  plot.onkeydown = (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    e.preventDefault();
    cursor = Math.max(
      0,
      Math.min(weeks.length - 1, at + (e.key === "ArrowLeft" ? -1 : 1)),
    );
    draw();
  };
  const reverse = d.paired[other + "_minus_" + model],
    diff = d.paired[model + "_minus_" + other] || reverse;
  if (diff) {
    const [a, b] = reverse ? [-diff.ci95[1], -diff.ci95[0]] : diff.ci95;
    $("interval").textContent =
      "Net points · " +
      code(model) +
      " vs " +
      code(other) +
      "   " +
      signed(d.standings[model].net - d.standings[other].net) +
      "   ·   95% interval " +
      signed(a) +
      " to " +
      signed(b) +
      (a <= 0 && b >= 0
        ? ". No clear advantage."
        : ". Based on shared gameweeks.");
  } else $("interval").textContent = "";
}
function playerSort() {
  const long = $("window").value === "four";
  const keys = long ? ["direct_4", "adjusted_4"] : data.methods;
  options("sort", keys, label, long ? "direct_4" : "E2");
  offset = 0;
  renderPlayers();
}
function renderPlayers() {
  if (!latest) return;
  const g = latest.gw,
    key = $("sort").value,
    long = $("window").value === "four";
  const weeks = latest.players[0].direct.map((_, i) => "GW" + (g + i));
  const query = $("query").value.trim().toLowerCase(),
    pos = $("position").value,
    budget = $("budget").value;
  const primary = key === "adjusted_4" ? "adjusted" : "direct";
  const score = (r) => (long ? total(r[primary]) : r.scores[key]);
  const rows = latest.players
    .filter(
      (p) =>
        (!$("available").checked || p.available) &&
        (!pos || String(p.position) === pos) &&
        (!budget || p.price <= Number(budget) * 10) &&
        (p.name + " " + p.team).toLowerCase().includes(query),
    )
    .sort((a, b) => score(b) - score(a) || a.id - b.id);
  const slice = rows.slice(offset, offset + pageSize);
  $("capture").textContent =
    "GW" +
    g +
    " · Captured " +
    date(latest.captured) +
    " · Deadline " +
    date(latest.deadline) +
    (Date.now() >= Date.parse(latest.deadline)
      ? " · Deadline passed. Refresh captures and regenerate rankings."
      : "");
  $("player-note").textContent = long
    ? "Totals reflect the remaining weeks in this window. The comparison uses the opponent-only formula."
    : "Play is the two-stage probability of recording minutes. Start, sub and 60+ are Model B estimates per match if fit. Pts if playing is Model D’s conditional estimate.";
  const keys = [key, ...data.methods.filter((k) => k !== key)];
  const head = [
    "Player",
    "Club",
    "Pos",
    "Price",
    ...(long
      ? [...weeks, "Direct ML", "Opponent only", "ML − formula", "Fixtures"]
      : keys
          .slice(0, 1)
          .map((k) => code(k) + " pts ↓")
          .concat(["Play", "Pts if playing"], keys.slice(1).map(code), [
            "Start",
            "Sub",
            "60+",
            "Min if fit",
          ])),
  ];
  const cells = slice.map((r) => [
    r.name + (r.available ? "" : " *"),
    r.team,
    ["", "GK", "DEF", "MID", "FWD"][r.position],
    "£" + fmt(r.price / 10) + "m",
    ...(long
      ? [
          ...r[primary].map((v) => fmt(v, 2)),
          fmt(total(r.direct), 2),
          fmt(total(r.adjusted), 2),
          signed(total(r.direct) - total(r.adjusted), 2),
          total(r.fixtures),
        ]
      : [
          fmt(score(r), 2),
          pct(r.p_play),
          fmt(r.conditional, 2),
          ...keys.slice(1).map((k) => fmt(r.scores[k], 2)),
          pct(r.usage.start),
          pct(r.usage.sub),
          pct(r.usage.sixty),
          fmt(r.usage.minutes),
        ]),
  ]);
  table("player-table", head, cells);
  if (!$("available").checked)
    $("player-note").textContent += " * Flagged or unavailable.";
  $("count").textContent = rows.length
    ? offset + 1 + "–" + (offset + slice.length) + " of " + rows.length
    : "No matching players";
  $("prev").disabled = offset === 0;
  $("next").disabled = offset + pageSize >= rows.length;
}
function describe(id, choice) {
  const box = node("div", null, "choice");
  const line = (title, text) => {
    const p = node("p");
    p.append(node("strong", title + "  "), node("span", text));
    box.append(p);
  };
  line(
    "Transfers",
    choice.ins.length
      ? "Sell " + choice.outs.join(", ") + "  →  Buy " + choice.ins.join(", ")
      : "Hold squad",
  );
  line("Captain", choice.captain);
  line("Starting XI", choice.xi.join(" · "));
  line(
    "Bank",
    "£" + fmt(choice.bank / 10) + "m    ·    Hit " + choice.hit + " pts",
  );
  line(
    "Projected net",
    fmt(choice.projected - choice.hit) +
      " pts" +
      (choice.net != null ? "    ·    Actual net " + choice.net + " pts" : ""),
  );
  $(id).replaceChildren(box);
}
async function detail(live) {
  const prefix = live ? "f" : "",
    view = live ? "forward" : "replay";
  if (view !== which()) return;
  const g = $(prefix + "week").value,
    season = live ? "forward" : year();
  const path = "replay/" + season + "/" + g;
  const container = live ? "forward-choice" : "replay-choice";
  $(container).textContent = "Loading decisions…";
  if (!live) $("actual").replaceChildren();
  try {
    if (!cache.has(path)) {
      const result = await get(path);
      if (cache.size >= 3) cache.delete(cache.keys().next().value);
      cache.set(path, result);
    }
    if (
      view !== which() ||
      $(prefix + "week").value !== g ||
      (!live && year() !== season)
    )
      return;
    const result = cache.get(path),
      modelId = $(prefix + "strategy").value;
    describe(
      container,
      result.squads[Number($(prefix + "seed").value)][modelId],
    );
    if (live) {
      const meta = data.forward.decisions.find((d) => String(d.gw) === g);
      $("frozen-date").textContent =
        "Frozen " + date(meta.frozen) + " · Deadline " + date(meta.deadline);
    } else {
      const q = $("past-search").value.trim().toLowerCase(),
        field = fields[modelId] || modelId;
      const past = result.players
        .filter((r) => (q ? r.name.toLowerCase().includes(q) : r.active))
        .sort((a, b) => b[field] - a[field])
        .slice(0, 20);
      table(
        "actual",
        [
          "Player",
          "Projected",
          "Actual",
          "Actual − projected",
          "Play probability",
          "Appeared",
        ],
        past.map((r) => [
          r.name,
          fmt(r[field], 2),
          r.actual,
          signed(r.actual - r[field], 2),
          pct(r.p_play),
          r.appeared ? "Yes" : "No",
        ]),
      );
      if (!past.length) $("actual").textContent = "No matching players";
    }
  } catch (e) {
    $(container).textContent = e.message;
  }
}
function forward() {
  const f = data.forward;
  const decisions = f.decisions;
  $("enabled").textContent = f.enabled ? "Capture enabled" : "Capture disabled";
  const line = (keys) => keys.map((g) => "GW" + g).join(", ") || "None";
  $("timeline").replaceChildren(
    ...["scored", "pending", "missed"].map((k) =>
      node("p", k[0].toUpperCase() + k.slice(1) + " gameweeks · " + line(f[k])),
    ),
  );
  if (f.standings) standings("live-table", f.standings);
  else
    $("live-table").textContent =
      "Standings will appear when the first frozen gameweek has final results.";
  $("frozen").hidden = !decisions.length;
  if (decisions.length) {
    options("fweek", decisions.map((d) => d.gw).reverse(), (g) => "GW" + g);
    options("fstrategy", [
      "direct_4",
      "adjusted_4",
      "direct_1",
      "adjusted_1",
      "hold",
    ]);
    detail(true);
  }
}
async function show(page) {
  if (!data) return;
  if (
    !$(page) ||
    !["performance", "players", "replay", "forward"].includes(page)
  )
    page = "performance";
  message();
  for (const b of document.querySelectorAll("nav button")) {
    const active = page === b.dataset.page;
    if (active) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
    $(b.dataset.page).hidden = !active;
  }
  $("period").hidden = page === "forward" || page === "players";
  if (page === "performance") {
    renderPerformance();
    return;
  }
  if (data.demo) {
    $(page).hidden = true;
    message(
      "The offline demo includes aggregate comparisons. Start the dashboard with a local capture to explore player rankings, simulated decisions and forward results.",
    );
    return;
  }
  if (page === "players") {
    try {
      $("players").hidden = true;
      if (!latest) latest = await get("players");
      if (which() === "players") {
        $("players").hidden = false;
        playerSort();
      }
    } catch (e) {
      if (which() === "players") message(e.message);
    }
  } else if (page === "forward") {
    if (!data.forward) {
      $("forward").hidden = true;
      message(
        "No forward report yet. Run python -m src.backtesting.horizon_live report.",
      );
      return;
    }
    forward();
  } else {
    if (!block().detail) {
      $("replay").hidden = true;
      message(
        "Run python -m src.backtesting.phase2_league to generate local replay details.",
      );
      return;
    }
    options("week", [...block().weeks].reverse(), (g) => "GW" + g);
    options(
      "strategy",
      data.methods,
      label,
      model === "hold" ? "baseline" : model,
    );
    detail(false);
  }
}
async function init() {
  data = await get("data");
  const f = data.forward;
  $("live").textContent = data.demo
    ? "Offline demo"
    : f?.pending.length
      ? "GW" + f.pending.at(-1) + " frozen · Awaiting results"
      : f?.enabled
        ? "Forward test enabled"
        : "Saved results";
  options("against", data.methods, label, "C");
  for (const id of ["seed", "fseed"])
    options(
      id,
      Array.from({ length: 16 }, (_, i) => i),
      (i) => "Squad " + (i + 1),
    );
  document.querySelectorAll("nav button").forEach(
    (b) =>
      (b.onclick = () => {
        location.hash = b.dataset.page;
      }),
  );
  window.addEventListener("hashchange", () => show(location.hash.slice(1)));
  $("season").onchange = () => show(which());
  $("against").onchange = () => {
    renderPerformance();
  };
  $("measure").onchange = draw;
  new ResizeObserver(draw).observe($("plot"));
  $("window").onchange = playerSort;
  for (const id of ["query", "position", "budget", "sort", "available"])
    $(id).oninput = () => {
      offset = 0;
      renderPlayers();
    };
  $("prev").onclick = () => {
    offset -= pageSize;
    renderPlayers();
  };
  $("next").onclick = () => {
    offset += pageSize;
    renderPlayers();
  };
  for (const id of ["week", "seed", "strategy", "past-search"])
    $(id).oninput = () => detail(false);
  for (const id of ["fweek", "fseed", "fstrategy"])
    $(id).oninput = () => detail(true);
  await show(location.hash.slice(1));
}
init().catch((e) => message(e.message));
