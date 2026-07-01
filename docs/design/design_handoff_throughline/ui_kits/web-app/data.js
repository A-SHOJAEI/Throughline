/* Throughline — web app UI kit · mock data
   Modeled on the real backend entities (Activity, Relationship, BaselineVersion,
   ForecastVersion, DCMA HealthReport, Narrative). Numbers are illustrative. */
window.TL = window.TL || {};

window.TL.project = {
  name: "Riverside Medical Center — Tower B",
  code: "RMC-TWB",
  client: "Riverside Health System",
  dataDate: "2026-05-28",
  baselineFinish: "2026-08-03",
  status: "active",
  baseline: { id: "BL-04", label: "Baseline 4 (rev C)", locked: true, approvals: 3 },
  activitiesTotal: 1284,
  forecast: {
    p10: "2026-08-04", p50: "2026-08-09", p80: "2026-08-14", p90: "2026-08-20",
    baseline: "2026-08-03",
    slipWd: 9,            // working days P80 vs baseline
    spiT: 0.94, cpiE: 0.97, esWd: -6,
    iterations: 10000, distribution: "Beta-PERT", correlated: true,
    updatedFrom: "Capture 2026-05-28 · Zone L3-A",
  },
};

// P10..P90 finish "fan" sample points (days offset from baseline) for the chart
window.TL.fan = [
  { p: "P10", off: 1, date: "Aug 04" },
  { p: "P50", off: 6, date: "Aug 09" },
  { p: "P80", off: 11, date: "Aug 14" },
  { p: "P90", off: 17, date: "Aug 20" },
];

// Driver attribution — what is pushing the P80 (tornado). criticality index + contribution (wd)
window.TL.drivers = [
  { id: "A1180", name: "Erect structural frame · L3–L5", trade: "Structure", cat: "--cat-1", ci: 0.74, contrib: 5.2 },
  { id: "A1240", name: "MEP rough-in · L2–L3", trade: "MEP", cat: "--cat-2", ci: 0.51, contrib: 2.4 },
  { id: "A1310", name: "Curtain wall install · L1–L2", trade: "Envelope", cat: "--cat-6", ci: 0.33, contrib: 1.1 },
  { id: "A1402", name: "Elevator hoistway fit-out", trade: "MEP", cat: "--cat-2", ci: 0.22, contrib: 0.6 },
  { id: "A1520", name: "Level 4 slab pour & cure", trade: "Concrete", cat: "--cat-5", ci: 0.18, contrib: 0.4 },
];

