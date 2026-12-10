// Small SVG charts. Every chart has a text alternative (a real table) so no information is visual-only.
const pct = v => (v == null ? 'n/a' : Math.round(v * 100) + '%')

export function BarList({ title, rows, max = 100, unit = '', describe }) {
  // rows: [{label, value (number|null)}]
  return (
    <figure className="chart" aria-label={title}>
      <figcaption><b>{title}</b></figcaption>
      {rows.map(r => (
        <div key={r.label} className="bar-row">
          <span className="bar-label">{r.label}</span>
          <div className="bar-track" aria-hidden="true"><div className="bar" style={{ width: r.value == null ? 0 : Math.min(100, (r.value / max) * 100) + '%' }} /></div>
          <span className="bar-value">{r.value == null ? 'n/a' : r.value + unit}</span>
        </div>
      ))}
      {describe && <p className="muted">{describe}</p>}
    </figure>
  )
}

export function TrendChart({ title, points }) {
  // points: [{date, accuracy (0..1), answered}]
  if (!points?.length) return <p className="muted">No answered questions yet, so there is no accuracy trend to show.</p>
  const W = 420, H = 150, P = 28
  const x = i => P + (points.length === 1 ? (W - 2 * P) / 2 : (i * (W - 2 * P)) / (points.length - 1))
  const y = v => H - P - v * (H - 2 * P)
  const path = points.map((p, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p.accuracy).toFixed(1)).join(' ')
  return (
    <figure className="chart">
      <figcaption><b>{title}</b></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title + '. See the table below for the values.'} style={{ maxWidth: W, width: '100%' }}>
        <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="currentColor" opacity=".4" />
        <line x1={P} y1={P} x2={P} y2={H - P} stroke="currentColor" opacity=".4" />
        <text x="4" y={P + 4} fontSize="10" fill="currentColor">100%</text><text x="8" y={H - P} fontSize="10" fill="currentColor">0%</text>
        <path d={path} fill="none" stroke="var(--p)" strokeWidth="3" />
        {points.map((p, i) => <circle key={p.date} cx={x(i)} cy={y(p.accuracy)} r="4" fill="var(--p)" />)}
      </svg>
      <details><summary>Show values as a table</summary>
        <table><caption>{title}</caption><thead><tr><th scope="col">Date</th><th scope="col">Accuracy</th><th scope="col">Questions answered</th></tr></thead>
          <tbody>{points.map(p => <tr key={p.date}><th scope="row">{p.date}</th><td>{pct(p.accuracy)}</td><td>{p.answered}</td></tr>)}</tbody></table>
      </details>
    </figure>
  )
}

export const percent = pct
