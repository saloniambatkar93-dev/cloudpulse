import { ReactNode } from 'react';

export const fmt = {
  num: (v: number | null | undefined, d = 0) => (v == null ? '—' : v.toLocaleString(undefined, { maximumFractionDigits: d })),
  pct: (v: number | null | undefined) => (v == null ? '—' : `${v.toFixed(1)}%`),
  ms: (s: number | null | undefined) => (s == null ? '—' : s < 1 ? `${Math.round(s * 1000)} ms` : `${s.toFixed(2)} s`),
  dur: (ms: number) => (ms < 1000 ? `${ms.toFixed(0)} ms` : `${(ms / 1000).toFixed(2)} s`),
  time: (iso: string) => new Date(iso).toLocaleString(undefined, { hour12: false }),
  uptime: (s: number | null | undefined) => {
    if (s == null) return '—';
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m ${Math.floor(s % 60)}s`;
  },
};

const STATUS: Record<string, string> = { healthy: 'bg-ok', unhealthy: 'bg-fault', unknown: 'bg-muted' };
export function StatusDot({ status }: { status: string }) {
  return <span className={`inline-block h-2.5 w-2.5 rounded-full ${STATUS[status] ?? 'bg-muted'}`} aria-hidden />;
}
export function StatusLabel({ status }: { status: string }) {
  const color = status === 'healthy' ? 'text-ok' : status === 'unhealthy' ? 'text-fault' : 'text-muted';
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium ${color}`}>
      <StatusDot status={status} /> {status[0].toUpperCase() + status.slice(1)}
    </span>
  );
}

const SEV: Record<string, string> = {
  critical: 'bg-fault text-white',
  warning: 'bg-warn text-white',
  info: 'bg-steel text-white',
  ERROR: 'bg-fault text-white',
  WARNING: 'bg-warn text-white',
  INFO: 'bg-line text-ink',
};
export function Badge({ children, kind }: { children: ReactNode; kind: string }) {
  return <span className={`inline-block rounded px-1.5 py-0.5 text-xs font-semibold ${SEV[kind] ?? 'bg-line text-ink'}`}>{children}</span>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-bold">{title}</h1>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div role="alert" className="mb-4 rounded border border-fault bg-white px-3 py-2 text-sm text-fault">
      Could not load data: {message}. Check that the backend is running and the API key is set.
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="px-4 py-10 text-center">
      <p className="font-semibold">{title}</p>
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
    </div>
  );
}

export function Loading() {
  return <p className="px-4 py-6 text-sm text-muted">Loading…</p>;
}
