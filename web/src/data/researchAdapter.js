export class ResearchApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ResearchApiError";
    this.status = status;
  }
}


export async function apiRequest(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...options, headers: { ...(options.headers || {}) } });
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json") ? await response.json() : null;
  if (!response.ok) throw new ResearchApiError(body?.error || `Request failed (${response.status})`, response.status);
  return body;
}


export async function loadResearchData() {
  const [experimentsResult, findingsResult, reportsResult] = await Promise.all([
    apiRequest("/api/v1/experiments"),
    apiRequest("/api/v1/findings"),
    apiRequest("/api/v1/reports")
  ]);
  const experiments = (experimentsResult.experiments || []).map((item) => ({
    ...item,
    findings: [],
    findingCount: Number.isInteger(item.findingCount) && item.findingCount >= 0 ? item.findingCount : null,
    targetFixture: item.targetFixtureLabel || item.targetFixture || null,
    reportPath: item.reportPath || null,
    errors: Array.isArray(item.errors) ? item.errors : [],
    modelUsage: Array.isArray(item.modelUsage) ? item.modelUsage : []
  }));
  const reports = (reportsResult.reports || []).map((item) => ({
    ...item,
    href: `/api/v1/reports/${encodeURIComponent(item.id)}/download`
  }));
  return {
    sampleLabel: "Historical examples are labeled separately from live platform jobs",
    experiments,
    findings: findingsResult.findings || [],
    reports,
    metrics: experimentsResult.metrics || {},
    workerAvailable: Boolean(experimentsResult.workerAvailable)
  };
}


export function getExperiment(data, id) {
  return data.experiments.find((experiment) => experiment.id === id) || null;
}


export function getFinding(data, id) {
  return data.findings.find((finding) => finding.findingId === id) || null;
}


export async function getExperimentDetail(id) {
  return apiRequest(`/api/v1/experiments/${encodeURIComponent(id)}`);
}


export async function getFixtures() {
  const value = await apiRequest("/api/v1/fixtures");
  return value.fixtures || [];
}
