/**
 * Screen-facing types. The modeled endpoints (projects/activities/jobs) are covered by the
 * OpenAPI-generated `schema.d.ts`; the engine-dict endpoints (cpm/health/narrative/forecast result)
 * return raw dicts, so we mirror their shapes here. Field names match the API serializers in
 * `scheduling_platform/api.py` exactly (the single source of truth).
 */

export interface ProjectOut {
  id: string;
  name: string;
  status: string;
  data_date: string;
}

export interface ActivityOut {
  source_code: string;
  name: string;
  duration_days: number;
}

export interface CpmActivity {
  id: string;
  source_code: string;
  name: string;
  duration_days: number;
  early: [string, string]; // [ES, EF] ISO dates
  late: [string, string]; // [LS, LF]
  total_float: number; // signed working days
  free_float: number;
  critical: boolean;
}

export interface CpmResult {
  activities: CpmActivity[];
  project_finish: string;
  critical_paths: string[][];
  provenance: Record<string, unknown>;
}

export interface RelationshipOut {
  id: string;
  predecessor: string; // source_code
  successor: string;
  type: "FS" | "SS" | "FF" | "SF";
  lag_days: number;
}

export interface HealthCheck {
  value: number | boolean;
  threshold: number | boolean;
  passed: boolean;
  offenders: string[];
}

export interface HealthReport {
  passed: boolean;
  gao: Record<string, boolean>;
  checks: Record<string, HealthCheck>;
  provenance: Record<string, unknown>;
}

export interface Driver {
  id: string;
  name: string;
  criticality: number; // 0..1
  score: number; // cruciality = criticality x duration-sensitivity
}

export interface ForecastResult {
  p50_days: number;
  p80_days: number;
  percentiles: { p10: string; p50: string; p80: string; p90: string };
  drivers: Driver[];
  mean_finish_days: number;
  provenance: Record<string, unknown>;
}

export interface Claim {
  fact_key: string;
  value: number | string;
  citation_id: string;
}

export interface EvidenceItem {
  text: string;
  value: number | string;
  source_id: string;
  timestamp: string;
}

export interface AuditEntry {
  seq: number;
  node: string;
  detail: Record<string, unknown>;
}

export interface NarrativeOut {
  status: "awaiting_approval" | "finalized" | "rejected";
  approver: string | null;
  method: string;
  sections: { name: string; prose: string }[];
  claims: Claim[];
  validation: { ok: boolean; failures: string[]; hallucination_rate: number };
  audit_trail: AuditEntry[];
  evidence: Record<string, EvidenceItem>;
}

export interface Metrics {
  pv: number;
  ev: number;
  ac: number;
  bac: number;
  sv: number;
  cv: number;
  spi: number;
  cpi: number;
  eac: number;
  es: number;
  sv_t: number; // schedule variance (time) — the Earned Schedule advantage
  spi_t: number; // SPI(t)
  ieac_t: number;
  provenance: Record<string, unknown>;
}

/** Portfolio rollup — a projection over immutable per-project snapshots (ADR 0002), never a live solver. */
export interface PortfolioProject {
  project_id: string;
  name: string;
  milestone_confidence: number; // 0..1, from the SRA P-bands
  delay_exposure_wd: number; // working days of delay exposure
  productivity_drift: number; // signed fraction (− = worsening)
}

export interface PortfolioOut {
  project_count: number;
  total_delay_exposure_wd: number;
  projects: PortfolioProject[];
  provenance: Record<string, unknown>;
}

/** LBMS flowline — one polyline per activity; slope == production rate (locations / working day). */
export interface Flowline {
  id: string; // source_code
  name: string;
  critical: boolean;
  production_rate: number; // == slope of the polyline
  points: [number, number][]; // [t_offset_wd, location_index]
}

export interface FlowlineOut {
  locations: string[];
  flowlines: Flowline[];
  provenance: Record<string, unknown>;
}

/** Baseline-vs-current compare — the serialized cpm.diff (ADR 0001: baseline is read-only). */
export interface DurationChange {
  code: string;
  baseline: number;
  current: number;
}

export interface ConstraintChange {
  code: string;
  baseline: { type: string; date: string } | null;
  current: { type: string; date: string } | null;
}

export interface DateShift {
  code: string;
  es_shift_wd: number; // signed working days
  ef_shift_wd: number;
}

export interface LogicEdge {
  predecessor: string;
  successor: string;
  type: string;
  lag: number;
}

export interface LogicRetype {
  predecessor: string;
  successor: string;
  from: string;
  to: string;
}

export interface LagChange {
  predecessor: string;
  successor: string;
  from: number;
  to: number;
}

export interface CompareOut {
  added_activities: string[];
  removed_activities: string[];
  duration_changes: DurationChange[];
  constraint_changes: ConstraintChange[];
  date_shifts: DateShift[];
  logic_added: LogicEdge[];
  logic_removed: LogicEdge[];
  logic_retyped: LogicRetype[];
  lag_changes: LagChange[];
  provenance: Record<string, unknown>;
}

export interface JobHandle {
  job_id: string;
  status_url: string;
}

export interface JobState {
  status: "queued" | "running" | "succeeded";
  result_url: string | null;
}

/** B1 status-update cycle — the open→actuals→review→immutable-close period. */
export interface StatusPeriod {
  id: string;
  project_id: string;
  status_date: string;
  state: "open" | "closed";
  sequence: number;
  opened_by: string | null;
  closed_by: string | null;
  closed_at: string | null;
}

export interface ActualRow {
  activity_code: string;
  pct?: number | null;
  confidence?: number;
  provenance_uri: string;
  source_system?: string;
  actual_duration_days?: number | null;
}

export interface ActualsResult {
  period_id: string;
  entered: number;
  accepted: number;
  queued_for_review: number;
  observations: { id: string; review_state: string }[];
}

export interface ReviewItem {
  id: string;
  confidence: number;
  candidate_activity: string[];
  est_pct: number | null;
  provenance_uri: string;
  review_state: string;
}

/** B3 optioneering — a non-dominated time/cost/peak-resource option (artifact="scenario"). */
export interface ScenarioOption {
  artifact: "scenario";
  time: number;
  cost: number;
  peak_resource: number;
  modes: number[];
  provenance: Record<string, unknown>;
}

export interface ScenarioResult {
  artifact: "scenario";
  objectives: string[];
  options: ScenarioOption[];
  provenance: Record<string, unknown>;
  project_id?: string;
  job_id?: string;
}

export interface ForecastArtifact {
  id: string;
  artifact: "forecast";
  origin: string;
  status: string;
  option: ScenarioOption;
}

/** B4 governed baseline lifecycle. */
export interface Baseline {
  id: string;
  project_id: string;
  status: "draft" | "approved";
  approvals: string[];
  effective_date: string | null;
  snapshot: Record<string, unknown>;
}