// Activity table / Gantt rows. start/dur are % offsets across the visible window for the bar.
window.TL.activities = [
  { id: "A1100", wbs: "1.3.2", name: "Foundations & grade beams", trade: "Concrete", cat: "--cat-5", start: 0, dur: 12, pct: 100, tf: 0, crit: false, status: "done", dates: ["02 Mar", "20 Mar"], dur_d: 14, rel: "FS" },
  { id: "A1150", wbs: "1.4.1", name: "Erect structural frame · L1–L2", trade: "Structure", cat: "--cat-1", start: 12, dur: 14, pct: 100, tf: 0, crit: false, status: "done", dates: ["23 Mar", "10 Apr"], dur_d: 18, rel: "FS" },
  { id: "A1180", wbs: "1.4.2", name: "Erect structural frame · L3–L5", trade: "Structure", cat: "--cat-1", start: 26, dur: 20, pct: 46, tf: -4, crit: true, status: "active", dates: ["13 Apr", "29 May"], dur_d: 32, rel: "FS" },
  { id: "A1240", wbs: "2.1.1", name: "MEP rough-in · L2–L3", trade: "MEP", cat: "--cat-2", start: 40, dur: 18, pct: 22, tf: 3, crit: false, status: "active", dates: ["12 May", "18 Jun"], dur_d: 26, rel: "SS" },
  { id: "A1310", wbs: "3.2.1", name: "Curtain wall install · L1–L2", trade: "Envelope", cat: "--cat-6", start: 52, dur: 16, pct: 8, tf: 6, crit: false, status: "active", dates: ["28 May", "02 Jul"], dur_d: 24, rel: "FS" },
  { id: "A1402", wbs: "2.3.4", name: "Elevator hoistway fit-out", trade: "MEP", cat: "--cat-2", start: 58, dur: 14, pct: 0, tf: 5, crit: false, status: "todo", dates: ["18 Jun", "16 Jul"], dur_d: 20, rel: "FS" },
  { id: "A1520", wbs: "1.4.3", name: "Level 4 slab pour & cure", trade: "Concrete", cat: "--cat-5", start: 46, dur: 8, pct: 30, tf: 1, crit: true, status: "active", dates: ["29 May", "11 Jun"], dur_d: 9, rel: "FS" },
  { id: "A1610", wbs: "4.1.2", name: "Interior framing & drywall · L1", trade: "Finishes", cat: "--cat-3", start: 66, dur: 18, pct: 0, tf: 12, crit: false, status: "todo", dates: ["08 Jul", "12 Aug"], dur_d: 26, rel: "FS" },
  { id: "A1700", wbs: "2.4.1", name: "Mechanical equipment set — penthouse", trade: "MEP", cat: "--cat-2", start: 60, dur: 10, pct: 0, tf: 0, crit: true, status: "todo", dates: ["22 Jun", "10 Jul"], dur_d: 14, rel: "FS" },
  { id: "A1850", wbs: "5.1.1", name: "Commissioning & turnover", trade: "Commissioning", cat: "--cat-8", start: 86, dur: 12, pct: 0, tf: 0, crit: true, status: "todo", dates: ["28 Jul", "14 Aug"], dur_d: 16, rel: "FS", milestone: false },
  { id: "M-SUB", wbs: "5.2", name: "Substantial completion", trade: "Milestone", cat: "--cat-1", start: 98, dur: 0, pct: 0, tf: 0, crit: true, status: "todo", dates: ["14 Aug", "14 Aug"], dur_d: 0, rel: "FS", milestone: true },
];

// DCMA-14 results (names + thresholds mirror dcma.py THRESHOLDS exactly)
window.TL.dcma = {
  passed: false, passCount: 11, total: 14,
  checks: [
    { n: 1, key: "logic", label: "Logic", value: "1.8%", thr: "≤ 5%", pass: true, detail: "23 of 1284 activities missing a predecessor or successor" },
    { n: 2, key: "leads", label: "Leads (negative lag)", value: "0%", thr: "= 0%", pass: true, detail: "No negative lags present" },
    { n: 3, key: "lags", label: "Lags", value: "3.1%", thr: "≤ 5%", pass: true, detail: "41 relationships carry a positive lag" },
    { n: 4, key: "relationship_types", label: "Relationship types (FS)", value: "92%", thr: "≥ 90%", pass: true, detail: "92% finish-to-start; 8% SS/FF/SF" },
    { n: 5, key: "hard_constraints", label: "Hard constraints", value: "2.4%", thr: "≤ 5%", pass: true, detail: "31 activities use MSO/MFO/SNLT/FNLT" },
    { n: 6, key: "high_float", label: "High float (> 44 wd)", value: "7.2%", thr: "≤ 5%", pass: false, detail: "92 activities exceed 44 working days of total float" },
    { n: 7, key: "negative_float", label: "Negative float", value: "0.9%", thr: "= 0%", pass: false, detail: "12 activities carry negative total float — driven by the L3–L5 frame" },
    { n: 8, key: "high_duration", label: "High duration (> 44 wd)", value: "1.1%", thr: "≤ 5%", pass: true, detail: "14 activities exceed 44 working days" },
    { n: 9, key: "invalid_dates", label: "Invalid dates", value: "0", thr: "= 0", pass: true, detail: "No forecast-in-past or actual-in-future dates" },
    { n: 10, key: "resources", label: "Resourced", value: "100%", thr: "= 100%", pass: true, detail: "All activities carry a resource assignment" },
    { n: 11, key: "missed_tasks", label: "Missed tasks", value: "6.4%", thr: "≤ 5%", pass: false, detail: "82 tasks due by the status date are not complete" },
    { n: 12, key: "cpli", label: "CPLI", value: "0.93", thr: "≥ 0.95", pass: false, detail: "Critical Path Length Index below threshold — path is compressing" },
    { n: 13, key: "bei", label: "BEI", value: "0.97", thr: "≥ 0.95", pass: true, detail: "Baseline Execution Index — 97% of due tasks completed" },
    { n: 14, key: "critical_path_test", label: "Critical-path test", value: "Pass", thr: "Continuous", pass: true, detail: "Continuous critical path from open start to substantial completion" },
  ],
  gao: [
    { key: "comprehensive", label: "Comprehensive", pass: true, of: "Logic · Resourced" },
    { key: "well_constructed", label: "Well-constructed", pass: true, of: "Leads · Lags · Rel. types · Hard constraints" },
    { key: "credible", label: "Credible", pass: false, of: "Critical-path · CPLI · High float · Negative float" },
    { key: "controlled", label: "Controlled", pass: false, of: "BEI · Missed tasks · Invalid dates" },
  ],
};

