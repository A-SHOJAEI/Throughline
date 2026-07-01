/** Engine-shaped fixtures mirroring the API serializers in scheduling_platform/api.py — the same
 * shapes the typed client returns, so a screen bound to these is bound to the real contract. */
import type { Client } from "../src/lib/api";
import type {
  Baseline,
  CompareOut,
  CpmResult,
  FlowlineOut,
  ForecastResult,
  Metrics,
  NarrativeOut,
  PortfolioOut,
  RelationshipOut,
  ReviewItem,
  ScenarioResult,
  StatusPeriod,
} from "../src/lib/types";

export const METRICS: Metrics = {
  pv: 8, ev: 5, ac: 5, bac: 8, sv: -3, cv: 0, spi: 0.625, cpi: 1.0, eac: 8,
  es: 4.2, sv_t: -1.8, spi_t: 0.86, ieac_t: 9.3,
  provenance: { engine: "scheduling_platform.evm", ev_source: "physical-progress" },
};

export const NARRATIVE_AWAITING: NarrativeOut = {
  status: "awaiting_approval",
  approver: null,
  method: "AACE RP 29R-03 MIP 3.7",
  sections: [
    { name: "summary", prose: "The project is 5 days behind schedule." },
    { name: "cause", prose: "Rebar inspection on the Level 3 slab held the structural pour." },
  ],
  claims: [{ fact_key: "delay_days", value: 5, citation_id: "rfi-1#0" }],
  validation: { ok: true, failures: [], hallucination_rate: 0 },
  audit_trail: [
    { seq: 0, node: "planner", detail: {} },
    { seq: 1, node: "retrieval", detail: {} },
    { seq: 2, node: "draft", detail: {} },
    { seq: 3, node: "validator", detail: {} },
    { seq: 4, node: "human_approval", detail: {} },
  ],
  evidence: {
    "rfi-1#0": {
      text: "The Zone A pour was delayed pending rebar inspection.",
      value: 5,
      source_id: "rfi-1",
      timestamp: "2026-03-14",
    },
  },
};

export const CPM: CpmResult = {
  activities: [
    { id: "a1", source_code: "A", name: "Excavate", duration_days: 5, early: ["2026-06-01", "2026-06-06"],
      late: ["2026-06-01", "2026-06-06"], total_float: 0, free_float: 0, critical: true },
    { id: "a2", source_code: "B", name: "Pour", duration_days: 3, early: ["2026-06-06", "2026-06-09"],
      late: ["2026-06-06", "2026-06-09"], total_float: 0, free_float: 0, critical: true },
    { id: "a3", source_code: "C", name: "Finishes", duration_days: 4, early: ["2026-06-09", "2026-06-13"],
      late: ["2026-06-12", "2026-06-16"], total_float: 3, free_float: 3, critical: false },
    { id: "a4", source_code: "D", name: "Late inspection", duration_days: 2, early: ["2026-06-13", "2026-06-15"],
      late: ["2026-06-11", "2026-06-13"], total_float: -2, free_float: 0, critical: true },
  ],
  project_finish: "2026-06-15",
  critical_paths: [["A", "B", "D"]],
  provenance: { engine: "scheduling_platform.cpm" },
};

export const RELATIONSHIPS: RelationshipOut[] = [
  { id: "r1", predecessor: "A", successor: "B", type: "FS", lag_days: 0 },
  { id: "r2", predecessor: "B", successor: "C", type: "FS", lag_days: 0 },
  { id: "r3", predecessor: "B", successor: "D", type: "FS", lag_days: 0 },
];

export const FORECAST: ForecastResult = {
  p50_days: 8,
  p80_days: 11,
  percentiles: { p10: "2026-08-04", p50: "2026-08-09", p80: "2026-08-14", p90: "2026-08-20" },
  drivers: [
    { id: "A", name: "Excavate", criticality: 0.82, score: 0.61 },
    { id: "B", name: "Pour", criticality: 0.55, score: 0.3 },
    { id: "D", name: "Late inspection", criticality: 0.91, score: 0.74 },
  ],
  mean_finish_days: 8.6,
  provenance: { engine: "sra" },
};

export const PORTFOLIO: PortfolioOut = {
  // total_delay_exposure_wd is the sum of the per-project rows — the reconciliation guarantee.
  // Confidence and exposure intentionally disagree (Annex C is high-confidence but high-exposure)
  // so sort-by-risk and sort-by-exposure produce observably different orders.
  project_count: 3,
  total_delay_exposure_wd: 9 + 14 + 20,
  projects: [
    { project_id: "p1", name: "Tower A", milestone_confidence: 0.78, delay_exposure_wd: 9, productivity_drift: -0.05 },
    { project_id: "p2", name: "Tower B", milestone_confidence: 0.52, delay_exposure_wd: 14, productivity_drift: -0.12 },
    { project_id: "p3", name: "Annex C", milestone_confidence: 0.91, delay_exposure_wd: 20, productivity_drift: 0.03 },
  ],
  provenance: { engine: "scheduling_platform.api", source: "snapshot-projection" },
};

