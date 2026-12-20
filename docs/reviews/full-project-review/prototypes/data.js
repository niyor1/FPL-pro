// Fictional data for the review prototypes. Invented players and clubs, no real people or brands.
window.FPL_DEMO = {
  gw: 18,
  deadline: "2027-01-02T11:00:00Z",
  capturedHoursAgo: 3,
  bank: 0.4,
  ft: 1,
  weeks: [18, 19, 20, 21, 22],
  clubs: {
    ARK: "Arkwright", BRV: "Bramvale", CDR: "Cedar Rovers", DUN: "Dunmore",
    ELM: "Elmstead", FAL: "Falkirk Town", GRN: "Greyhaven", HTH: "Heath United",
  },
  // team strength: expected goals for (attack) when playing at home vs average opposition
  fixtures: {
    ARK: [["dun", 1], ["GRN", 3], ["hth", 2], ["ELM", 4], ["brv", 2]],
    BRV: [["FAL", 2], ["cdr", 3], ["DUN", 2], ["grn", 3], ["ARK", 4]],
    CDR: [["elm", 3], ["BRV", 2], ["fal", 2], ["HTH", 2], ["dun", 3]],
    DUN: [["ARK", 4], ["hth", 3], ["brv", 3], ["FAL", 2], ["CDR", 3]],
    ELM: [["CDR", 2], ["fal", 2], ["GRN", 3], ["ark", 5], ["hth", 3]],
    FAL: [["brv", 3], ["ELM", 3], ["CDR", 3], ["dun", 3], ["GRN", 2]],
    GRN: [["HTH", 2], ["ark", 4], ["elm", 3], ["BRV", 3], ["fal", 2]],
    HTH: [["grn", 3], ["DUN", 3], ["ARK", 4], ["cdr", 3], ["ELM", 2]],
  },
  squad: [
    { id: 1, name: "Okafor", club: "BRV", pos: "GK", price: 5.0, status: "fit", start: 0.98, xp: [4.1, 3.6, 4.0, 3.5, 3.9] },
    { id: 2, name: "Lindqvist", club: "HTH", pos: "GK", price: 4.0, status: "fit", start: 0.05, xp: [0.2, 0.2, 0.2, 0.2, 0.2] },
    { id: 3, name: "Marsh", club: "ARK", pos: "DEF", price: 6.0, status: "fit", start: 0.95, xp: [4.4, 3.8, 4.1, 3.0, 4.2] },
    { id: 4, name: "Duarte", club: "CDR", pos: "DEF", price: 5.1, status: "fit", start: 0.93, xp: [3.6, 4.0, 3.9, 3.7, 3.4] },
    { id: 5, name: "Achterberg", club: "ELM", pos: "DEF", price: 4.6, status: "fit", start: 0.9, xp: [3.9, 3.7, 3.3, 2.4, 3.1] },
    { id: 6, name: "Pellegrini", club: "GRN", pos: "DEF", price: 4.4, status: "fit", start: 0.88, xp: [3.4, 2.9, 3.2, 3.1, 3.6] },
    { id: 7, name: "Ward", club: "FAL", pos: "DEF", price: 4.0, status: "doubt", chance: 50, start: 0.45, xp: [1.4, 2.2, 2.6, 2.7, 2.8] },
    { id: 8, name: "Kanté-Rowe", club: "ARK", pos: "MID", price: 10.2, status: "fit", start: 0.97, xp: [7.2, 6.1, 6.6, 5.4, 6.4] },
    { id: 9, name: "Silva Neto", club: "GRN", pos: "MID", price: 8.1, status: "fit", start: 0.94, xp: [5.6, 4.7, 5.0, 4.9, 5.3] },
    { id: 10, name: "Brennan", club: "DUN", pos: "MID", price: 6.4, status: "fit", start: 0.9, xp: [4.2, 4.6, 4.4, 4.9, 4.5] },
    { id: 11, name: "Haddad", club: "BRV", pos: "MID", price: 5.2, status: "injured", news: "Hamstring · back 9 Jan", start: 0.0, xp: [0.0, 0.0, 1.6, 2.9, 3.6] },
    { id: 12, name: "Ostrowski", club: "HTH", pos: "MID", price: 4.6, status: "fit", start: 0.6, xp: [2.6, 2.8, 2.5, 2.9, 2.8] },
    { id: 13, name: "Mbeki", club: "CDR", pos: "FWD", price: 14.8, status: "fit", start: 0.97, xp: [6.9, 7.4, 7.1, 6.6, 6.0] },
    { id: 14, name: "Thorne", club: "ELM", pos: "FWD", price: 7.5, status: "fit", start: 0.92, xp: [5.0, 5.2, 4.8, 3.6, 4.4] },
    { id: 15, name: "Quigley", club: "FAL", pos: "FWD", price: 4.5, status: "fit", start: 0.3, xp: [1.2, 1.3, 1.2, 1.1, 1.4] },
  ],
  market: [
    { id: 21, name: "Ferreira", club: "DUN", pos: "MID", price: 5.3, status: "fit", start: 0.93, xp: [5.1, 4.6, 4.9, 5.3, 4.7], own: 14 },
    { id: 22, name: "Novak", club: "GRN", pos: "MID", price: 5.0, status: "fit", start: 0.91, xp: [4.8, 4.2, 4.5, 4.6, 5.0], own: 6 },
    { id: 23, name: "Adeyemi", club: "FAL", pos: "DEF", price: 4.5, status: "fit", start: 0.94, xp: [3.3, 3.6, 3.7, 3.5, 4.0], own: 9 },
    { id: 24, name: "Castellano", club: "HTH", pos: "FWD", price: 6.6, status: "fit", start: 0.95, xp: [5.6, 4.9, 4.4, 5.0, 5.8], own: 21 },
    { id: 25, name: "Ivanova", club: "ELM", pos: "MID", price: 7.0, status: "fit", start: 0.96, xp: [5.4, 5.0, 4.6, 3.8, 4.5], own: 31 },
  ],
  // Precomputed solver outputs for three strategies (what a joint MILP would return).
  scenarios: {
    recommended: {
      label: "Recommended", note: "Uses transfers only when worth more than a saved one (FT value 1.5).",
      total: 6.2, range: [-3, 14], beatHold: 0.64,
      weeks: [
        { gw: 18, outs: [11], ins: [21], gain: 1.9, ft: [1, 1], hit: 0, cap: 8, vice: 13, chip: null, why: "Haddad is out until 9 Jan (0 xP for 2 GWs). Ferreira: 93% to start, two home fixtures in three weeks." },
        { gw: 19, outs: [], ins: [], gain: 0, ft: [1, 2], hit: 0, cap: 13, vice: 8, chip: null, why: "Best move adds +0.8 over 4 GWs, less than a banked transfer (1.5). Roll." },
        { gw: 20, outs: [7], ins: [23], gain: 1.6, ft: [2, 2], hit: 0, cap: 13, vice: 8, chip: null, why: "Ward has been a doubt for 3 weeks (45% start). Adeyemi starts 94%." },
        { gw: 21, outs: [], ins: [], gain: 1.4, ft: [2, 3], hit: 0, cap: 8, vice: 13, chip: "Bench Boost?", why: "Bench projects 7.1 xP this week. Consider Bench Boost (shown as an option, not forced)." },
        { gw: 22, outs: [15], ins: [24], gain: 1.3, ft: [3, 3], hit: 0, cap: 13, vice: 8, chip: null, why: "Upgrade the third forward ahead of a good run of fixtures." },
      ],
    },
    roll: {
      label: "Roll this week", note: "Save the free transfer now, act next week with 2 FTs.",
      total: 4.9, range: [-4, 12], beatHold: 0.58,
      weeks: [
        { gw: 18, outs: [], ins: [], gain: 0, ft: [1, 2], hit: 0, cap: 8, vice: 13, chip: null, why: "Keep flexibility. Haddad sits on the bench this week." },
        { gw: 19, outs: [11, 7], ins: [21, 23], gain: 2.7, ft: [2, 1], hit: 0, cap: 13, vice: 8, chip: null, why: "Two moves in one week without a hit." },
        { gw: 20, outs: [], ins: [], gain: 0.9, ft: [1, 2], hit: 0, cap: 13, vice: 8, chip: null, why: "Hold." },
        { gw: 21, outs: [], ins: [], gain: 0.8, ft: [2, 3], hit: 0, cap: 8, vice: 13, chip: null, why: "Hold." },
        { gw: 22, outs: [15], ins: [24], gain: 0.5, ft: [3, 3], hit: 0, cap: 13, vice: 8, chip: null, why: "Forward upgrade." },
      ],
    },
    aggressive: {
      label: "Aggressive (−4)", note: "Two moves now including a hit. Higher ceiling, worse expected value.",
      total: 5.1, range: [-9, 18], beatHold: 0.55,
      weeks: [
        { gw: 18, outs: [11, 15], ins: [21, 24], gain: 0.4, ft: [1, 1], hit: 4, cap: 8, vice: 13, chip: null, why: "Hit pays back only if Castellano returns more than 4 points over the window." },
        { gw: 19, outs: [], ins: [], gain: 1.2, ft: [1, 2], hit: 0, cap: 13, vice: 8, chip: null, why: "Hold." },
        { gw: 20, outs: [7], ins: [23], gain: 1.4, ft: [2, 2], hit: 0, cap: 13, vice: 8, chip: null, why: "Defensive fix." },
        { gw: 21, outs: [], ins: [], gain: 1.1, ft: [2, 3], hit: 0, cap: 8, vice: 13, chip: null, why: "Hold." },
        { gw: 22, outs: [], ins: [], gain: 1.0, ft: [3, 4], hit: 0, cap: 13, vice: 8, chip: null, why: "Hold." },
      ],
    },
  },
};
window.FPL_DEMO.player = (id) =>
  window.FPL_DEMO.squad.concat(window.FPL_DEMO.market).find((p) => p.id === id);
