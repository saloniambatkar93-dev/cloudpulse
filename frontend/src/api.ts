// All calls go through /api (nginx in Docker, Vite proxy in dev), which adds the API key.
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch { /* keep statusText */ }
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export interface Live {
  up: number | null; cpu: number | null; memory: number | null; rps: number | null;
  total_requests: number | null; active_requests: number | null; uptime: number | null;
  avg_response_time: number | null; p95_response_time: number | null; error_rate: number | null;
}
export interface AppRow {
  id: number; name: string; service_name: string; base_url: string; description: string | null;
  created_at: string; status: 'healthy' | 'unhealthy' | 'unknown'; live: Live | null;
}
export interface Alert {
  id: number; rule_id: number; application_id: number; application_name: string; severity: 'info' | 'warning' | 'critical';
  message: string; value: number; status: 'firing' | 'resolved'; acknowledged: boolean;
  acknowledged_at: string | null; created_at: string; resolved_at: string | null;
}
export interface Rule {
  id: number; name: string; metric: string; operator: string; threshold: number; severity: string;
  enabled: boolean; application_id: number | null;
}
export interface Overview {
  total_applications: number; healthy: number; unhealthy: number; unknown: number;
  total_requests: number | null; avg_response_time: number | null; error_rate: number | null;
  active_alerts: number; recent_alerts: Alert[]; prometheus_reachable: boolean;
}
export interface Point { t: number; v: number | null }
export interface SeriesResponse { range: string; step: number; series: Record<string, Point[]> }
export interface LogEntry {
  timestamp: string; service: string; level: string; message: string; trace_id: string | null; span_id: string | null;
}
export interface TraceSummary {
  trace_id: string; root_service: string; root_operation: string; start_time: string; duration_ms: number;
  span_count: number; services: string[]; has_error: boolean; is_slow: boolean;
}
export interface Span {
  span_id: string; parent_span_id: string | null; service: string; operation: string;
  offset_ms: number; duration_ms: number; has_error: boolean;
}
export interface TraceDetail extends TraceSummary { spans: Span[] }

const qs = (o: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '' && v !== false) p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : '';
};

export const api = {
  overview: () => req<Overview>('/dashboard/overview'),
  apps: () => req<AppRow[]>('/applications'),
  registerApp: (b: { name: string; service_name: string; base_url: string; description?: string }) =>
    req<AppRow>('/applications/register', { method: 'POST', body: JSON.stringify(b) }),
  deleteApp: (id: number) => req<void>(`/applications/${id}`, { method: 'DELETE' }),
  metrics: (id: number, range: string) => req<SeriesResponse>(`/applications/${id}/metrics${qs({ range })}`),
  logs: (p: { application?: string; level?: string; search?: string; start?: string; limit?: number }) =>
    req<{ count: number; entries: LogEntry[] }>(`/logs${qs(p)}`),
  traces: (p: { service: string; lookback: string; min_duration_ms?: number; only_errors?: boolean }) =>
    req<{ count: number; traces: TraceSummary[] }>(`/traces${qs(p)}`),
  trace: (id: string) => req<TraceDetail>(`/traces/${id}`),
  graph: (service: string, lookback: string) =>
    req<{ edges: { source: string; target: string; calls: number }[] }>(`/traces/service-graph${qs({ service, lookback })}`),
  alerts: (status?: string) => req<Alert[]>(`/alerts${qs({ status })}`),
  ack: (id: number) => req<Alert>(`/alerts/${id}/acknowledge`, { method: 'POST' }),
  rules: () => req<Rule[]>('/alerts/rules'),
  updateRule: (id: number, b: Partial<Rule>) => req<Rule>(`/alerts/rules/${id}`, { method: 'PATCH', body: JSON.stringify(b) }),
  createRule: (b: Omit<Rule, 'id'>) => req<Rule>('/alerts/rules', { method: 'POST', body: JSON.stringify(b) }),
  deleteRule: (id: number) => req<void>(`/alerts/rules/${id}`, { method: 'DELETE' }),
};
