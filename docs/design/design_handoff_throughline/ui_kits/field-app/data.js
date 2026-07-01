/* Throughline field app — mock data (superintendent review queue) */
window.TLF = {
  project: "Tower B · RMC-TWB",
  offline: true,
  pendingSync: 3,
  lookahead: [
    { id: "A1180", name: "Erect structural frame · L3–L5", trade: "Structure", cat: "--cat-1", crit: true, due: "today" },
    { id: "A1700", name: "Mechanical equipment set", trade: "MEP", cat: "--cat-2", crit: true, due: "in 3 wd" },
  ],
  queue: [
    { id: "d-231", activity: "A1180", name: "Erect structural frame · L3", zone: "Zone L3-A", trade: "Structure", cat: "--cat-1",
      pct: 46, conf: 0.62, capture: "28 May · 14:20", elements: 84, detected: 39,
      note: "AI confidence below the 0.75 review threshold — verify before it updates %-complete." },
    { id: "d-232", activity: "A1240", name: "MEP rough-in · L2 east", zone: "Zone L2-E", trade: "MEP", cat: "--cat-2",
      pct: 22, conf: 0.58, capture: "28 May · 14:31", elements: 142, detected: 31,
      note: "Overhead duct partially occluded in capture — coverage may be under-counted." },
    { id: "d-233", activity: "A1520", name: "Level 4 slab — formwork", zone: "Zone L4-C", trade: "Concrete", cat: "--cat-5",
      pct: 70, conf: 0.69, capture: "28 May · 14:46", elements: 26, detected: 18,
      note: "Possible rework flag: two bays show tolerance deviation > 3 cm." },
  ],
};
