import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, TraceDetail } from '../api';
import { Badge, Empty, ErrorBanner, fmt, Loading, PageHeader } from '../components/ui';
import { usePolling } from '../hooks';

const PALETTE = ['#2B5FA8', '#1F8A5B', '#B7791F', '#7B4FA3', '#172033'];

function Timeline({ trace }: { trace: TraceDetail }) {
  const services = [...new Set(trace.spans.map((s) => s.service))];
  const color = (svc: string) => PALETTE[services.indexOf(svc) % PALETTE.length];
  const total = Math.max(trace.duration_ms, 0.001);
  const depth = (id: string | null): number => {
    let d = 0, cur = id;
    while (cur) { const p = trace.spans.find((s) => s.span_id === cur); cur = p?.parent_span_id ?? null; if (cur) d++; }
    return d;
  };
  return (
    <div className="panel mt-5">
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
        <h2 className="font-semibold">Trace <span className="font-mono text-sm">{trace.trace_id}</span></h2>
        <span className="text-sm text-muted">{fmt.dur(trace.duration_ms)} · {trace.span_count} spans</span>
        {trace.is_slow && <Badge kind="warning">slow</Badge>}
        {trace.has_error && <Badge kind="critical">error</Badge>}
      </div>
      <div className="flex flex-wrap gap-4 px-4 pt-3 text-xs">
        {services.map((s) => <span key={s} className="inline-flex items-center gap-1.5"><i className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(s) }} />{s}</span>)}
      </div>
      <ul className="space-y-1.5 p-4">
        {trace.spans.map((s) => (
          <li key={s.span_id} className="grid grid-cols-[minmax(0,14rem)_1fr_5rem] items-center gap-3 text-sm">
            <div className="truncate" style={{ paddingLeft: depth(s.span_id) * 14 }} title={`${s.service}: ${s.operation}`}>
              <span className="font-medium">{s.service}</span> <span className="text-muted">{s.operation}</span>
            </div>
            <div className="relative h-4 rounded bg-mist">
              <div className="absolute top-0 h-4 rounded"
                style={{ left: `${(s.offset_ms / total) * 100}%`, width: `${Math.max((s.duration_ms / total) * 100, 0.8)}%`, background: s.has_error ? '#C8372D' : color(s.service) }} />
            </div>
            <div className="text-right tabular-nums text-muted">{fmt.dur(s.duration_ms)}</div>
          </li>
        ))}
      </ul>
      <p className="border-t border-line px-4 py-2 font-mono text-xs text-muted">span ids: {trace.spans.map((s) => s.span_id).join('  ')}</p>
    </div>
  );
}

export default function Traces() {
  const { traceId } = useParams();
  const navigate = useNavigate();
  const apps = usePolling(api.apps, [], 0);
  const [service, setService] = useState('order-service');
  const [lookback, setLookback] = useState('1h');
  const [minMs, setMinMs] = useState('');
  const [onlyErrors, setOnlyErrors] = useState(false);

  const list = usePolling(
    () => api.traces({ service, lookback, min_duration_ms: minMs ? Number(minMs) : undefined, only_errors: onlyErrors }),
    [service, lookback, minMs, onlyErrors], 15000,
  );
  const detail = usePolling(() => (traceId ? api.trace(traceId) : Promise.resolve(null)), [traceId], 0);
  const graph = usePolling(() => api.graph(service, lookback), [service, lookback], 30000);

  return (
    <>
      <PageHeader title="Traces">
        <select className="input" aria-label="Service" value={service} onChange={(e) => setService(e.target.value)}>
          {(apps.data ?? [{ id: 0, service_name: 'order-service', name: 'order-service' }]).map((a) => <option key={a.id} value={a.service_name}>{a.name}</option>)}
        </select>
        <select className="input" aria-label="Lookback" value={lookback} onChange={(e) => setLookback(e.target.value)}>
          {['15m', '1h', '6h', '24h'].map((l) => <option key={l} value={l}>Last {l}</option>)}
        </select>
        <input className="input w-36" type="number" min={0} aria-label="Minimum duration in milliseconds" placeholder="Min duration (ms)" value={minMs} onChange={(e) => setMinMs(e.target.value)} />
        <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={onlyErrors} onChange={(e) => setOnlyErrors(e.target.checked)} /> Errors only</label>
      </PageHeader>
      <ErrorBanner message={list.error ?? detail.error} />

      {graph.data && graph.data.edges.length > 0 && (
        <p className="mb-4 text-sm text-muted">
          Service calls:{' '}
          {graph.data.edges.map((e) => <span key={e.source + e.target} className="mr-3 font-mono text-ink">{e.source} → {e.target} ({e.calls})</span>)}
        </p>
      )}

      <div className="panel overflow-x-auto">
        {!list.data ? <Loading /> : list.data.traces.length === 0 ? (
          <Empty title="No traces found" hint="Send traffic through the order-service, then widen the lookback window." />
        ) : (
          <table className="w-full">
            <thead className="border-b border-line"><tr>{['Trace ID', 'Operation', 'Started', 'Duration', 'Spans', 'Services', ''].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {list.data.traces.map((t) => (
                <tr key={t.trace_id} className={`cursor-pointer hover:bg-mist ${t.trace_id === traceId ? 'bg-mist' : ''}`} onClick={() => navigate(`/traces/${t.trace_id}`)}>
                  <td className="td font-mono text-xs"><button className="text-steel underline" onClick={(e) => { e.stopPropagation(); navigate(`/traces/${t.trace_id}`); }}>{t.trace_id.slice(0, 12)}…</button></td>
                  <td className="td">{t.root_operation}</td>
                  <td className="td whitespace-nowrap text-muted">{fmt.time(t.start_time)}</td>
                  <td className={`td tabular-nums ${t.is_slow ? 'font-semibold text-warn' : ''}`}>{fmt.dur(t.duration_ms)}</td>
                  <td className="td tabular-nums">{t.span_count}</td>
                  <td className="td text-xs">{t.services.join(', ')}</td>
                  <td className="td space-x-1">{t.is_slow && <Badge kind="warning">slow</Badge>}{t.has_error && <Badge kind="critical">error</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {traceId && (detail.data ? <Timeline trace={detail.data} /> : !detail.error && <Loading />)}
    </>
  );
}
