"use strict";
const $ = (id) => document.getElementById(id);
const money = (n) => "£" + (n / 10).toFixed(1) + "m";
const signed = (n, digits = 1) =>
  (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n).toFixed(digits);
const price = (n) => Math.round(Number(n) * 10);
const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
};
let data,
  byId,
  chipHistory = [],
  revision = 0;
const historyKey = () =>
  data.demo ? "fpl-pro-demo-history-v1" : "fpl-pro-history-v1";
const playerName = (id) =>
  byId[id].web_name + " · " + data.teams[byId[id].team];
const names = (ids) => ids.map(playerName).join(", ");
const status = (message) => {
  $("status").textContent = message;
};
function post(path, body) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, snapshot: data.snapshot }),
  });
}

function setMode() {
  const auto = $("mode").value === "auto";
  const enabled = auto && data.season === 2026;
  $("chipControls").hidden = data.season !== 2026;
  $("recommend").parentElement.hidden = !enabled;
  $("reserve").hidden = $("chipvalue").disabled =
    !enabled || !$("recommend").checked;
  $("controls").classList.toggle("automatic", auto);
  $("modehint").textContent = auto
    ? "The planner chooses transfers or holds for each gameweek. The transfer limit applies per week."
    : "Choose a player to sell. The shortlist compares one replacement at a time.";
  $("askbox").hidden = auto;
  $("ask").disabled = auto;
  $("submit").textContent = auto
    ? $("chipvalue").disabled
      ? "Find best plan ↗"
      : "Find plan with chips ↗"
    : "Compare replacements ↗";
  for (const radio of $("squad").querySelectorAll("input[name=sell]"))
    radio.disabled = auto;
}
function loadChips(squad) {
  const inputs = Array.from(document.querySelectorAll("#usedchips input"));
  const validChip = (name) => inputs.some((input) => input.value === name);
  const {
    chip_history: history = [],
    used_this_half: flags = [],
    chips_as_of: saved = data.gw,
  } = squad;
  if (
    !Number.isInteger(saved) ||
    saved < 1 ||
    saved > data.gw ||
    !Array.isArray(flags) ||
    !flags.every(validChip) ||
    !Array.isArray(history)
  )
    throw new Error("Invalid chip history.");
  const half = (gw) => (gw <= 19 ? "first" : "second");
  const entries = [...history];
  if (
    squad.last_chip === "freehit" &&
    !entries.some((r) => r?.chip === "freehit" && r.gw === saved - 1)
  )
    entries.push({ gw: saved - 1, chip: "freehit" });
  const dates = new Set(),
    used = new Set(),
    freeHits = new Set();
  for (const row of entries) {
    if (
      !validChip(row?.chip) ||
      !Number.isInteger(row.gw) ||
      row.gw < 1 ||
      row.gw >= data.gw ||
      (row.chip === "freehit" && row.gw === 1)
    )
      throw new Error("Invalid chip history.");
    const key = row.chip + "-" + half(row.gw);
    if (dates.has(row.gw) || used.has(key))
      throw new Error("Duplicate chip history.");
    dates.add(row.gw);
    used.add(key);
    if (row.chip === "freehit") freeHits.add(row.gw);
  }
  if (freeHits.has(19) && freeHits.has(20))
    throw new Error("No consecutive Free Hits.");
  const sameHalf = (gw) => half(gw) === half(data.gw);
  const previous = entries.find((r) => r.gw === data.gw - 1);
  const firstOfHalf = data.gw === 1 || data.gw === 20;
  chipHistory = entries;
  $("chipwarning").hidden =
    squad.chips_as_of !== undefined || (!flags.length && !squad.last_chip);
  for (const input of inputs) {
    const dated = entries.some((r) => r.chip === input.value && sameHalf(r.gw));
    input.disabled = firstOfHalf || dated;
    input.checked =
      dated || (!firstOfHalf && sameHalf(saved) && flags.includes(input.value));
  }
  $("priorfree").hidden = data.gw <= 2;
  $("previousfree").checked = previous?.chip === "freehit";
  $("previousfree").disabled =
    Boolean(previous) ||
    freeHits.has(data.gw - 2) ||
    entries.some(
      (r) => r.chip === "freehit" && half(r.gw) === half(data.gw - 1),
    );
}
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
  loadChips(squad);
  $("mode").value = squad.mode === "manual" ? "manual" : "auto";
  $("ask").value = "";
  $("kind").textContent = kind;
  $("squad").replaceChildren();
  $("bank").value = (squad.bank / 10).toFixed(1);
  const imported = kind === "PUBLIC PICKS";
  $("free").value = squad.free_transfers ?? "";
  $("confirm").hidden = !imported;
  $("review").required = imported;
  $("review").checked = false;
  if (imported)
    $("warning").textContent =
      "GW " +
      squad.source_gw +
      " picks. Bank is historical. Current market prices are placeholders. Correct your sale values, enter your free transfers and check earlier chips.";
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
  setMode();
  revision++;
  $("results").hidden = true;
  if (imported) {
    status("Public squad loaded. Check your finances before comparing.");
    $("free").focus();
  } else if ($("controls").reportValidity()) run();
}
function readSquad() {
  const squad = {
    season: data.season,
    mode: $("mode").value,
    bank: price($("bank").value),
    free_transfers: Number($("free").value),
    picks: [],
    chip_history: [...chipHistory],
    chips_as_of: data.gw,
    used_this_half: Array.from(
      document.querySelectorAll("#usedchips input:checked"),
      (x) => x.value,
    ),
    last_chip: $("previousfree").checked ? "freehit" : null,
  };
  if (squad.last_chip && !squad.chip_history.some((r) => r.gw === data.gw - 1))
    squad.chip_history.push({ gw: data.gw - 1, chip: "freehit" });
  for (const row of $("squad").children) {
    const [radio, select, sale] = row.children;
    const id = Number(select.value);
    squad.picks.push({ id, selling_price: price(sale.value) });
    if (!radio.disabled && radio.checked) squad.out = id;
  }
  return squad;
}
function fixtures(id, gw) {
  const club = byId[id].team;
  return (
    data.fixtures
      .filter(
        (f) => f.event === Number(gw) && [f.team_h, f.team_a].includes(club),
      )
      .map((f) => {
        const home = f.team_h === club;
        const opponent = data.teams[home ? f.team_a : f.team_h];
        return (
          opponent +
          " " +
          (home ? "(H)" : "(A)") +
          " · " +
          (home ? f.team_h_difficulty : f.team_a_difficulty)
        );
      })
      .join(" / ") || "Blank"
  );
}
function chart(r, tr, result) {
  for (const line of $("rows").children)
    line.classList.toggle("active", line === tr);
  const box = $("chart");
  box.replaceChildren(
    node("b", playerName(result.out) + " → " + playerName(r.id)),
  );
  box.append(
    node(
      "p",
      "Fixture · difficulty, then forecast points. A higher difficulty means a tougher opponent.",
    ),
  );
  const table = node("table"),
    head = node("tr");
  for (const label of ["GW", byId[result.out].web_name, r.name])
    head.append(node("th", label));
  table.append(head);
  const ceiling = Math.max(
    10,
    ...Object.values(r.weekly),
    ...Object.values(result.outgoing_weekly),
  );
  for (const [gw, points] of Object.entries(r.weekly)) {
    const row = node("tr");
    row.append(node("td", gw));
    for (const [id, value] of [
      [result.out, result.outgoing_weekly[gw]],
      [r.id, points],
    ]) {
      const cell = node("td", fixtures(id, gw) + " · " + value.toFixed(2)),
        bar = node("meter");
      bar.max = ceiling;
      bar.value = Math.max(0, value);
      bar.setAttribute("aria-label", playerName(id) + " GW" + gw);
      cell.append(bar);
      row.append(cell);
    }
    table.append(row);
  }
  const scroll = node("section");
  scroll.className = "scroller";
  scroll.append(table);
  box.append(scroll);
  const details = node("details");
  details.id = "minutes";
  details.append(node("summary", "Expected minutes and recent form"));
  details.append(
    node(
      "p",
      "Experimental estimates by fixture. Rates use up to five recent single-fixture weeks. Non-penalty xG uses FPL Core Insights and may differ from FPL xG. A dash means insufficient data.",
    ),
  );
  for (const [id, profile] of [
    [result.out, result.outgoing_profile],
    [r.id, r.profile],
  ]) {
    const rate = (value) => (value == null ? "—" : value.toFixed(2));
    details.append(
      node(
        "b",
        playerName(id) +
          " · xG/90 " +
          rate(profile.xg90) +
          " · xA/90 " +
          rate(profile.xa90) +
          " · Non-penalty xG/90 " +
          rate(profile.npxg90),
      ),
    );
    const section = node("section"),
      rows = node("table"),
      header = node("tr");
    section.className = "scroller";
    for (const label of ["GW", "Fixture", "Mins", "Start", "Sub on", "60+"])
      header.append(node("th", label));
    rows.append(header);
    for (const f of profile.fixtures) {
      const line = node("tr");
      for (const value of [
        f.gw,
        data.teams[f.opponent] + (f.home ? " (H)" : " (A)"),
        Math.round(f.minutes),
        ...[f.start, f.sub, f.sixty].map((v) => Math.round(v * 100) + "%"),
      ])
        line.append(node("td", value));
      rows.append(line);
    }
    section.append(rows);
    details.append(section);
  }
  box.append(details);
}
function lineupView(result) {
  const { plan, hold } = result.comparison;
  const owned = readSquad().picks.map((x) => x.id);
  const totals = $("totals");
  totals.replaceChildren();
  for (const [label, b, a] of [
    ["Net points", hold.net_points.toFixed(2), plan.net_points.toFixed(2)],
    [
      result.out === null ? "Bank after GW " + result.gw : "Bank",
      money(hold.bank_after),
      money(plan.bank_after),
    ],
    ["Total hits", hold.hit + " pts", plan.hit + " pts"],
  ]) {
    const tile = node("div", label);
    tile.append(node("b", b + " → " + a));
    totals.append(tile);
  }
  $("pitchgw").replaceChildren(
    ...plan.weeks.map((w, i) => new Option("GW " + w.gw, i)),
  );
  let changed = true;
  function paint() {
    const chosen = changed ? plan : hold;
    const gw = chosen.weeks[Number($("pitchgw").value)];
    $("before").setAttribute("aria-pressed", String(!changed));
    $("after").setAttribute("aria-pressed", String(changed));
    const pitch = $("pitch");
    pitch.replaceChildren();
    for (const pos of [1, 2, 3, 4]) {
      const line = node("div");
      for (const id of gw.xi.filter((i) => byId[i].element_type === pos)) {
        const player = node("div"),
          name = node("strong", byId[id].web_name);
        if ((gw.ins ?? chosen.ins).includes(id)) player.classList.add("new");
        if (id === gw.captain) player.append(node("span", "C"));
        player.append(name, node("small", data.teams[byId[id].team]));
        player.title = playerName(id) + " · " + fixtures(id, gw.gw);
        line.append(player);
      }
      pitch.append(line);
    }
    const bench =
      gw.bench ??
      owned
        .filter((id) => !chosen.outs.includes(id))
        .concat(chosen.ins)
        .filter((id) => !gw.xi.includes(id));
    $("benchplayers").textContent =
      "Captain · " + playerName(gw.captain) + "   /   Bench · " + names(bench);
  }
  $("before").onclick = () => {
    changed = false;
    paint();
  };
  $("after").onclick = () => {
    changed = true;
    paint();
  };
  $("pitchgw").onchange = paint;
  paint();
}
function remember() {
  const key = historyKey();
  try {
    if ($("remember").checked)
      localStorage.setItem(
        key,
        JSON.stringify([...$("past").children].map((p) => p.textContent)),
      );
    else localStorage.removeItem(key);
  } catch {
    $("remember").checked = false;
    $("remember").disabled = true;
    $("remember").title = "Browser storage unavailable";
  }
}
function setupFollowup(result) {
  const rows = result.options.slice(0, 10),
    best = rows[0],
    answers = $("answers");
  let focus;
  const auto = result.out === null;
  function selectPlayer(row) {
    focus = row;
    $("focusplayer").textContent = "Selected player · " + playerName(row.id);
    chart(row, $("rows").children[rows.indexOf(row)], result);
  }
  $("focusplayer").hidden = !best;
  if (best) {
    rows.forEach((row, i) => {
      $("rows").children[i].querySelector("button").onclick = () =>
        selectPlayer(row);
    });
    selectPlayer(best);
  }
  $("follow").hidden = !auto && !best;
  $("manualhelp").hidden = auto;
  $("autohelp").hidden = !auto;
  $("follow").open = false;
  answers.replaceChildren();
  $("followtext").value = "";
  function reply(question) {
    const q = question.trim().replace(/\?+$/, "").trim().toLowerCase();
    if (auto) {
      const { plan, hold, gain } = result.comparison;
      if (
        /^(?:chip|chips|chip strategy|which chip|when to play chips)$/.test(q)
      )
        return $("chipAdvice").hidden
          ? "Tick Recommend chips in Your squad, check your chip history and find a plan."
          : $("chipAdvice").innerText;
      if (/^(bank|cost|how much is left)$/.test(q))
        return (
          "GW " +
          result.gw +
          " · " +
          money(hold.bank_after) +
          " starting bank + " +
          money(result.sales) +
          " from sales − " +
          money(result.purchases) +
          " for purchases leaves " +
          money(plan.bank_after) +
          "."
        );
      if (/^(hit|hits|worth a hit)$/.test(q))
        return (
          (gain + plan.hit).toFixed(2) +
          " projected points gained before hits, minus " +
          plan.hit +
          " in hits gives " +
          gain.toFixed(2) +
          " net points."
        );
      if (/^(captain|captaincy|who should i captain)$/.test(q))
        return plan.weeks
          .map((w) => "GW " + w.gw + " · " + playerName(w.captain))
          .join(" / ");
      if (/^(should i hold|hold|what if i hold|gain|why|explain)$/.test(q))
        return $("strategy").textContent;
      return $("autohelp").textContent;
    }
    const target = q.match(/^(?:what about|why not|compare|how about) (.+)$/);
    if (target) {
      const name = target[1];
      const found = /^(?:the )?runner[- ]up$/.test(name)
        ? rows.slice(1, 2)
        : rows.filter((r) =>
            [r.name.toLowerCase(), String(r.id), "#" + r.id].includes(name),
          );
      if (found.length !== 1)
        return "Choose a unique player from this shortlist. Use the #ID shown in the player list.";
      selectPlayer(found[0]);
      if (focus.id === best.id) return result.explanation;
      const margin = best.score - focus.score;
      const lead =
        margin > 0
          ? " trails " +
            playerName(best.id) +
            " by " +
            margin.toFixed(3) +
            " projected points"
          : " ties " +
            playerName(best.id) +
            " on projected points. Ties use form, remaining cash and player ID";
      return (
        playerName(focus.id) +
        lead +
        ". Buying " +
        focus.name +
        " leaves " +
        money(focus.bank_after) +
        " compared with " +
        money(best.bank_after) +
        " for " +
        best.name +
        "."
      );
    }
    if (/^(?:should i hold|hold|what if i hold|gain|is it worth it)$/.test(q)) {
      const gain = focus.gain;
      return (
        "Buying " +
        playerName(focus.id) +
        " changes the XI and captain total by " +
        (gain > 0 ? "+" : "") +
        gain.toFixed(2) +
        " points over " +
        result.horizon +
        " GW after a " +
        focus.hit +
        "-point hit. " +
        (gain > 0
          ? "The projection favours the move."
          : gain < 0
            ? "The projection favours holding."
            : "The forecast is tied. Holding saves the transfer.")
      );
    }
    if (/^(?:bank|how much (?:is left|would i have left)|cost)$/.test(q))
      return (
        playerName(focus.id) +
        " costs " +
        money(focus.cost) +
        " and leaves " +
        money(focus.bank_after) +
        " in the bank."
      );
    if (/^(?:why|why this (?:player|move)|explain)$/.test(q)) {
      if (focus === best) return result.explanation;
      return reply("compare #" + focus.id);
    }
    if (/^(?:minutes|expected minutes|will they play)$/.test(q))
      return (
        playerName(focus.id) +
        " · " +
        (focus.profile.fixtures
          .map(
            (f) =>
              "GW " +
              f.gw +
              " vs " +
              data.teams[f.opponent] +
              " · " +
              Math.round(f.minutes) +
              " expected minutes",
          )
          .join(" / ") || "No scheduled fixtures in this window.") +
        " · Experimental estimate"
      );
    const a = focus.scenario;
    const first = "GW " + result.gw + " · " + playerName(focus.id) + " · ";
    if (/^(?:hits?|cost of (?:a |the )?hit|worth a hit)$/.test(q))
      return (
        first +
        (focus.gain + focus.hit).toFixed(2) +
        " projected points vs holding before the hit over " +
        result.horizon +
        " GW. Deduct " +
        focus.hit +
        " points for a net change of " +
        focus.gain.toFixed(2) +
        "."
      );
    if (/^(?:captain|captaincy|who should i captain)$/.test(q))
      return (
        first +
        "Captain " +
        playerName(a.captain) +
        " for an extra " +
        a.captain_bonus.toFixed(2) +
        " projected points. Holding would put the armband on " +
        playerName(a.captain_hold) +
        "."
      );
    if (/^(?:short vs long|horizons?|short term|long term)$/.test(q))
      return (
        first +
        "Net change vs holding is " +
        a.early_gain.toFixed(2) +
        " points this week and " +
        focus.gain.toFixed(2) +
        " over the selected " +
        result.horizon +
        " GW. Both include the hit once."
      );
    if (
      /^(?:cover|injury cover|risk|uncertainty|what if they miss out)$/.test(q)
    )
      return (
        first +
        "If ruled out before the deadline, reselecting the XI with zero points for this player changes the gain vs holding from " +
        a.early_gain.toFixed(2) +
        " to " +
        a.missed_gain.toFixed(2) +
        ". " +
        (a.cover_in.length ? "Cover from " + names(a.cover_in) + ". " : "") +
        "Captain " +
        playerName(a.cover_captain) +
        ". This is a scenario, not an injury probability."
      );
    if (/^(?:chip|chips|bench boost|triple captain)$/.test(q))
      return (
        first +
        "For this same squad, Triple Captain adds " +
        a.captain_bonus.toFixed(2) +
        " projected points and Bench Boost adds " +
        a.bench_points.toFixed(2) +
        ". Use Plan across deadlines to check availability and compare chip weeks."
      );
    return "I can compare a shortlisted player or check the bank, minutes and gain against holding. Try “Why not the runner-up?” followed by “Bank?”.";
  }
  $("followform").onsubmit = (e) => {
    e.preventDefault();
    const question = $("followtext").value;
    const line = node("section");
    line.append(node("b", question), node("p", reply(question)));
    answers.prepend(line);
    if (answers.children.length > 6) answers.lastChild.remove();
    $("followtext").value = "";
  };
}
const chipName = (chip) =>
  Array.from($("chip").options).find((option) => option.value === chip).text;