export const FLOWLINE: FlowlineOut = {
  locations: ["L1", "L2", "L3", "Penthouse"],
  flowlines: [
    { id: "A", name: "Structure", critical: true, production_rate: 0.5, points: [[0, 0], [6, 3]] },
    { id: "B", name: "MEP rough-in", critical: false, production_rate: 0.25, points: [[6, 0], [18, 3]] },
  ],
  provenance: { engine: "scheduling_platform.cpm", source: "cpm-projection" },
};

export const COMPARE: CompareOut = {
  added_activities: ["E"],
  removed_activities: [],
  duration_changes: [{ code: "A", baseline: 4, current: 5 }],
  constraint_changes: [],
  date_shifts: [{ code: "C", es_shift_wd: 2, ef_shift_wd: 2 }],
  logic_added: [{ predecessor: "B", successor: "E", type: "FS", lag: 0 }],
  logic_removed: [],
  logic_retyped: [],
  lag_changes: [],
  provenance: { engine: "scheduling_platform.cpm", source: "schedule-diff" },
};

export const COMPARE_IDENTICAL: CompareOut = {
  added_activities: [], removed_activities: [], duration_changes: [], constraint_changes: [],
  date_shifts: [], logic_added: [], logic_removed: [], logic_retyped: [], lag_changes: [],
  provenance: { engine: "scheduling_platform.cpm", source: "schedule-diff" },
};

export const OPEN_PERIOD: StatusPeriod = {
  id: "sp1", project_id: "p1", status_date: "2026-06-20", state: "open", sequence: 1,
  opened_by: "alice", closed_by: null, closed_at: null,
};

export const REVIEW_QUEUE: ReviewItem[] = [
  { id: "o9", confidence: 0.3, candidate_activity: ["B"], est_pct: 0.4,
    provenance_uri: "manual://pm/B", review_state: "pending_review" },
];

export const SCENARIO: ScenarioResult = {
  artifact: "scenario",
  objectives: ["time", "cost", "peak_resource"],
  job_id: "j-scn",
  options: [
    { artifact: "scenario", time: 24, cost: 24, peak_resource: 1, modes: [0, 0, 0, 0], provenance: {} },
    { artifact: "scenario", time: 20, cost: 30, peak_resource: 2, modes: [1, 1, 0, 0], provenance: {} },
    { artifact: "scenario", time: 16, cost: 36, peak_resource: 2, modes: [1, 1, 1, 1], provenance: {} },
  ],
  provenance: { engine: "scheduling_platform.scenarios", capacity: 2 },
};

export const BASELINES: Baseline[] = [
  { id: "b2", project_id: "p1", status: "draft", approvals: ["alice"], effective_date: "2026-08-01", snapshot: {} },
  { id: "b1", project_id: "p1", status: "approved", approvals: ["alice", "bob"], effective_date: "2026-06-01", snapshot: {} },
];

/** A fake Client with sensible defaults; override any method per test. */
export function fakeClient(overrides: Partial<Client> = {}): Client {
  return {
    listProjects: async () => [],
    getProject: async () => ({ id: "p1", name: "Tower A", status: "active", data_date: "2026-06-01" }),
    getActivities: async () => [],
    getCpm: async () => CPM,
    getRelationships: async () => RELATIONSHIPS,
    getHealth: async () => ({ passed: true, gao: {}, checks: {}, provenance: {} }),
    getMetrics: async () => METRICS,
    getPortfolio: async () => PORTFOLIO,
    getFlowline: async () => FLOWLINE,
    getCompare: async () => COMPARE,
    submitForecast: async () => ({ job_id: "j1", status_url: "/jobs/j1" }),
    getJob: async () => ({ status: "succeeded", result_url: "/jobs/j1/result" }),
    getJobResult: async () => FORECAST as never,
    runForecast: async () => FORECAST,
    getNarrative: async () => NARRATIVE_AWAITING,
    approveNarrative: async () => ({ id: "n1", status: "finalized", approver: "alice" }),

    listStatusPeriods: async () => [OPEN_PERIOD],
    openStatusPeriod: async () => OPEN_PERIOD,
    enterActuals: async () => ({ period_id: "sp1", entered: 2, accepted: 1, queued_for_review: 1,
      observations: [{ id: "o1", review_state: "accepted" }, { id: "o9", review_state: "pending_review" }] }),
    closeStatusPeriod: async () => ({ ...OPEN_PERIOD, state: "closed", closed_by: "alice", closed_at: "2026-06-21T17:00:00" }),
    getReviewQueue: async () => REVIEW_QUEUE,

    submitScenario: async () => ({ job_id: "j-scn", status_url: "/jobs/j-scn" }),
    runScenario: async () => SCENARIO,
    promoteScenario: async () => ({ id: "f1", artifact: "forecast", origin: "scenario", status: "draft",
      option: SCENARIO.options[0] }),

    downloadReport: async () => new Blob(["%PDF-1.4"], { type: "application/pdf" }),

    listBaselines: async () => BASELINES,
    createBaseline: async () => ({ id: "b3", project_id: "p1", status: "draft", approvals: [],
      effective_date: null, snapshot: {} }),
    approveBaseline: async () => ({ ...BASELINES[0], approvals: ["alice", "bob"], status: "approved" }),
    ...overrides,
  } as Client;
}
