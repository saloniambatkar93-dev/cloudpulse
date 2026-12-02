import { NavLink, Route, Routes } from 'react-router-dom';
import Alerts from './pages/Alerts';
import Applications from './pages/Applications';
import Logs from './pages/Logs';
import Metrics from './pages/Metrics';
import Overview from './pages/Overview';
import Traces from './pages/Traces';

const NAV = [
  { to: '/', label: 'Overview', end: true },
  { to: '/applications', label: 'Applications' },
  { to: '/metrics', label: 'Metrics' },
  { to: '/logs', label: 'Logs' },
  { to: '/traces', label: 'Traces' },
  { to: '/alerts', label: 'Alerts' },
];

export default function App() {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-b border-line bg-ink text-white md:w-52 md:border-b-0 md:border-r">
        <div className="px-4 py-4 text-lg font-bold tracking-tight">CloudPulse</div>
        <nav className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col md:pb-0">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) =>
                `whitespace-nowrap rounded px-3 py-2 text-sm ${isActive ? 'bg-white font-semibold text-ink' : 'text-white/80 hover:bg-white/10'}`
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-6">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/applications" element={<Applications />} />
          <Route path="/metrics" element={<Metrics />} />
          <Route path="/logs" element={<Logs />} />
          <Route path="/traces/:traceId?" element={<Traces />} />
          <Route path="/alerts" element={<Alerts />} />
        </Routes>
      </main>
    </div>
  );
}