function showChipAdvice(comparison) {
  const box = $("chipAdvice");
  const strategy = comparison.chip_strategy;
  const plays = comparison.plan.weeks.filter((w) => w.chip);
  box.replaceChildren();
  box.hidden = !strategy && !plays.length;
  if (box.hidden) return;
  box.append(node("small", strategy ? "CHIP STRATEGY" : "CHIP SCENARIO"));
  if (!plays.length) {
    const summary = strategy.timed_out
      ? "Chip search timed out. Try fewer gameweeks."
      : !strategy.available
        ? "No chips available in this window."
        : "Save your chips for now.";
    box.append(node("b", summary));
  }
  for (const w of plays) {
    const bonus = signed(w.net + w.hit - w.projected, 2) + " projected pts";
    const detail = {
      triple: playerName(w.captain) + " · " + bonus + " over normal captaincy.",
      bench: names(w.bench) + " · " + bonus + " from the bench.",
      freehit: "Temporary squad. Your previous squad returns next week.",
      wildcard: "Rebuild without hits. Keep the new squad.",
    };
    const row = node("div");
    row.append(
      node("b", "GW " + w.gw + " · " + chipName(w.chip)),
      node("span", detail[w.chip]),
    );
    box.append(row);
  }
  if (!strategy) return;
  box.append(
    node("strong", signed(strategy.gain, 2) + " pts vs the no-chip plan"),
    node(
      "span",
      "After hits · " +
        strategy.no_chip_net.toFixed(2) +
        " → " +
        comparison.plan.net_points.toFixed(2) +
        " pts over the window.",
    ),
  );
  if (strategy.available && !strategy.timed_out)
    box.append(
      node(
        "span",
        "Saving a chip beyond this window is valued at " +
          strategy.chip_value +
          " pts, or 0 if it expires by the last week.",
      ),
    );
  if (!strategy.complete && !strategy.timed_out)
    box.append(node("span", "Time limit reached. A better plan may exist."));
}