// Evidence-cited narrative (mirrors narrative.py: method label, sections, claims, audit trail)
window.TL.narrative = {
  method: "AACE RP 29R-03 · MIP 3.7 (Modeled / Additive / Multiple-Base)",
  status: "awaiting_approval",
  hallucinationRate: 0.0,
  period: "Data date 28 May 2026 · vs. Baseline 4 (rev C)",
  sections: [
    { name: "Summary", prose: "The P80 forecast finish for Tower B moved to 14 Aug 2026, a slip of 9 working days against the approved baseline of 03 Aug 2026. The controlling delay is the structural frame on levels 3–5 [A1180], which carries −4 working days of total float and a 0.74 criticality index." },
    { name: "Cause", prose: "Frame erection productivity on L3–L5 fell to 0.81 of plan over the period, evidenced by the 28 May 2026 reality capture of zone L3-A [c-0231]. The shortfall traces to two RFIs on the level-4 connection detail [c-0188] that suspended crane picks for 4 working days." },
    { name: "Effect", prose: "Because L3–L5 frame is a predecessor to mechanical equipment set [A1700] and commissioning [A1850], the delay consumed the path's remaining float and now drives substantial completion. No baseline dates were altered; this is a forecast-only assessment." },
  ],
  claims: [
    { fact: "p80_slip_wd", value: "9", cite: "c-engine-sra" },
    { fact: "frame_ci", value: "0.74", cite: "c-engine-sra" },
    { fact: "frame_tf_wd", value: "−4", cite: "c-engine-cpm" },
    { fact: "productivity_ratio", value: "0.81", cite: "c-0231" },
    { fact: "rfi_suspension_wd", value: "4", cite: "c-0188" },
  ],
  evidence: [
    { id: "c-0231", kind: "Reality capture", label: "OpenSpace walk · Zone L3-A · 28 May 2026" },
    { id: "c-0188", kind: "RFI", label: "RFI-0188 — L4 moment connection detail" },
    { id: "c-engine-sra", kind: "Engine fact", label: "Monte Carlo SRA · 10,000 iters · run 2026-05-28" },
    { id: "c-engine-cpm", kind: "Engine fact", label: "CPM kernel · total float (working days)" },
  ],
  audit: [
    { node: "planner", detail: "Drafted variance question + method label" },
    { node: "retrieval", detail: "Retrieved 4 evidence chunks (RAG · hybrid BM25)" },
    { node: "draft", detail: "LLM drafted 3 sections, 5 claims" },
    { node: "validator", detail: "All claims reconcile · hallucination rate 0.0 · 0 writes" },
    { node: "human_approval", detail: "Pending your approval", pending: true },
  ],
};

