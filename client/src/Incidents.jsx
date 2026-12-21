import React, { useState } from 'react';
import { reviewIncident } from './api';

const LABELS = { new: 'Needs review', confirmed: 'Confirmed fall', false_alarm: 'False alarm' };

export default function Incidents({ data, onChange }) {
  const [error, setError] = useState(null);

  async function review(id, status) {
    setError(null);
    try {
      await reviewIncident(id, status);
      onChange();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card">
      <h2 className="font-semibold">Incidents</h2>
      <p className="mt-1 text-sm text-stone-600">
        {data.counts.new} to review · {data.counts.confirmed} confirmed · {data.counts.false_alarm} false alarms
      </p>
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
      {data.incidents.length === 0 && <p className="mt-4 text-sm">No incidents yet. Detected falls will appear here.</p>}
      <ul className="mt-3 max-h-[28rem] divide-y divide-stone-200 overflow-auto">
        {data.incidents.map((i) => (
          <li key={i.id} className="py-3 text-sm">
            <div className="flex justify-between gap-3">
              <span className="min-w-0 break-words font-medium">{i.detail}</span>
              <span className="shrink-0 tabular-nums">{Math.round(i.probability * 100)}%</span>
            </div>
            <p className="text-stone-600">{new Date(i.created_at).toLocaleString()} · {LABELS[i.status]}</p>
            <div className="mt-2 flex gap-2">
              {i.status === 'new' ? (
                <>
                  <button className="btn" onClick={() => review(i.id, 'confirmed')}>Confirm fall</button>
                  <button className="btn" onClick={() => review(i.id, 'false_alarm')}>False alarm</button>
                </>
              ) : (
                <button className="btn" onClick={() => review(i.id, 'new')}>Undo review</button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