function showWeeks(weeks, comparison) {
  const box = $("timeline");
  box.replaceChildren();
  for (const w of weeks) {
    const line = node("section");
    line.className = "weekrow";
    const chip = w.chip ? " · " + chipName(w.chip) : "";
    const header = node("div");
    header.className = "formtitle";
    header.append(
      node("b", "GW " + w.gw + chip),
      node("b", w.net.toFixed(2) + " pts"),
    );
    line.append(header);
    if (w.ins.length) {
      for (const [label, ids] of [
        ["Sell", w.outs],
        ["Buy", w.ins],
      ]) {
        const move = node("div");
        move.className = "weekmove";
        move.append(node("b", label), node("span", names(ids)));
        line.append(move);
      }
    } else line.append(node("strong", "Hold · No transfers"));
    line.append(
      node(
        "p",
        "Free transfers " +
          w.free +
          " → " +
          w.free_next +
          " · Hit " +
          w.hit +
          " pts · Next bank " +
          money(w.bank_next),
      ),
    );
    if (w.chip === "freehit")
      line.append(
        node("p", "Temporary squad. Your original squad returns next week."),
      );
    const team = node("details");
    team.append(
      node("summary", "Captain · " + playerName(w.captain)),
      node("p", "XI · " + names(w.xi)),
    );
    line.append(team);
    box.append(line);
  }
  if (comparison.planner === "joint")
    box.append(
      node(
        "p",
        "Joint plan over " +
          comparison.joint.candidates +
          " candidates · " +
          comparison.joint.net.toFixed(2) +
          " pts · " +
          (comparison.joint.optimal
            ? "optimal for this candidate pool and strategy."
            : "best found within the time limit" +
              (comparison.joint.gap != null
                ? " (within " + (100 * comparison.joint.gap).toFixed(1) + "%)."
                : ".")),
      ),
    );
  else
    box.append(
      node(
        "p",
        "Moves allowed now · " +
          comparison.totals[0].toFixed(2) +
          " pts" +
          (comparison.totals.length > 1
            ? " · Wait one week · " + comparison.totals[1].toFixed(2) + " pts"
            : ""),
      ),
    );
  if (comparison.joint && comparison.planner !== "joint")
    box.append(
      node(
        "p",
        "Joint search · " +
          comparison.joint.candidates +
          " candidates · " +
          comparison.joint.net.toFixed(2) +
          " pts. Selected " +
          comparison.selected +
          " plan.",
      ),
    );
  if (comparison.stress)
    box.append(node("p", "Includes a £0.1m rise in future purchase prices."));
}