// Optioneering scenarios (Pareto: makespan vs cost vs peak crew)
window.TL.scenarios = [
  { id: "S0", name: "Current forecast", makespan: 9, cost: 0, crew: 42, peak: 0, current: true },
  { id: "S1", name: "Add 2nd crane · L3–L5", makespan: -6, cost: 180, crew: 48, peak: 6, pareto: true },
  { id: "S2", name: "Night shift · frame only", makespan: -4, cost: 240, crew: 58, peak: 16, pareto: false },
  { id: "S3", name: "Resequence MEP ahead of envelope", makespan: -3, cost: -20, crew: 44, peak: 2, pareto: true },
  { id: "S4", name: "Stack finishes by zone", makespan: -1, cost: -60, crew: 40, peak: -2, pareto: true },
];

// ---- Network (logic diagram) -------------------------------------------------
// col = topological rank (x), row = vertical slot within the column (y).
window.TL.networkLayout = {
  "A1100": { col: 0, row: 1 },
  "A1150": { col: 1, row: 1 },
  "A1180": { col: 2, row: 1 },
  "A1240": { col: 3, row: 2 },
  "A1520": { col: 3, row: 0 },
  "A1310": { col: 4, row: 3 },
  "A1402": { col: 4, row: 2 },
  "A1700": { col: 4, row: 0 },
  "A1610": { col: 5, row: 2 },
  "A1850": { col: 5, row: 0 },
  "M-SUB": { col: 6, row: 0 },
};
// edges: predecessor -> successor, with relationship type + lag; crit marks the controlling path.
window.TL.relationships = [
  { from: "A1100", to: "A1150", type: "FS", lag: 0, crit: true },
  { from: "A1150", to: "A1180", type: "FS", lag: 0, crit: true },
  { from: "A1180", to: "A1520", type: "FS", lag: 0, crit: true },
  { from: "A1180", to: "A1240", type: "SS", lag: 2, crit: false },
  { from: "A1520", to: "A1700", type: "FS", lag: 0, crit: true },
  { from: "A1240", to: "A1402", type: "FS", lag: 0, crit: false },
  { from: "A1240", to: "A1310", type: "FS", lag: 0, crit: false },
  { from: "A1310", to: "A1610", type: "FS", lag: 0, crit: false },
  { from: "A1402", to: "A1610", type: "FS", lag: 0, crit: false },
  { from: "A1700", to: "A1850", type: "FS", lag: 0, crit: true },
  { from: "A1850", to: "M-SUB", type: "FS", lag: 0, crit: true },
];

// ---- Flowline / LBMS ---------------------------------------------------------
// locations bottom→top; tasks are sloped production lines across time (t: 0–100) × location index.
window.TL.locations = ["L1", "L2", "L3", "L4", "L5", "Penthouse"];
window.TL.flowlines = [
  { id: "A1100", name: "Foundations", trade: "Concrete", cat: "--cat-5", crit: false, done: true, pts: [[0, 0], [12, 0]] },
  { id: "A1150", name: "Frame L1–L2", trade: "Structure", cat: "--cat-1", crit: true, done: true, pts: [[12, 0], [26, 1]] },
  { id: "A1180", name: "Frame L3–L5", trade: "Structure", cat: "--cat-1", crit: true, pts: [[26, 2], [46, 4]] },
  { id: "A1520", name: "Slab L4 pour", trade: "Concrete", cat: "--cat-5", crit: true, pts: [[46, 3], [54, 3]] },
  { id: "A1240", name: "MEP rough-in L2–L3", trade: "MEP", cat: "--cat-2", crit: false, pts: [[40, 1], [58, 2]] },
  { id: "A1310", name: "Curtain wall L1–L2", trade: "Envelope", cat: "--cat-6", crit: false, pts: [[52, 0], [68, 1]] },
  { id: "A1700", name: "Mech set · Penthouse", trade: "MEP", cat: "--cat-2", crit: true, pts: [[60, 5], [70, 5]] },
  { id: "A1610", name: "Interior framing L1", trade: "Finishes", cat: "--cat-3", crit: false, pts: [[66, 0], [84, 1]] },
  { id: "A1850", name: "Commissioning", trade: "Commissioning", cat: "--cat-8", crit: true, pts: [[86, 0], [98, 5]] },
];

