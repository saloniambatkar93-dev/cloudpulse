import { Link } from 'react-router-dom';
import { api } from '../api';
import { Badge, Empty, ErrorBanner, fmt, Loading, PageHeader, StatusLabel } from '../components/ui';
import { usePolling } from '../hooks';

export default function Overview() {
  const ov = usePolling(api.overview, []);
  const apps = usePolling(api.apps, []);
  const o = ov.data;

  const stats = o && [
    ['Monitored apps', fmt.num(o.total_applications)],
    ['Healthy', fmt.num(o.healthy)],
    ['Unhealthy', fmt.num(o.unhealthy)],
    ['Total requests', fmt.num(o.total_requests)],
    ['Avg response', fmt.ms(o.avg_response_time)],
    ['Error rate', fmt.pct(o.error_rate)],
  ];

  return (
    <>
      <PageHeader title="Overview" />
      <ErrorBanner message={ov.error ?? apps.error} />
      {o && !o.prometheus_reachable && (
        <div className="mb-4 rounded border border-warn bg-white px-3 py-2 text-sm text-warn">
          Prometheus is not reachable, so live numbers are unavailable.
        </div>
      )}

      {/* Status strip: one row per service so a failing service is the first thing seen */}
      <section className="panel mb-5" aria-label="Service status">
        {!apps.data ? (
          <Loading />
        ) : apps.data.length === 0 ? (
          <Empty title="No applications registered" hint="Register one on the Applications page to start monitoring." />
        ) : (
          <ul className="divide-y divide-line">
            {apps.data.map((a) => (
              <li key={a.id} className={`flex flex-wrap items-center gap-x-6 gap-y-1 px-4 py-3 ${a.status === 'unhealthy' ? 'border-l-4 border-fault bg-[#FDF3F2]' : 'border-l-4 border-transparent'}`}>
                <div className="w-44 font-semibold">{a.name}</div>
                <StatusLabel status={a.status} />
                <div className="ml-auto flex gap-6 text-sm text-muted">
                  <span>{fmt.num(a.live?.rps, 2)} req/s</span>
                  <span>p95 {fmt.ms(a.live?.p95_response_time)}</span>
                  <span className={(a.live?.error_rate ?? 0) > 5 ? 'font-semibold text-fault' : ''}>errors {fmt.pct(a.live?.error_rate)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {stats && (
        <section className="panel mb-5 grid grid-cols-2 divide-x divide-y divide-line md:grid-cols-6 md:divide-y-0" aria-label="Totals">
          {stats.map(([label, value]) => (
            <div key={label} className="px-4 py-3">
              <div className="text-xs text-muted">{label}</div>
              <div className="mt-0.5 text-xl font-bold tabular-nums">{value}</div>
            </div>
          ))}
        </section>
      )}

      <section className="panel">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="font-semibold">Recent alerts{o ? ` (${o.active_alerts} firing)` : ''}</h2>
          <Link className="text-sm text-steel underline" to="/alerts">All alerts</Link>
        </div>
        {!o ? <Loading /> : o.recent_alerts.length === 0 ? (
          <Empty title="No alerts yet" hint="Alerts appear here when a rule's threshold is crossed." />
        ) : (
          <ul className="divide-y divide-line">
            {o.recent_alerts.map((al) => (
              <li key={al.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                <Badge kind={al.severity}>{al.severity}</Badge>
                <span className="min-w-0 flex-1 truncate">{al.message}</span>
                <span className="text-muted">{al.status}</span>
                <time className="text-muted">{fmt.time(al.created_at)}</time>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