function setupTimeline(result) {
  const auto = result.out === null;
  const weeks = result.comparison.plan.weeks;
  const selectedWeek = Number($("chipweek").value);
  $("chipweek").replaceChildren(
    ...weeks.map((w) => new Option("GW " + w.gw, w.gw)),
  );
  if (weeks.some((w) => w.gw === selectedWeek))
    $("chipweek").value = selectedWeek;
  $("weektitle").textContent = auto
    ? "Week-by-week transfer plan"
    : "Explore a whole-squad plan";
  $("weekhint").textContent = auto
    ? "Up to " +
      result.limit +
      " transfer" +
      (result.limit === 1 ? "" : "s") +
      " per week, except on a Wildcard or Free Hit. Each week carries forward your bank and free transfers."
    : "Compare future transfers for the whole squad without requiring the selected sale.";
  $("chip").querySelector('[value="auto"]').hidden =
    !auto || $("chipvalue").disabled;
  function syncScenario() {
    const recommend = $("chip").value === "auto";
    $("chipweek").disabled = recommend || !$("chip").value;
    $("joint").disabled = result.horizon > 4 || recommend;
    if ($("joint").disabled) $("joint").checked = false;
  }
  $("scenarioStatus").textContent = "";
  $("simulate").textContent = auto ? "Update weekly plan" : "Compare timelines";
  if (auto) showWeeks(weeks, result.comparison);
  else $("timeline").replaceChildren();
  let requestNumber = 0;
  const version = revision;
  $("simulate").disabled = false;
  syncScenario();
  $("future").onchange = () => {
    requestNumber++;
    $("simulate").disabled = false;
    syncScenario();
    $("scenarioStatus").textContent =
      "Settings changed. Apply them to update the plan.";
  };
  $("simulate").onclick = async () => {
    const request = ++requestNumber;
    $("simulate").disabled = true;
    $("scenarioStatus").textContent = "Comparing decisions across deadlines…";
    try {
      const response = await post(auto ? "/advise" : "/timeline", {
        squad: readSquad(),
        horizon: result.horizon,
        limit: result.limit,
        chip: $("chip").value || null,
        chip_gw: $("chipweek").disabled ? null : Number($("chipweek").value),
        chip_value: Number($("chipvalue").value),
        stress: $("stress").checked,
        joint: $("joint").checked,
      });
      const outcome = await response.json();
      if (version !== revision || request !== requestNumber) return;
      if (!response.ok) throw new Error(outcome.error);
      if (auto) render(outcome);
      else {
        showWeeks(outcome.plan.weeks, outcome);
        $("timeline").prepend(
          node(
            "b",
            "Selected plan · " +
              outcome.plan.net.toFixed(2) +
              " pts vs " +
              outcome.hold.toFixed(2) +
              " for holding without chips",
          ),
        );
      }
      $("scenarioStatus").textContent = "Weekly plan updated.";
      $("weektitle").scrollIntoView({ block: "start" });
    } catch (err) {
      if (version === revision && request === requestNumber)
        $("scenarioStatus").textContent = err.message;
    } finally {
      if (version === revision && request === requestNumber)
        $("simulate").disabled = false;
    }
  };
}
function render(result) {
  setupTimeline(result);
  const best = result.options[0];
  const auto = result.out === null;
  const { plan, hold, gain } = result.comparison;
  const count = plan.ins.length;
  const chosen = auto ? result.comparison : result.forced_comparison;
  showChipAdvice(result.comparison);
  $("shortlist").hidden = auto;
  $("moves").replaceChildren();
  $("moves").hidden = !auto || !count;
  if (auto && count) {
    for (const [label, ids] of [
      ["Sell", plan.outs],
      ["Buy", plan.ins],
    ]) {
      const row = node("div");
      row.append(node("b", label), node("span", names(ids)));
      $("moves").append(row);
    }
  }
  $("alerts").hidden = !result.alerts.length;
  $("alerts").replaceChildren(
    node("b", "Squad availability"),
    ...result.alerts.map((a) => node("p", playerName(a.id) + " · " + a.news)),
  );
  lineupView(result);
  $("results").hidden = false;
  $("label").textContent =
    (auto ? "WHOLE SQUAD · GW " + result.gw : "REQUIRED SALE") +
    " · " +
    result.horizon +
    " GW WINDOW";
  const first = plan.weeks && plan.weeks[0];
  $("headline").textContent = auto
    ? count
      ? "Make " + count + (count === 1 ? " transfer" : " transfers")
      : first && first.free_next > first.free
        ? "Save your free transfer"
        : "Hold this week"
    : best
      ? byId[result.out].web_name + " → " + best.name
      : "No eligible move";
  if (auto && first.chip)
    $("headline").textContent =
      "Play " +
      chipName(first.chip) +
      (count ? " · " + count + (count === 1 ? " transfer" : " transfers") : "");
  $("reason").textContent =
    (best && best.gain <= 0
      ? "Holding projects at least as many points. If you need to sell, the top replacement follows. "
      : "") + result.explanation;
  $("evidence").hidden = !(result.model_reason || result.rule_reason);
  $("evidence").textContent = result.model_reason
    ? "Verified model evidence · " + result.model_reason
    : "Rule-based comparison · " + (result.rule_reason || "");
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
        (auto && count
          ? " · " + names(plan.outs) + " → " + names(plan.ins)
          : "") +
        (chosen
          ? " · " +
            money(chosen.plan.bank_after) +
            " left · " +
            (auto && chosen.gain_now !== undefined
              ? signed(chosen.gain_now) + " pts this GW vs hold"
              : signed(chosen.gain) + " pts vs hold")
          : ""),
    ),
  );
  if ($("past").children.length > 10) $("past").lastChild.remove();
  remember();
  $("stats").replaceChildren();
  if (chosen) {
    const gain = chosen.gain;
    // Lead with the decision being made now. The window total covers transfers in
    // later weeks that the manager is not committing to yet, so it is labelled as such.
    const moves = chosen.moves ?? count;
    const window =
      result.horizon +
      "-GW plan · " +
      moves +
      (moves === 1 ? " transfer" : " transfers") +
      (plan.hit ? " · " + plan.hit + " hit pts" : "");
    const stats = auto
      ? [
          ...(chosen.gain_now !== undefined
            ? [[signed(chosen.gain_now), "This GW vs hold"]]
            : []),
          [signed(gain), window],
          [money(plan.bank_after), "Bank after GW " + result.gw],
        ]
      : [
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
  result.options.slice(0, 10).forEach((r) => {
    const tr = node("tr"),
      td = node("td"),
      button = node("button", playerName(r.id));
    button.title = "#" + r.id;
    td.append(button);
    tr.append(td);
    for (const value of [
      money(r.cost),
      money(r.bank_after),
      r.form.toFixed(1),
      r.xg.toFixed(2),
      r.score.toFixed(2),
      (r.gain >= 0 ? "+" : "") + r.gain.toFixed(2),
    ])
      tr.append(node("td", value));
    $("rows").append(tr);
  });
  setupFollowup(result);
  const action = plan.ins.length
    ? "Sell " + names(plan.outs) + ". Buy " + names(plan.ins) + "."
    : "Hold the current squad.";
  $("strategy").textContent =
    (auto ? "Across " + result.horizon + " GW · " : action + " ") +
    "Projected " +
    plan.net_points.toFixed(2) +
    " points after " +
    plan.hit +
    " hit points, versus " +
    hold.net_points.toFixed(2) +
    " for holding (" +
    (gain >= 0 ? "+" : "") +
    gain.toFixed(2) +
    (auto ? ")." : "). This plan can sell any player.");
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
  const recommend = !$("chipvalue").disabled;
  status(
    recommend
      ? "Comparing chip schedules with a no-chip plan. This can take a few seconds…"
      : squad.mode === "auto"
        ? "Planning transfers and lineups for each gameweek…"
        : "Comparing legal moves and starting lineups…",
  );
  $("results").hidden = true;
  try {
    const res = await post("/advise", {
      squad,
      question: $("ask").disabled ? "" : $("ask").value.trim(),
      out: squad.out,
      horizon: Number($("weeks").value),
      limit: Number($("limit").value),
      chip: recommend ? "auto" : null,
      chip_value: Number($("chipvalue").value),
    });
    const result = await res.json();
    if (current !== revision) return;
    if (!res.ok) throw new Error(result.error);
    $("weeks").value = result.horizon;
    if (result.out !== null)
      [...$("squad").children].forEach(
        (row) =>
          (row.firstChild.checked =
            Number(row.children[1].value) === result.out),
      );
    $("ask").value = "";
    $("chip").value = recommend ? "auto" : "";
    $("stress").checked = false;
    $("joint").checked = false;
    $("future").open = false;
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
    ". Forecasts use minutes, points, form, availability and fixture difficulty. Whole-squad mode plans transfers each gameweek using today’s forecasts. Use the weekly plan options to test chip and price scenarios. No automatic substitutions or account changes.";
  $("edit").onclick = () => $("bank").focus();
  if (data.demo) {
    $("stamp").textContent = "OFFLINE DEMO · GW " + data.gw;
    $("season").textContent = "FICTIONAL PLAYERS AND FIXTURES";
    document.querySelector(".import").hidden = true;
  } else if (new Date(data.deadline) <= new Date()) {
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
  $("lookup").onsubmit = async (e) => {
    e.preventDefault();
    const current = ++revision;
    status("Reading public picks…");
    try {
      const response = await post("/team", { entry: Number($("entry").value) });
      const squad = await response.json();
      if (current !== revision) return;
      if (!response.ok) throw new Error(squad.error);
      loadSquad(squad, "PUBLIC PICKS");
    } catch (err) {
      if (current === revision) status(err.message);
    }
  };
  $("chipvalue").value = data.chip_value;
  $("recommend").onchange = () => {
    if ($("recommend").checked) $("chipSettings").open = true;
    setMode();
  };
  $("mode").onchange = setMode;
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
  try {
    const saved = localStorage.getItem(historyKey());
    if (saved) {
      $("remember").checked = true;
      for (const label of JSON.parse(saved).slice(0, 10))
        $("past").append(node("p", label));
    }
  } catch {
    $("remember").checked = false;
  }
  $("remember").onchange = remember;
  $("clear").onclick = () => {
    $("past").replaceChildren();
    $("remember").checked = false;
    remember();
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
