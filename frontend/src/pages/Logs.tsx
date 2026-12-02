import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { Badge, Empty, ErrorBanner, fmt, Loading, PageHeader } from '../components/ui';
import { usePolling } from '../hooks';

const WINDOWS: Record<string, number> = { '15 minutes': 15, '1 hour': 60, '6 hours': 360, '24 hours': 1440 };

export default function Logs() {
  const apps = usePolling(api.apps, [], 0);
  const [application, setApplication] = useState('');
  const [level, setLevel] = useState('all');
  const [search, setSearch] = useState('');
  const [windowKey, setWindowKey] = useState('1 hour');

  const logs = usePolling(
    () => api.logs({
      application: application || undefined, level, search: search || undefined,
      start: new Date(Date.now() - WINDOWS[windowKey] * 60000).toISOString(), limit: 200,
    }),
    [application, level, search, windowKey], 10000,
  );

  return (
    <>
      <PageHeader title="Logs">
        <select className="input" aria-label="Application" value={application} onChange={(e) => setApplication(e.target.value)}>
          <option value="">All applications</option>
          {apps.data?.map((a) => <option key={a.id} value={a.service_name}>{a.name}</option>)}
        </select>
        <select className="input" aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="all">All levels</option><option value="error">Errors</option><option value="warning">Warnings</option>
        </select>
        <select className="input" aria-label="Time window" value={windowKey} onChange={(e) => setWindowKey(e.target.value)}>
          {Object.keys(WINDOWS).map((w) => <option key={w}>{w}</option>)}
        </select>
        <input className="input" type="search" aria-label="Search messages" placeholder="Search messages" value={search} onChange={(e) => setSearch(e.target.value)} />
      </PageHeader>
      <ErrorBanner message={logs.error} />
      <div className="panel overflow-x-auto">
        {!logs.data ? <Loading /> : logs.data.entries.length === 0 ? (
          <Empty title="No logs match these filters" hint="Widen the time window, or generate traffic with scripts/generate_traffic.py." />
        ) : (
          <table className="w-full">
            <thead className="border-b border-line"><tr>{['Time', 'Level', 'Service', 'Message', 'Trace'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {logs.data.entries.map((e, i) => (
                <tr key={`${e.timestamp}-${i}`}>
                  <td className="td whitespace-nowrap text-muted">{fmt.time(e.timestamp)}</td>
                  <td className="td"><Badge kind={e.level}>{e.level}</Badge></td>
                  <td className="td font-mono text-xs">{e.service}</td>
                  <td className="td break-words">{e.message}</td>
                  <td className="td font-mono text-xs">
                    {e.trace_id ? <Link className="text-steel underline" to={`/traces/${e.trace_id}`}>{e.trace_id.slice(0, 8)}…</Link> : <span className="text-muted">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {logs.data && <p className="mt-2 text-xs text-muted">{logs.data.count} entries, newest first. Refreshes every 10 seconds.</p>}
    </>
  );
}