// ---- Flowline FULL (planned vs actual, collisions, continuity breaks) --------
// y = location index (0=L1 … 5=Penthouse). t: 0–100 across the project window.
// planned = solid sloped line; actual = observed progress to date (flatter = slipping).
window.TL.flowlinesFull = [
  { id: "A1150", name: "Frame", trade: "Structure", cat: "--cat-1", crit: true,
    planned: [[10, 0], [28, 2]], actual: [[10, 0], [28, 2]], done: true },
  { id: "A1180", name: "Frame", trade: "Structure", cat: "--cat-1", crit: true,
    planned: [[28, 2], [44, 5]], actual: [[28, 2], [46, 3.6]], break: false }, // actual flatter = slipping
  { id: "A1520", name: "Slab pours", trade: "Concrete", cat: "--cat-5", crit: true,
    planned: [[30, 2], [50, 5]], actual: [[30, 2], [46, 3.4]] },
  { id: "A1240", name: "MEP rough-in", trade: "MEP", cat: "--cat-2", crit: false,
    planned: [[38, 1], [40, 1], [44, 2], [62, 4]], actual: [[38, 1], [46, 1.8]], break: true }, // gap = continuity break
  { id: "A1310", name: "Curtain wall", trade: "Envelope", cat: "--cat-6", crit: false,
    planned: [[50, 0], [70, 3]], actual: [[50, 0], [46, 0]] },
  { id: "A1610", name: "Interior framing", trade: "Finishes", cat: "--cat-3", crit: false,
    planned: [[64, 0], [86, 4]], actual: null },
  { id: "A1700", name: "Mech set", trade: "MEP", cat: "--cat-2", crit: true,
    planned: [[60, 5], [72, 5]], actual: null },
  { id: "A1850", name: "Commissioning", trade: "Commissioning", cat: "--cat-8", crit: true,
    planned: [[84, 0], [98, 5]], actual: null },
];
// flagged problems the engine surfaces (not left for the eye)
window.TL.flowFlags = [
  { kind: "collision", t: 44, loc: 2, label: "Frame & MEP both in L3", detail: "Structure [A1180] and MEP [A1240] occupy L3 in the same window — crew-space conflict." },
  { kind: "break", t: 41, loc: 1, label: "MEP continuity break", detail: "MEP crew waits 6 wd between L2 and L3 — broken flow, idle crew." },
  { kind: "slip", t: 46, loc: 3.6, label: "Frame actual below plan", detail: "Frame production at 0.81 of planned slope — visible slippage on the critical line." },
];

