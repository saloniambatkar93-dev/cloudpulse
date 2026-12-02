import { useSearchParams } from 'react-router-dom';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, Point } from '../api';
import { Empty, ErrorBanner, fmt, Loading, PageHeader } from '../components/ui';
import { usePolling } from '../hooks';

const RANGES = ['15m', '1h', '6h', '24h', '7d'];
const CHARTS: { key: string; title: string; color: string; format: (v: number) => string }[] = [
  { key: 'cpu', title: 'CPU usage', color: '#2B5FA8', format: (v) => `${v.toFixed(1)}%` },
  { key: 'memory', title: 'Memory usage', color: '#1F8A5B', format: (v) => `${v.toFixed(1)}%` },
  { key: 'rps', title: 'Request rate (req/s)', color: '#172033', format: (v) => v.toFixed(2) },
  { key: 'avg_response_time', title: 'Average response time', color: '#B7791F', format: (v) => fmt.ms(v) },
  { key: 'p95_response_time', title: 'p95 response time', color: '#B7791F', format: (v) => fmt.ms(v) },
  { key: 'error_rate', title: 'Error rate (5xx)', color: '#C8372D', format: (v) => `${v.toFixed(1)}%` },
];

function Chart({ title, color, points, format, range }: { title: string; color: string; points: Point[]; format: (v: number) => string; range: string }) {
  const tick = (t: number) => {
    const d = new Date(t * 1000);
    return range === '24h' || range === '7d'
      ? d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', hour12: false })
      : d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', hour12: false });
  };
  const hasData = points.some((p) => p.v != null);
  return (
    <section className="panel p-4">
      <h2 className="mb-2 text-sm font-semibold">{title}</h2>
      {!hasData ? <Empty title="No data in this range" hint="Send traffic to the app, then wait a scrape interval (15s)." /> : (
        <div className="h-52">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ left: 0, right: 8, top: 4, bottom: 0 }}>
              <CartesianGrid stroke="#E3E9E7" vertical={false} />
              <XAxis dataKey="t" tickFormatter={tick} tick={{ fontSize: 11, fill: '#5E6B73' }} minTickGap={40} />
              <YAxis tickFormatter={(v) => format(v as number)} tick={{ fontSize: 11, fill: '#5E6B73' }} width={64} />
              <Tooltip labelFormatter={(t) => new Date((t as number) * 1000).toLocaleString(undefined, { hour12: false })}
                formatter={(v) => [format(v as number), title]} />
              <Line type="monotone" dataKey="v" stroke={color} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export default function Metrics() {
  const [params, setParams] = useSearchParams();
  const range = params.get('range') ?? '1h';
  const apps = usePolling(api.apps, [], 0);
  const appId = Number(params.get('app') ?? apps.data?.[0]?.id ?? 0);
  const series = usePolling(() => (appId ? api.metrics(appId, range) : Promise.resolve(null)), [appId, range], 15000);

  const set = (k: string, v: string) => { const n = new URLSearchParams(params); n.set(k, v); setParams(n); };

  return (
    <>
      <PageHeader title="Metrics">
        <select className="input" aria-label="Application" value={appId || ''} onChange={(e) => set('app', e.target.value)}>
          {apps.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <div role="group" aria-label="Time range" className="flex overflow-hidden rounded border border-line bg-white">
          {RANGES.map((r) => (
            <button key={r} onClick={() => set('range', r)} aria-pressed={range === r}
              className={`px-3 py-1.5 text-sm ${range === r ? 'bg-ink text-white' : 'hover:bg-mist'}`}>{r}</button>
          ))}
        </div>
      </PageHeader>
      <ErrorBanner message={apps.error ?? series.error} />
      {apps.data && apps.data.length === 0 && <div className="panel"><Empty title="No applications registered" hint="Register an application first." /></div>}
      {appId > 0 && !series.data && !series.error && <Loading />}
      {series.data && (
        <div className="grid gap-4 lg:grid-cols-2">
          {CHARTS.map((c) => <Chart key={c.key} title={c.title} color={c.color} format={c.format} range={range} points={series.data!.series[c.key] ?? []} />)}
        </div>
      )}
    </>
  );
}
