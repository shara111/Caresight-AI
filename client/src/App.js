import React, { useCallback, useEffect, useState } from 'react';
import { getHealth, getIncidents } from './api';
import Incidents from './Incidents';
import LiveMonitor from './LiveMonitor';
import VideoAnalyzer from './VideoAnalyzer';

const EMPTY = { incidents: [], counts: { new: 0, confirmed: 0, false_alarm: 0 } };
const TABS = { live: 'Live camera', video: 'Recorded video' };
const percent = (metric) => `${Math.round(metric.mean * 100)}%`;

function ModelSummary({ metrics }) {
  const cv = metrics.cross_validation;
  return (
    <section className="card">
      <h2 className="font-semibold">How accurate is it?</h2>
      <dl className="mt-3 grid grid-cols-2 gap-4">
        <div><dd className="text-2xl font-semibold">{percent(cv.sensitivity)}</dd><dt className="text-sm text-stone-600">of test falls detected</dt></div>
        <div><dd className="text-2xl font-semibold">{percent(cv.specificity)}</dd><dt className="text-sm text-stone-600">of other activities stayed quiet</dt></div>
      </dl>
      <p className="mt-3 text-sm text-stone-600">
        Cross-validated on 70 staged videos, always testing on videos the model had not seen. Expect lower
        accuracy in real homes. Lying down quickly is the most common false alarm.
      </p>
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState('live');
  const [incidents, setIncidents] = useState(EMPTY);
  const [metrics, setMetrics] = useState(null);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      setIncidents(await getIncidents());
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    refresh();
    getHealth().then((h) => setMetrics(h.metrics)).catch(() => {}); // refresh reports failures
  }, [refresh]);

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900">
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <h1 className="text-xl font-semibold text-teal-900">CareSight AI</h1>
          <nav className="flex gap-1">
            {Object.entries(TABS).map(([key, title]) => (
              <button key={key} aria-current={tab === key ? 'page' : undefined} onClick={() => setTab(key)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${tab === key ? 'bg-teal-800 text-white' : 'hover:bg-stone-100'}`}>{title}</button>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto grid max-w-6xl gap-5 px-4 py-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div>
          {error && (
            <div role="alert" className="card mb-5 flex items-center justify-between gap-3 text-sm text-red-700">
              {error}<button className="btn text-stone-900" onClick={refresh}>Try again</button>
            </div>
          )}
          {tab === 'live' ? <LiveMonitor onIncident={refresh} />
            : <VideoAnalyzer threshold={metrics?.threshold} onIncident={refresh} />}
        </div>
        <aside className="space-y-5">
          <Incidents data={incidents} onChange={refresh} />
          {metrics && <ModelSummary metrics={metrics} />}
          <p className="px-1 text-xs text-stone-500">Research prototype, not a medical device. Do not rely on it as the only way to detect a fall.</p>
        </aside>
      </main>
    </div>
  );
}
