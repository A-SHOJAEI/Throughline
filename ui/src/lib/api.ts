/**
 * Thin typed client over the scheduling-platform API. OIDC bearer token; resource reads + the
 * 202 job-handle → poll → result pattern. Injectable `fetch` so tests can drive it against MSW or a
 * live server. Mirrors `scheduling_platform/api.py`.
 */
import type {
  ActivityOut,
  ActualRow,
  ActualsResult,
  Baseline,
  CompareOut,
  CpmResult,
  FlowlineOut,
  ForecastArtifact,
  ForecastResult,
  HealthReport,
  JobHandle,
  JobState,
  Metrics,
  NarrativeOut,
  PortfolioOut,
  ProjectOut,
  RelationshipOut,
  ReviewItem,
  ScenarioResult,
  StatusPeriod,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ClientOptions {
  baseUrl?: string;
  token?: string;
  fetch?: typeof fetch;
}

export function createClient(opts: ClientOptions = {}) {
  const base = opts.baseUrl ?? "";
  const doFetch = opts.fetch ?? globalThis.fetch;

  async function reqBlob(method: string, path: string): Promise<Blob> {
    const res = await doFetch(base + path, {
      method,
      headers: { ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}) },
    });
    if (!res.ok) throw new ApiError(res.status, await res.text().catch(() => res.statusText));
    return res.blob();
  }

  async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await doFetch(base + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw new ApiError(res.status, await res.text().catch(() => res.statusText));
    if (res.status === 204) return null as T;
    return (await res.json()) as T;
  }

  const client = {
    listProjects: () => req<ProjectOut[]>("GET", "/projects"),
    getProject: (id: string) => req<ProjectOut>("GET", `/projects/${id}`),
    getActivities: (id: string) => req<ActivityOut[]>("GET", `/projects/${id}/activities`),
    getCpm: (id: string) => req<CpmResult>("GET", `/projects/${id}/cpm`),
    getRelationships: (id: string) => req<RelationshipOut[]>("GET", `/projects/${id}/relationships`),
    getHealth: (id: string) => req<HealthReport>("GET", `/projects/${id}/health`),
    getMetrics: (id: string) => req<Metrics>("GET", `/projects/${id}/metrics`),
    getPortfolio: () => req<PortfolioOut>("GET", "/portfolio"),
    getFlowline: (id: string) => req<FlowlineOut>("GET", `/projects/${id}/flowline`),
    getCompare: (id: string, baseline: string) =>
      req<CompareOut>("GET", `/projects/${id}/compare?baseline=${encodeURIComponent(baseline)}`),

    submitForecast: (id: string, body: Record<string, unknown> = {}) =>
      req<JobHandle>("POST", `/projects/${id}/forecasts`, body),
    getJob: (jobId: string) => req<JobState>("GET", `/jobs/${jobId}`),
    getJobResult: <T = unknown>(jobId: string) => req<T>("GET", `/jobs/${jobId}/result`),

    /** Submit a forecast and resolve once the job result is ready (MVP runs inline → one poll). */
    async runForecast(id: string, body: Record<string, unknown> = {}): Promise<ForecastResult> {
      const handle = await client.submitForecast(id, body);
      let state = await req<JobState>("GET", handle.status_url);
      for (let i = 0; i < 50 && state.status !== "succeeded"; i++) {
        state = await client.getJob(handle.job_id);
      }
      if (!state.result_url) throw new ApiError(202, "forecast job did not complete");
      return req<ForecastResult>("GET", state.result_url);
    },

    getNarrative: (nid: string) => req<NarrativeOut>("GET", `/narratives/${nid}`),
    approveNarrative: (nid: string) =>
      req<{ id: string; status: string; approver: string }>(
        "POST",
        `/narratives/${nid}/approve`,
        {},
      ),

    // B1 status-update cycle
    listStatusPeriods: (id: string) =>
      req<StatusPeriod[]>("GET", `/projects/${id}/status-periods`),
    openStatusPeriod: (id: string, statusDate: string) =>
      req<StatusPeriod>("POST", `/projects/${id}/status-periods`, { status_date: statusDate }),
    enterActuals: (id: string, periodId: string, rows: ActualRow[]) =>
      req<ActualsResult>("POST", `/projects/${id}/status-periods/${periodId}/actuals`, { rows }),
    closeStatusPeriod: (periodId: string) =>
      req<StatusPeriod>("POST", `/status-periods/${periodId}/close`, {}),
    getReviewQueue: (id: string) =>
      req<ReviewItem[]>("GET", `/projects/${id}/progress/review`),

    // B3 optioneering / what-if
    submitScenario: (id: string, body: Record<string, unknown> = {}) =>
      req<JobHandle>("POST", `/projects/${id}/scenarios`, body),
    /** Run a what-if and resolve the non-dominated frontier (MVP inline → one poll). */
    async runScenario(id: string, body: Record<string, unknown> = {}): Promise<ScenarioResult> {
      const handle = await client.submitScenario(id, body);
      let state = await req<JobState>("GET", handle.status_url);
      for (let i = 0; i < 50 && state.status !== "succeeded"; i++) state = await client.getJob(handle.job_id);
      if (!state.result_url) throw new ApiError(202, "scenario job did not complete");
      const result = await req<ScenarioResult & { job_id?: string }>("GET", state.result_url);
      result.job_id = handle.job_id;
      return result;
    },
    promoteScenario: (id: string, jobId: string, optionIndex: number) =>
      req<ForecastArtifact>("POST", `/projects/${id}/scenarios/${jobId}/promote`, { option_index: optionIndex }),

    // report download (B2 reports over HTTP)
    downloadReport: (id: string, kind: string, format: string,
                     extra: { weeks?: number; narrativeId?: string } = {}) => {
      const q = new URLSearchParams({ format });
      if (extra.weeks != null) q.set("weeks", String(extra.weeks));
      if (extra.narrativeId) q.set("narrative_id", extra.narrativeId);
      return reqBlob("GET", `/projects/${id}/reports/${kind}?${q.toString()}`);
    },

    // B4 governed baseline lifecycle
    listBaselines: (id: string) => req<Baseline[]>("GET", `/projects/${id}/baselines`),
    createBaseline: (id: string, body: Record<string, unknown> = {}) =>
      req<Baseline>("POST", `/projects/${id}/baselines`, body),
    approveBaseline: (baselineId: string, required = 2) =>
      req<Baseline>("POST", `/baselines/${baselineId}/approvals`, { required }),
  };
  return client;
}

export type Client = ReturnType<typeof createClient>;