// ---- Portfolio rollup (cross-project, read projection over snapshots) --------
window.TL.snapshots = ["2026-05-28", "2026-04-30", "2026-03-31"];
window.TL.portfolio = {
  asOf: "2026-05-28",
  summary: { projects: 7, atRisk: 3, exposureWd: 47, exposureUSD: 2.9, moversUp: 2, moversDown: 1 },
  // exposure by package (where delay concentrates)
  exposure: [
    { name: "Structure", cat: "--cat-1", wd: 19 },
    { name: "MEP", cat: "--cat-2", wd: 14 },
    { name: "Envelope", cat: "--cat-6", wd: 8 },
    { name: "Finishes", cat: "--cat-3", wd: 4 },
    { name: "Sitework", cat: "--cat-4", wd: 2 },
  ],
  projects: [
    { id: "RMC-TWB", name: "Riverside Medical — Tower B", rag: "amber", p80: "14 Aug 2026", milestone: "03 Aug 2026", slipWd: 9, exposureWd: 9, band: 16, drift: -3, prog: 46, conf: "ok", driver: "Structural frame L3–L5" },
    { id: "NTH-DC2", name: "Northgate Data Center 2", rag: "red", p80: "22 Nov 2026", milestone: "30 Sep 2026", slipWd: 38, exposureWd: 38, band: 22, drift: -8, prog: 31, conf: "ok", driver: "Switchgear procurement" },
    { id: "HBR-PH3", name: "Harbor Point — Phase 3", rag: "red", p80: "09 Mar 2027", milestone: "12 Jan 2027", slipWd: 41, exposureWd: 0, band: 44, drift: -5, prog: 12, conf: "low", driver: "Early — wide band, low confidence" },
    { id: "MDW-LOG", name: "Meadow Logistics Hub", rag: "amber", p80: "18 Jul 2026", milestone: "14 Jul 2026", slipWd: 3, exposureWd: 3, band: 9, drift: 2, prog: 64, conf: "ok", driver: "Tilt-wall sequencing" },
    { id: "CVC-LIB", name: "Civic Center Library", rag: "green", p80: "02 Oct 2026", milestone: "16 Oct 2026", slipWd: -10, exposureWd: 0, band: 7, drift: 4, prog: 58, conf: "ok", driver: "Ahead — finishes stacked" },
    { id: "ELM-K12", name: "Elm Street K-12 Renovation", rag: "green", p80: "21 Aug 2026", milestone: "28 Aug 2026", slipWd: -5, exposureWd: 0, band: 11, drift: 1, prog: 49, conf: "ok", driver: "On plan" },
    { id: "PRT-T4", name: "Port Terminal 4 Expansion", rag: "amber", p80: "05 Dec 2026", milestone: "01 Dec 2026", slipWd: 4, exposureWd: 4, band: 19, drift: -2, prog: 27, conf: "ok", driver: "Dredging weather window" },
  ],
};

// ---- Baseline-vs-current compare (from cpm.diff) -----------------------------
window.TL.diff = {
  baseline: "Baseline 4 (rev C)", baselineDate: "2026-02-12",
  current: "Current forecast", currentDate: "2026-05-28",
  summary: { added: 4, removed: 1, shifted: 23, logic: 6, duration: 8, constraint: 2, movedFinish: 3, movedCritical: 5 },
  // grouped by WBS branch
  groups: [
    { wbs: "1.4 — Superstructure", changes: [
      { id: "A1180", name: "Erect structural frame · L3–L5", type: "shift", detail: "Finish 12 May → 29 May", deltaWd: 12, movedFinish: true, movedCritical: true },
      { id: "A1180", name: "Erect structural frame · L3–L5", type: "duration", detail: "Duration 20 d → 32 d", deltaWd: 12, movedCritical: true },
      { id: "A1520", name: "Level 4 slab pour & cure", type: "logic", detail: "Added FS predecessor ← A1180", movedCritical: true },
    ]},
    { wbs: "2.x — MEP", changes: [
      { id: "A1240", name: "MEP rough-in · L2–L3", type: "shift", detail: "Start 28 Apr → 12 May", deltaWd: 10 },
      { id: "A1700", name: "Mechanical equipment set", type: "shift", detail: "Finish 26 Jun → 10 Jul", deltaWd: 10, movedFinish: true, movedCritical: true },
      { id: "A1455", name: "Temporary power tie-in", type: "added", detail: "New activity · 4 d", movedCritical: false },
    ]},
    { wbs: "3.x — Envelope", changes: [
      { id: "A1310", name: "Curtain wall install · L1–L2", type: "shift", detail: "Start 12 May → 28 May", deltaWd: 12 },
      { id: "A1318", name: "Storefront glazing — lobby", type: "removed", detail: "Removed · merged into A1310" },
      { id: "A1322", name: "Envelope SNLT constraint", type: "constraint", detail: "SNLT 30 Jun removed" },
    ]},
    { wbs: "5.x — Closeout", changes: [
      { id: "A1850", name: "Commissioning & turnover", type: "shift", detail: "Finish 28 Jul → 14 Aug", deltaWd: 13, movedFinish: true, movedCritical: true },
      { id: "M-SUB", name: "Substantial completion", type: "shift", detail: "Milestone 03 Aug → 14 Aug", deltaWd: 9, movedFinish: true, movedCritical: true },
    ]},
  ],
};
