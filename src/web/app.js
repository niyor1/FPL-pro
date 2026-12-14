"use strict";
const $ = (id) => document.getElementById(id);
const money = (n) => "£" + (n / 10).toFixed(1) + "m";
const price = (n) => Math.round(Number(n) * 10);
const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
};
let data,
  byId,
  revision = 0;
const playerName = (id) =>
  byId[id].web_name + " · " + data.teams[byId[id].team];
const names = (ids) => ids.map(playerName).join(", ");
const status = (message) => {
  $("status").textContent = message;
};

function loadSquad(squad, kind) {
  if (
    (squad.season && squad.season !== data.season) ||
    !Array.isArray(squad.picks) ||
    squad.picks.length !== 15 ||
    !squad.picks.every((p) => byId[p.id] && Number.isInteger(p.selling_price))
  ) {
    throw new Error(
      "Expected 15 players from this season with selling prices in tenths.",
    );
  }
  const picks = [...squad.picks].sort(
    (a, b) => byId[a.id].element_type - byId[b.id].element_type,
  );
  $("ask").value = "";
  $("kind").textContent = kind;
  $("squad").replaceChildren();
  $("bank").value = (squad.bank / 10).toFixed(1);
  $("free").value = squad.free_transfers;
  picks.forEach((p, i) => {
    const row = node("div");
    row.className = "squadrow";
    const radio = node("input");
    radio.type = "radio";
    radio.name = "sell";
    radio.required = true;
    radio.setAttribute("aria-label", "Sell player " + (i + 1));
    radio.checked = p.id === (squad.out ?? picks[0].id);
    const select = node("select");
    const pos = byId[p.id].element_type;
    select.setAttribute(
      "aria-label",
      ["", "GK", "DEF", "MID", "FWD"][pos] + " slot " + (i + 1),
    );
    for (const v of data.players
      .filter((x) => x.element_type === pos)
      .sort((a, b) => a.web_name.localeCompare(b.web_name))) {
      select.add(
        new Option(playerName(v.id) + " #" + v.id, v.id, false, v.id === p.id),
      );
    }
    const sale = node("input");
    sale.type = "number";
    sale.min = "0.1";
    sale.step = "0.1";
    sale.required = true;
    sale.setAttribute("aria-label", "Selling price " + (i + 1));
    sale.value = (p.selling_price / 10).toFixed(1);
    select.addEventListener("change", () => {
      sale.value = (byId[select.value].now_cost / 10).toFixed(1);
    });
    row.append(radio, select, sale);
    $("squad").append(row);
  });
  revision++;
  $("results").hidden = true;
  if ($("controls").reportValidity()) run();
}
function readSquad() {
  const squad = {
    season: data.season,
    bank: price($("bank").value),
    free_transfers: Number($("free").value),
    picks: [],
  };
  for (const row of $("squad").children) {
    const [radio, select, sale] = row.children;
    const id = Number(select.value);
    squad.picks.push({ id, selling_price: price(sale.value) });
    if (radio.checked) squad.out = id;
  }
  return squad;
}
function chart(r, tr) {
  for (const line of $("rows").children)
    line.classList.toggle("active", line === tr);
  const box = $("chart");
  box.replaceChildren(node("b", playerName(r.id) + " · projected points"));
  for (const [gw, points] of Object.entries(r.weekly)) {
    const row = node("div"),
      bar = node("meter");
    bar.max = Math.max(10, ...Object.values(r.weekly));
    bar.value = Math.max(0, points);
    bar.setAttribute("aria-label", "GW" + gw + " projected points");
    row.append(node("span", "GW " + gw), bar, node("span", points.toFixed(2)));
    box.append(row);
  }
}
function render(result) {
  const best = result.options[0];
  $("results").hidden = false;
  $("label").textContent = "REQUIRED SALE · " + result.horizon + " GW WINDOW";
  $("headline").textContent = best
    ? byId[result.out].web_name + " → " + best.name
    : "No eligible move";
  $("reason").textContent = result.explanation;
  $("evidence").hidden = !result.model_reason;
  $("evidence").textContent =
    "Verified model evidence · " + (result.model_reason || "");
  $("history").hidden = false;
  $("past").prepend(
    node(
      "p",
      "GW " +
        result.gw +
        " · " +
        result.horizon +
        " weeks · " +
        $("headline").textContent +
        (best
          ? " · " +
            money(best.bank_after) +
            " left · " +
            result.forced_comparison.gain.toFixed(2) +
            " pts vs hold"
          : ""),
    ),
  );
  if ($("past").children.length > 10) $("past").lastChild.remove();
  $("stats").replaceChildren();
  if (best) {
    const gain = result.forced_comparison.gain;
    const stats = [
      [best.score.toFixed(2), "Player forecast"],
      [money(best.bank_after), "Bank left"],
      [(gain >= 0 ? "+" : "") + gain.toFixed(2), "This move vs hold"],
    ];
    for (const [value, label] of stats) {
      const div = node("div", label);
      div.prepend(node("b", value));
      $("stats").append(div);
    }
  }
  $("eligible").textContent = result.options.length + " ELIGIBLE";
  $("rows").replaceChildren();
  $("chart").replaceChildren();
  result.options.slice(0, 10).forEach((r, i) => {
    const tr = node("tr"),
      td = node("td"),
      button = node("button", playerName(r.id));
    button.onclick = () => chart(r, tr);
    td.append(button);
    tr.append(td);
    for (const value of [
      money(r.cost),
      money(r.bank_after),
      r.form.toFixed(1),
      r.xg.toFixed(2),
      r.score.toFixed(2),
    ])
      tr.append(node("td", value));
    $("rows").append(tr);
    if (!i) chart(r, tr);
  });
  const { plan, hold, gain } = result.comparison;
  const action = plan.ins.length
    ? "Sell " + names(plan.outs) + ". Buy " + names(plan.ins) + "."
    : "Hold the current squad.";
  $("strategy").textContent =
    action +
    " Projected " +
    plan.net_points.toFixed(2) +
    " points after a " +
    plan.hit +
    "-point hit, versus " +
    hold.net_points.toFixed(2) +
    " for holding (" +
    (gain >= 0 ? "+" : "") +
    gain.toFixed(2) +
    "). This plan can sell any player.";
  $("lineups").replaceChildren();
  for (const week of plan.weeks) {
    const details = node("details");
    details.append(
      node(
        "summary",
        "GW " + week.gw + " · Captain " + playerName(week.captain),
      ),
      node("p", names(week.xi)),
    );
    $("lineups").append(details);
  }
}
async function run() {
  const current = ++revision;
  const squad = readSquad();
  status("Comparing legal moves and starting lineups…");
  $("results").hidden = true;
  try {
    const res = await fetch("/advise", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        squad,
        question: $("ask").value.trim(),
        out: squad.out,
        horizon: Number($("weeks").value),
        limit: Number($("limit").value),
      }),
    });
    const result = await res.json();
    if (current !== revision) return;
    if (!res.ok) throw new Error(result.error);
    $("weeks").value = result.horizon;
    [...$("squad").children].forEach(
      (row) =>
        (row.firstChild.checked = Number(row.children[1].value) === result.out),
    );
    $("ask").value = "";
    render(result);
    status("");
    if (window.innerWidth <= 720 && current > 2) $("content").scrollIntoView();
  } catch (e) {
    if (current === revision) status(e.message);
  }
}
async function init() {
  data = await (await fetch("/data")).json();
  byId = Object.fromEntries(data.players.map((p) => [p.id, p]));
  $("weeks").max = Math.min(8, 39 - data.gw);
  $("weeks").value = Math.min(4, 39 - data.gw);
  $("stamp").textContent =
    "GW " +
    data.gw +
    " · Deadline " +
    new Date(data.deadline).toLocaleString("en-GB");
  $("season").textContent =
    "FANTASY PREMIER LEAGUE  /  " +
    data.season +
    "–" +
    String(data.season + 1).slice(-2);
  $("note").textContent =
    "Snapshot " +
    new Date(data.captured).toLocaleString("en-GB") +
    ". Forecasts use minutes, points, form, availability and fixture difficulty. Transfers are made now. No chips, automatic substitutions or price forecasts. Local simulation only.";
  $("edit").onclick = () => $("bank").focus();
  if (new Date(data.deadline) <= new Date()) {
    $("stamp").textContent += " · Historical snapshot";
  }
  const results = data.quality || {};
  for (const [label, base, tuned] of [
    ["Selection", "mlx-context", "mlx-tuned-context"],
    ["Explanation", "mlx-explain", "mlx-tuned-explain"],
    ["Arithmetic", "calculation-base", "calculation-adapter"],
  ]) {
    if (!results[base] || !results[tuned]) continue;
    const row = node("tr");
    row.append(
      node("td", label),
      node("td", results[base].join(" / ")),
      node("td", results[tuned].join(" / ")),
    );
    $("bench").append(row);
    $("quality").hidden = false;
  }
  $("controls").onsubmit = (e) => {
    e.preventDefault();
    run();
  };
  $("controls").oninput = () => {
    revision++;
    $("kind").textContent = "EDITED";
    $("results").hidden = true;
    status("Squad or settings changed. Compare moves to refresh.");
  };
  $("clear").onclick = () => {
    $("past").replaceChildren();
    $("history").hidden = true;
  };
  $("reset").onclick = () => loadSquad(data.sample, "SIMULATED");
  $("open").onclick = () => $("file").click();
  $("file").onchange = async (e) => {
    try {
      if (e.target.files[0])
        loadSquad(JSON.parse(await e.target.files[0].text()), "IMPORTED");
    } catch (err) {
      status(err.message);
    }
    e.target.value = "";
  };
  $("export").onclick = () => {
    if (!$("controls").reportValidity()) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(readSquad(), null, 2)], {
        type: "application/json",
      }),
    );
    const a = node("a");
    a.href = url;
    a.download = "squad.local.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  loadSquad(data.sample, "SIMULATED");
}
init().catch((e) => status(e.message));
