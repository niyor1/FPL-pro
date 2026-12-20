// Shared helpers for the prototypes (fictional data only).
(function () {
  const D = window.FPL_DEMO;
  const P = (id) => D.player(id);
  const fmt = (x, d = 1) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(d);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // Apply a scenario's transfers up to and including week index w.
  function squadAt(scn, w) {
    let ids = D.squad.map((p) => p.id);
    for (let i = 0; i <= w; i++) {
      const wk = scn.weeks[i];
      ids = ids.map((id) => {
        const k = wk.outs.indexOf(id);
        return k >= 0 ? wk.ins[k] : id;
      });
    }
    return ids.map(P);
  }

  // Greedy XI: exact for FPL formation bounds (see 04 §1).
  function lineup(players, w) {
    const min = { GK: 1, DEF: 3, MID: 2, FWD: 1 }, max = { GK: 1, DEF: 5, MID: 5, FWD: 3 };
    const by = (a, b) => b.xp[w] - a.xp[w];
    const xi = [], used = new Set(), cnt = { GK: 0, DEF: 0, MID: 0, FWD: 0 };
    for (const pos of Object.keys(min)) {
      players.filter((p) => p.pos === pos).sort(by).slice(0, min[pos]).forEach((p) => { xi.push(p); used.add(p.id); cnt[pos]++; });
    }
    for (const p of players.filter((p) => !used.has(p.id) && p.pos !== "GK").sort(by)) {
      if (xi.length >= 11) break;
      if (cnt[p.pos] < max[p.pos]) { xi.push(p); used.add(p.id); cnt[p.pos]++; }
    }
    const bench = players.filter((p) => !used.has(p.id)).sort((a, b) => (a.pos === "GK") - (b.pos === "GK") || by(a, b));
    return { xi, bench };
  }

  function countdown() {
    const ms = new Date(D.deadline) - new Date();
    if (ms <= 0) return "deadline passed (demo)";
    const d = Math.floor(ms / 864e5), h = Math.floor((ms % 864e5) / 36e5);
    return `${d}d ${h}h left`;
  }

  function statusChip(p) {
    if (p.status === "injured") return `<span class="chip loss">Out${p.news ? " · " + esc(p.news) : ""}</span>`;
    if (p.status === "doubt") return `<span class="chip warn">${p.chance}% chance</span>`;
    return "";
  }

  function rangeBar(lo, hi, mid) {
    const a = -10, b = 20, pct = (x) => ((x - a) / (b - a)) * 100;
    return `<div class="rangebar" role="img" aria-label="Likely range ${lo} to ${hi}, central ${mid}">
      <b style="left:${pct(0)}%"></b><span style="left:${pct(lo)}%;width:${pct(hi) - pct(lo)}%"></span><i style="left:${pct(mid)}%"></i></div>
      <div class="row small muted" style="justify-content:space-between"><span>${fmt(lo, 0)}</span><span>0 = hold</span><span>${fmt(hi, 0)}</span></div>`;
  }

  function pitch(scn, w, opts = {}) {
    const wk = scn.weeks[w];
    const { xi, bench } = lineup(squadAt(scn, w), w);
    const ins = new Set(scn.weeks.slice(0, w + 1).flatMap((x) => x.ins));
    const card = (p) => `<button class="pp ${ins.has(p.id) ? "in" : ""}" data-pid="${p.id}" title="${esc(p.name)} · ${D.clubs[p.club]}">
        ${p.id === wk.cap ? '<span class="badge">C</span>' : p.id === wk.vice ? '<span class="badge v">V</span>' : ""}
        <strong>${esc(p.name)}</strong>${p.club} · ${p.xp[w].toFixed(1)}${p.status !== "fit" ? " ⚠" : ""}</button>`;
    const rows = ["GK", "DEF", "MID", "FWD"].map((pos) => `<div class="line">${xi.filter((p) => p.pos === pos).map(card).join("")}</div>`).join("");
    return `<div class="pitch" aria-label="Starting XI for GW${D.weeks[w]}">${rows}
      <div class="bench" aria-label="Bench in order">${bench.map(card).join("")}</div></div>
      ${opts.caption === false ? "" : `<p class="small muted">IN players outlined in green · ⚠ = flagged · numbers are projected points for GW${D.weeks[w]}</p>`}`;
  }

  function moveText(wk) {
    if (!wk.outs.length) return "Roll the free transfer";
    return wk.outs.map((o, i) => `${esc(P(o).name)} → ${esc(P(wk.ins[i]).name)}`).join(", ");
  }

  function themeToggle(btn) {
    btn.addEventListener("click", () => {
      const r = document.documentElement;
      const dark = r.dataset.theme ? r.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
      r.dataset.theme = dark ? "light" : "dark";
      btn.textContent = dark ? "Dark" : "Light";
    });
  }

  window.UI = { D, P, fmt, esc, squadAt, lineup, countdown, statusChip, rangeBar, pitch, moveText, themeToggle };
})();
