import React, { useEffect, useState } from 'react';
import { analyzeSample, analyzeVideo, getSamples } from './api';
import Timeline from './Timeline';

const MAX_MB = 100;

export default function VideoAnalyzer({ threshold, onIncident }) {
  const [samples, setSamples] = useState([]);
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    getSamples().then(setSamples).catch(() => {}); // the page header reports a missing server
  }, []);

  async function run(name, analyze) {
    setBusy(name);
    setResult(null);
    setError(null);
    try {
      const data = await analyze();
      setResult({ ...data, name });
      if (data.fall_detected) onIncident();
    } catch (err) {
      setError(err.message);
    }
    setBusy(null);
  }

  function onFile(event) {
    const file = event.target.files[0];
    event.target.value = ''; // allow choosing the same file again
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) {
      setResult(null);
      setError(`That file is larger than ${MAX_MB} MB.`);
      return;
    }
    run(file.name, () => analyzeVideo(file));
  }

  let verdict = null;
  if (result) {
    if (result.fall_detected) verdict = '⚠ Fall detected';
    else if (!result.person_seen) verdict = 'No person was found in this video';
    else verdict = '✓ No fall detected';
  }

  return (
    <section className="card">
      <h2 className="font-semibold">Upload a video</h2>
      <p className="mt-1 text-sm text-stone-600">Up to 5 minutes and {MAX_MB} MB. The file is deleted after analysis.</p>
      <input type="file" accept="video/*" aria-label="Video file" disabled={busy !== null} onChange={onFile}
        className="mt-3 block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-teal-800 file:px-4 file:py-2 file:text-white" />

      {samples.length > 0 && (
        <>
          <h2 className="mt-6 font-semibold">Or try a sample</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {samples.map((s) => (
              <button key={s.id} className="btn" disabled={busy !== null} onClick={() => run(s.title, () => analyzeSample(s.id))}>{s.title}</button>
            ))}
          </div>
          <p className="mt-2 text-xs text-stone-500">Samples come from the training dataset, so they demonstrate the app rather than measure accuracy.</p>
        </>
      )}

      <div aria-live="polite">
        {busy && <p className="mt-6 text-sm">Analyzing {busy}…</p>}
        {error && <p className="mt-6 text-sm text-red-700">{error}</p>}
        {result && (
          <div className="mt-6 border-t border-stone-200 pt-5">
            <p className={`text-lg font-semibold ${result.fall_detected ? 'text-red-700' : ''}`}>{verdict}</p>
            <p className="mb-4 text-sm text-stone-600">{result.name}</p>
            {result.person_seen && <Timeline points={result.timeline} alarms={result.alarms} threshold={threshold} />}
          </div>
        )}
      </div>
    </section>
  );
}
