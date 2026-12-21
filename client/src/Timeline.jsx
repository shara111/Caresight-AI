import React, { useState } from 'react';

const W = 640, H = 200, LEFT = 40, RIGHT = 12, TOP = 24, BOTTOM = 28;

/** Fall probability over the length of a video. Gaps mean nobody was tracked. */
export default function Timeline({ points, alarms, threshold }) {
  const [hover, setHover] = useState(null);
  const duration = Math.max(points[points.length - 1].t, 0.1);
  const x = (t) => LEFT + (t / duration) * (W - LEFT - RIGHT);
  const y = (p) => H - BOTTOM - p * (H - TOP - BOTTOM);

  let path = '';
  let drawing = false;
  for (const { t, probability } of points) {
    if (probability !== null) path += `${drawing ? 'L' : 'M'}${x(t).toFixed(1)} ${y(probability).toFixed(1)}`;
    drawing = probability !== null;
  }

  function onMove(event) {
    const box = event.currentTarget.getBoundingClientRect();
    const t = (((event.clientX - box.left) / box.width) * W - LEFT) / (W - LEFT - RIGHT) * duration;
    setHover(points.reduce((a, b) => (Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a)));
  }

  return (
    <figure>
      <figcaption className="flex justify-between text-sm">
        <span className="font-medium">Fall probability over time</span>
        <span className="tabular-nums text-stone-600">
          {hover && `${hover.t.toFixed(1)}s: ${hover.probability === null ? 'no reading' : `${Math.round(hover.probability * 100)}%`}`}
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" onPointerMove={onMove} onPointerLeave={() => setHover(null)}
        role="img" aria-label={`Fall probability over ${duration.toFixed(1)} seconds, with ${alarms.length} alarm(s)`}>
        {[0, 0.5, 1].map((p) => (
          <g key={p}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(p)} y2={y(p)} stroke="#e7e5e4" />
            <text x={LEFT - 6} y={y(p) + 4} textAnchor="end" fontSize="11" fill="#57534e">{p * 100}%</text>
          </g>
        ))}
        {threshold != null && (
          <g>
            <line x1={LEFT} x2={W - RIGHT} y1={y(threshold)} y2={y(threshold)} stroke="#78716c" strokeDasharray="4 4" />
            <text x={LEFT + 4} y={y(threshold) + 13} fontSize="11" fill="#57534e">alarm threshold</text>
          </g>
        )}
        <path d={path} fill="none" stroke="#2a78d6" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        {alarms.map((a) => (
          <g key={a.t}>
            <line x1={x(a.t)} x2={x(a.t)} y1={TOP} y2={H - BOTTOM} stroke="#b91c1c" strokeWidth="1.5" />
            <circle cx={x(a.t)} cy={y(a.probability)} r="5" fill="#b91c1c" stroke="#fff" strokeWidth="2" />
            <text x={x(a.t)} y={14} fontSize="11" fontWeight="600" fill="#1c1917"
              textAnchor={x(a.t) > W - 70 ? 'end' : x(a.t) < 90 ? 'start' : 'middle'}>⚠ Alarm {a.t.toFixed(1)}s</text>
          </g>
        ))}
        {hover && <line x1={x(hover.t)} x2={x(hover.t)} y1={TOP} y2={H - BOTTOM} stroke="#a8a29e" />}
        {[0, duration / 2, duration].map((t, i) => (
          <text key={t} x={x(t)} y={H - 8} fontSize="11" fill="#57534e" textAnchor={['start', 'middle', 'end'][i]}>{t.toFixed(1)}s</text>
        ))}
      </svg>
      <details className="mt-1 text-sm text-stone-600">
        <summary className="cursor-pointer">Show as table</summary>
        <div className="mt-2 max-h-48 overflow-auto">
          <table className="w-full text-left tabular-nums">
            <thead><tr><th>Time</th><th>Person tracked</th><th>Probability</th></tr></thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.t}>
                  <td>{p.t.toFixed(1)}s</td>
                  <td>{p.person ? 'yes' : 'no'}</td>
                  <td>{p.probability === null ? 'no reading' : `${Math.round(p.probability * 100)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
