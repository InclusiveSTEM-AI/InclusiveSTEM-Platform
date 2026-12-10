import { useEffect, useState } from 'react'
import { api } from '../../lib/api.js'
import { BarList, TrendChart, percent } from '../charts/Charts.jsx'

const TREND = { improving: '↑ improving', declining: '↓ declining', steady: '→ steady', new: 'not enough data yet' }

function ConceptList({ title, rows, empty }) {
  return <div className="card">
    <h3>{title} ({rows.length})</h3>
    {rows.length === 0 ? <p className="muted">{empty}</p> : <ul className="plain">{rows.map(r => <li key={r.concept_id}>
      <b>{r.concept}</b> — mastery {r.mastery_score}/100, {r.correct} of {r.correct + r.incorrect} answers correct
      {r.skipped ? ', ' + r.skipped + ' skipped' : ''}, {TREND[r.trend]}</li>)}</ul>}
  </div>
}

export default function StudentDashboard({ doc, onNavigate }) {
  const [d, setD] = useState(null); const [assign, setAssign] = useState([]); const [err, setErr] = useState('')
  const [scope, setScope] = useState('all')
  useEffect(() => {
    setErr('')
    api('/api/student/dashboard' + (scope === 'doc' && doc ? '?document_id=' + doc.id : '')).then(setD).catch(e => setErr(e.message))
    api('/api/student/assignments').then(setAssign).catch(() => setAssign([]))
  }, [scope, doc?.id])
  if (err) return <div className="error-box" role="alert">{err}</div>
  if (!d) return <p role="status"><span className="spinner" /> Loading your progress…</p>
  const t = d.totals
  return <>
    <h2>My progress</h2>
    <p className="muted">Everything here is calculated from your own recorded activity. Nothing is estimated or pre-filled.</p>
    {doc && <label>Show <select value={scope} onChange={e => setScope(e.target.value)}><option value="all">all my documents</option><option value="doc">only {doc.name}</option></select></label>}

    <div className="card">
      <h3>Overview</h3>
      <p>Current document: <b>{d.current_document ? d.current_document.name : 'none yet'}</b> · Active on {d.active_days_last_7} of the last 7 days</p>
      <div className="stat-grid">
        <div><b>{t.attempted}</b><span>questions attempted</span></div><div><b>{t.correct}</b><span>correct</span></div>
        <div><b>{t.incorrect}</b><span>incorrect</span></div><div><b>{t.skipped}</b><span>skipped</span></div>
        <div><b>{percent(t.accuracy)}</b><span>accuracy (answered questions)</span></div>
        <div><b>{d.concepts.mastered.length}</b><span>concepts mastered</span></div>
      </div>
    </div>

    <div className="card">
      <h3>Recommended next step</h3>
      {d.recommendations.map((r, i) => <div key={i} className="rec">
        <p>{r.message}</p>
        {r.concept_id && <button onClick={() => onNavigate('Practice', { conceptId: r.concept_id, difficulty: r.params?.difficulty })}>Start these questions</button>}
      </div>)}
      <p className="muted">Recommendations come from your mastery scores using fixed rules (see docs/adaptive-learning.md), not from a language model.</p>
    </div>

    <div className="card"><TrendChart title="Accuracy by day (answered questions only)" points={d.accuracy_trend} /></div>
    <BarList title="Mastery score by concept (0–100)" rows={[...d.concepts.mastered, ...d.concepts.learning, ...d.concepts.needs_revision].map(r => ({ label: r.concept, value: r.mastery_score }))} />
    <ConceptList title="Mastered" rows={d.concepts.mastered} empty="No concept has reached mastery yet. Mastery needs at least five answered questions with consistently high accuracy." />
    <ConceptList title="Still learning" rows={d.concepts.learning} empty="Nothing in progress. Start a practice set." />
    <ConceptList title="Needs revision" rows={d.concepts.needs_revision} empty="No concept needs revision right now." />

    <div className="card">
      <h3>Assignments from my teachers</h3>
      {assign.length === 0 ? <p className="muted">No assignments.</p> : <ul className="plain">{assign.map(a => <li key={a.id}>
        <b>{a.title}</b> ({a.kind}, {a.difficulty}) — {a.status.replace('_', ' ')}: {a.attempts} of {a.target_questions} questions{a.due_date ? ', due ' + new Date(a.due_date).toLocaleDateString() : ''}
        {a.status !== 'completed' && a.concept_id && <> <button className="link" onClick={() => onNavigate('Practice', { conceptId: a.concept_id, difficulty: a.difficulty, assignmentId: a.id, docId: a.document_id })}>Do it now</button></>}</li>)}</ul>}
    </div>

    <div className="card">
      <h3>Recent activity</h3>
      {d.recent_activity.length === 0 ? <p className="muted">No activity yet.</p> : <ul className="plain">{d.recent_activity.map((a, i) => <li key={i}>
        {new Date(a.at).toLocaleString()} — {a.kind}{a.kind === 'practice' ? (a.detail.skipped ? ' (skipped)' : a.detail.correct ? ' (correct)' : ' (incorrect)') : ''}</li>)}</ul>}
    </div>
  </>
}
