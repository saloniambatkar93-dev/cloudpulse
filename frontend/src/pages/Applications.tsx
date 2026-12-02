import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { Empty, ErrorBanner, fmt, Loading, PageHeader, StatusLabel } from '../components/ui';
import { usePolling } from '../hooks';

export default function Applications() {
  const { data, error, reload } = usePolling(api.apps, []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: '', service_name: '', base_url: '', description: '' });
  const [formError, setFormError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    try {
      await api.registerApp({ ...form, description: form.description || undefined });
      setForm({ name: '', service_name: '', base_url: '', description: '' });
      setOpen(false);
      reload();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'registration failed');
    }
  }

  async function remove(id: number, name: string) {
    if (!window.confirm(`Remove ${name}? Its alert rules and alert history are deleted too.`)) return;
    await api.deleteApp(id);
    reload();
  }

  const field = (k: keyof typeof form, label: string, placeholder: string, required = true) => (
    <label className="flex flex-col gap-1 text-sm font-medium">
      {label}
      <input className="input font-normal" value={form[k]} placeholder={placeholder} required={required}
        onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
    </label>
  );

  return (
    <>
      <PageHeader title="Applications">
        <button className="btn btn-primary" onClick={() => setOpen(!open)}>{open ? 'Cancel' : 'Register application'}</button>
      </PageHeader>
      <ErrorBanner message={error} />

      {open && (
        <form onSubmit={submit} className="panel mb-5 grid gap-3 p-4 md:grid-cols-2">
          {field('name', 'Display name', 'Billing Service')}
          {field('service_name', 'Service name (OpenTelemetry service.name)', 'billing-service')}
          {field('base_url', 'Base URL (must serve /health and /metrics)', 'http://billing-service:8004')}
          {field('description', 'Description (optional)', 'Handles invoices', false)}
          <div className="md:col-span-2">
            {formError && <p role="alert" className="mb-2 text-sm text-fault">{formError}</p>}
            <button className="btn btn-primary" type="submit">Save application</button>
          </div>
        </form>
      )}

      <div className="panel overflow-x-auto">
        {!data ? <Loading /> : data.length === 0 ? (
          <Empty title="No applications registered" hint="Use “Register application” to add one." />
        ) : (
          <table className="w-full">
            <thead className="border-b border-line"><tr>
              {['Application', 'Status', 'CPU', 'Memory', 'Response (avg)', 'Requests', 'Uptime', ''].map((h) => <th key={h} className="th">{h}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-line">
              {data.map((a) => (
                <tr key={a.id}>
                  <td className="td"><div className="font-semibold">{a.name}</div><div className="font-mono text-xs text-muted">{a.service_name}</div></td>
                  <td className="td"><StatusLabel status={a.status} /></td>
                  <td className="td tabular-nums">{fmt.pct(a.live?.cpu)}</td>
                  <td className="td tabular-nums">{fmt.pct(a.live?.memory)}</td>
                  <td className="td tabular-nums">{fmt.ms(a.live?.avg_response_time)}</td>
                  <td className="td tabular-nums">{fmt.num(a.live?.total_requests)}</td>
                  <td className="td tabular-nums">{fmt.uptime(a.live?.uptime)}</td>
                  <td className="td whitespace-nowrap text-right">
                    <Link className="text-steel underline" to={`/metrics?app=${a.id}`}>Metrics</Link>
                    <button className="ml-3 text-fault underline" onClick={() => remove(a.id, a.name)}>Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
