import { FormEvent, useState } from 'react';
import { api, Rule } from '../api';
import { Badge, Empty, ErrorBanner, fmt, Loading, PageHeader } from '../components/ui';
import { usePolling } from '../hooks';

const METRICS = ['cpu', 'memory', 'error_rate', 'response_time', 'health'];
const UNIT: Record<string, string> = { cpu: '%', memory: '%', error_rate: '%', response_time: 's', health: '' };

function RuleRow({ rule, onChange }: { rule: Rule; onChange: () => void }) {
  const [threshold, setThreshold] = useState(String(rule.threshold));
  const dirty = Number(threshold) !== rule.threshold;
  return (
    <tr>
      <td className="td font-medium">{rule.name}</td>
      <td className="td font-mono text-xs">{rule.metric} {rule.operator}</td>
      <td className="td">
        <input className="input w-24" type="number" min={0} step="any" aria-label={`Threshold for ${rule.name}`} value={threshold} onChange={(e) => setThreshold(e.target.value)} />
        <span className="ml-1 text-muted">{UNIT[rule.metric]}</span>
        {dirty && <button className="btn ml-2" onClick={async () => { await api.updateRule(rule.id, { threshold: Number(threshold) }); onChange(); }}>Save</button>}
      </td>
      <td className="td"><Badge kind={rule.severity}>{rule.severity}</Badge></td>
      <td className="td">
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={rule.enabled} onChange={async (e) => { await api.updateRule(rule.id, { enabled: e.target.checked }); onChange(); }} /> Enabled
        </label>
      </td>
      <td className="td text-right"><button className="text-fault underline" onClick={async () => { if (window.confirm(`Delete rule “${rule.name}”?`)) { await api.deleteRule(rule.id); onChange(); } }}>Delete</button></td>
    </tr>
  );
}

export default function Alerts() {
  const [tab, setTab] = useState<'alerts' | 'rules'>('alerts');
  const [status, setStatus] = useState('');
  const alerts = usePolling(() => api.alerts(status || undefined), [status], 10000);
  const rules = usePolling(api.rules, [], 0);
  const [nr, setNr] = useState({ name: '', metric: 'cpu', operator: '>', threshold: '80', severity: 'warning' });
  const [ruleError, setRuleError] = useState<string | null>(null);

  async function addRule(e: FormEvent) {
    e.preventDefault();
    setRuleError(null);
    try {
      await api.createRule({ name: nr.name, metric: nr.metric, operator: nr.operator, threshold: Number(nr.threshold), severity: nr.severity, enabled: true, application_id: null });
      setNr({ ...nr, name: '' });
      rules.reload();
    } catch (err) { setRuleError(err instanceof Error ? err.message : 'could not create rule'); }
  }

  return (
    <>
      <PageHeader title="Alerts">
        <div role="tablist" className="flex overflow-hidden rounded border border-line bg-white">
          {(['alerts', 'rules'] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`px-3 py-1.5 text-sm ${tab === t ? 'bg-ink text-white' : 'hover:bg-mist'}`}>
              {t === 'alerts' ? 'Alert history' : 'Rules & thresholds'}
            </button>
          ))}
        </div>
        {tab === 'alerts' && (
          <select className="input" aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All</option><option value="firing">Firing</option><option value="resolved">Resolved</option>
          </select>
        )}
      </PageHeader>
      <ErrorBanner message={alerts.error ?? rules.error} />

      {tab === 'alerts' && (
        <div className="panel overflow-x-auto">
          {!alerts.data ? <Loading /> : alerts.data.length === 0 ? (
            <Empty title="No alerts" hint="Alerts are created when a rule's threshold is crossed." />
          ) : (
            <table className="w-full">
              <thead className="border-b border-line"><tr>{['Severity', 'Application', 'Message', 'Status', 'Fired', ''].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">
                {alerts.data.map((a) => (
                  <tr key={a.id}>
                    <td className="td"><Badge kind={a.severity}>{a.severity}</Badge></td>
                    <td className="td font-medium">{a.application_name}</td>
                    <td className="td">{a.message}</td>
                    <td className="td whitespace-nowrap">{a.status === 'firing' ? <span className="font-semibold text-fault">Firing</span> : <span className="text-muted">Resolved {a.resolved_at ? fmt.time(a.resolved_at) : ''}</span>}</td>
                    <td className="td whitespace-nowrap text-muted">{fmt.time(a.created_at)}</td>
                    <td className="td text-right">
                      {a.acknowledged ? <span className="text-sm text-muted">Acknowledged</span> : <button className="btn" onClick={async () => { await api.ack(a.id); alerts.reload(); }}>Acknowledge</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === 'rules' && (
        <>
          <div className="panel mb-5 overflow-x-auto">
            {!rules.data ? <Loading /> : rules.data.length === 0 ? <Empty title="No rules" hint="Add one below." /> : (
              <table className="w-full">
                <thead className="border-b border-line"><tr>{['Rule', 'Condition', 'Threshold', 'Severity', '', ''].map((h, i) => <th key={i} className="th">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-line">{rules.data.map((r) => <RuleRow key={`${r.id}-${r.threshold}-${r.enabled}`} rule={r} onChange={rules.reload} />)}</tbody>
              </table>
            )}
          </div>
          <form onSubmit={addRule} className="panel grid gap-3 p-4 md:grid-cols-6">
            <label className="flex flex-col gap-1 text-sm font-medium md:col-span-2">Rule name
              <input className="input font-normal" required minLength={2} value={nr.name} onChange={(e) => setNr({ ...nr, name: e.target.value })} placeholder="CPU above 70%" /></label>
            <label className="flex flex-col gap-1 text-sm font-medium">Metric
              <select className="input font-normal" value={nr.metric} onChange={(e) => setNr({ ...nr, metric: e.target.value })}>{METRICS.map((m) => <option key={m}>{m}</option>)}</select></label>
            <label className="flex flex-col gap-1 text-sm font-medium">Operator
              <select className="input font-normal" value={nr.operator} onChange={(e) => setNr({ ...nr, operator: e.target.value })}>{['>', '>=', '<', '<='].map((o) => <option key={o}>{o}</option>)}</select></label>
            <label className="flex flex-col gap-1 text-sm font-medium">Threshold
              <input className="input font-normal" type="number" min={0} step="any" required value={nr.threshold} onChange={(e) => setNr({ ...nr, threshold: e.target.value })} /></label>
            <label className="flex flex-col gap-1 text-sm font-medium">Severity
              <select className="input font-normal" value={nr.severity} onChange={(e) => setNr({ ...nr, severity: e.target.value })}>{['info', 'warning', 'critical'].map((s) => <option key={s}>{s}</option>)}</select></label>
            <div className="md:col-span-6">
              {ruleError && <p role="alert" className="mb-2 text-sm text-fault">{ruleError}</p>}
              <button className="btn btn-primary" type="submit">Add rule</button>
            </div>
          </form>
        </>
      )}
    </>
  );
}
