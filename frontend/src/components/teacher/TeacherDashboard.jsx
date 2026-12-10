import { useEffect, useState } from 'react'
import { post, upload } from '../../lib/api.js'
import useApi from '../../hooks/useApi.js'
import StaffShell, { Loading } from '../layout/StaffShell.jsx'
import { BarList, percent } from '../charts/Charts.jsx'
import ResearchDashboard from '../research/ResearchDashboard.jsx'

const TABS = [['overview', 'Class overview'], ['topics', 'Topic analytics'], ['students', 'Students'], ['assignments', 'Assignments'], ['documents', 'Course documents'], ['research', 'Research metrics']]

function Overview({ cid }) {
  const s = useApi('/api/teacher/courses/' + cid + '/overview')
  if (s.loading || s.error) return <Loading state={s} />
  const o = s.data
  return <>
    <div className="stat-grid">
      <div><b>{o.students}</b><span>students</span></div><div><b>{o.active_learners_7d}</b><span>active in last 7 days</span></div>
      <div><b>{percent(o.average_accuracy)}</b><span>average practice accuracy</span></div><div><b>{o.completed_modules}</b><span>concepts mastered (all students)</span></div>
      <div><b>{o.completed_assignments}/{o.assignments_total}</b><span>assignments completed</span></div><div><b>{o.answered}</b><span>questions answered</span></div>
    </div>
    <p className="muted">Average accuracy is empty until students answer questions; nothing is pre-filled. {o.definitions.completed_modules}</p>
    <BarList title="Concepts where students need revision" max={Math.max(1, ...o.weak_concepts.map(w => w.students_needing_revision))}
      rows={o.weak_concepts.map(w => ({ label: w.concept, value: w.students_needing_revision }))} unit=" students" />
    {o.weak_concepts.length === 0 && <p className="muted">No concept is currently flagged for revision.</p>}
  </>
}

function Topics({ cid }) {
  const s = useApi('/api/teacher/courses/' + cid + '/topics')
  if (s.loading || s.error) return <Loading state={s} />
  const t = s.data
  return <>
    <BarList title="Most difficult concepts (accuracy %)" rows={t.most_difficult.map(x => ({ label: x.concept, value: Math.round(x.accuracy * 100) }))} unit="%" />
    {t.most_difficult.length === 0 && <p className="muted">No answers recorded yet.</p>}
    <div className="table-wrap"><table><caption>Accuracy and completion by topic</caption>
      <thead><tr><th scope="col">Concept</th><th scope="col">Answers</th><th scope="col">Accuracy</th><th scope="col">Students</th><th scope="col">Completion (mastered)</th></tr></thead>
      <tbody>{t.topics.map(x => <tr key={x.concept_id}><th scope="row">{x.concept}</th><td>{x.answered}</td><td>{percent(x.accuracy)}</td><td>{x.students_attempted}</td><td>{percent(x.completion_rate)}</td></tr>)}</tbody></table></div>
    <h3>Common mistakes</h3>
    {t.common_mistakes.length === 0 ? <p className="muted">No incorrect answers yet.</p> : <ul>{t.common_mistakes.map((m, i) => <li key={i}><b>{m.question}</b> — {m.incorrect_answers} incorrect answer(s). Correct answer: {m.correct_answer}</li>)}</ul>}
    {t.concepts_without_attempts.length > 0 && <p className="muted">No attempts yet on: {t.concepts_without_attempts.join(', ')}</p>}
  </>
}

function Students({ cid }) {
  const s = useApi('/api/teacher/courses/' + cid + '/students'); const [sel, setSel] = useState(null)
  const d = useApi(sel ? '/api/teacher/courses/' + cid + '/students/' + sel : null)
  if (s.loading || s.error) return <Loading state={s} />
  return <>
    {s.data.length === 0 ? <p className="muted">No students are enrolled yet. Add them by email on the Assignments or Course documents tab.</p> :
      <div className="table-wrap"><table><caption>Students in this course</caption>
        <thead><tr><th scope="col">Student</th><th scope="col">Attempts</th><th scope="col">Accuracy</th><th scope="col">Mastered</th><th scope="col">Needs revision</th><th scope="col">Detail</th></tr></thead>
        <tbody>{s.data.map(x => <tr key={x.id}><th scope="row">{x.name}</th><td>{x.attempts}</td><td>{percent(x.accuracy)}</td><td>{x.mastered}</td><td>{x.needs_revision.join(', ') || '—'}</td>
          <td><button className="link" onClick={() => setSel(x.id)}>View {x.name}</button></td></tr>)}</tbody></table></div>}
    {sel && <div className="card" aria-live="polite"><Loading state={d} />
      {d.data && <><h3>{d.data.name}</h3>
        <p>{d.data.attempts} attempts: {d.data.correct} correct, {d.data.incorrect} incorrect, {d.data.skipped} skipped.</p>
        <div className="table-wrap"><table><caption>Concept mastery</caption><thead><tr><th scope="col">Concept</th><th scope="col">Mastery</th><th scope="col">State</th><th scope="col">Trend</th><th scope="col">Attempts</th></tr></thead>
          <tbody>{d.data.concepts.map(c => <tr key={c.concept_id}><th scope="row">{c.concept}</th><td>{c.mastery_score}/100</td><td>{c.state.replace('_', ' ')}</td><td>{c.trend}</td><td>{c.attempts}</td></tr>)}</tbody></table></div>
        <p className="muted">Accessibility supports: {d.data.accessibility_support ? (d.data.accessibility_support.join(', ') || 'none selected') : d.data.accessibility_note}. Shown only when the student has chosen to share them.</p></>}
    </div>}
  </>
}

function Assignments({ cid }) {
  const list = useApi('/api/teacher/courses/' + cid + '/assignments'); const concepts = useApi('/api/teacher/courses/' + cid + '/concepts')
  const [f, setF] = useState({ kind: 'practice', concept_id: '', difficulty: 'intermediate', due: '', target: 5, note: '', email: '' }); const [msg, setMsg] = useState('')
  const set = p => setF(x => ({ ...x, ...p }))
  const create = async e => {
    e.preventDefault(); setMsg('')
    try {
      const r = await post('/api/teacher/courses/' + cid + '/assignments', { kind: f.kind, concept_id: f.concept_id ? Number(f.concept_id) : null, difficulty: f.difficulty,
        due_date: f.due ? new Date(f.due + 'T23:59:00').toISOString() : null, target_questions: Number(f.target), note: f.note })
      setMsg('Assigned “' + r.title + '” to ' + r.assigned_to + ' student(s).'); list.reload()
    } catch (er) { setMsg(er.message) }
  }
  const enroll = async () => { try { const r = await post('/api/teacher/courses/' + cid + '/enroll', { email: f.email }); setMsg('Enrolled ' + r.student + '.'); set({ email: '' }) } catch (er) { setMsg(er.message) } }
  return <>
    <form className="card control-grid" onSubmit={create} aria-labelledby="new-a">
      <h3 id="new-a">Create an assignment</h3>
      <label>Type <select value={f.kind} onChange={e => set({ kind: e.target.value })}><option value="concept">Assign a concept</option><option value="practice">Assign practice</option><option value="revision">Assign revision</option></select></label>
      <label>Concept <select value={f.concept_id} onChange={e => set({ concept_id: e.target.value })}><option value="">(whole course)</option>{(concepts.data || []).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Difficulty <select value={f.difficulty} onChange={e => set({ difficulty: e.target.value })}><option>beginner</option><option>intermediate</option><option>advanced</option></select></label>
      <label>Due date <input type="date" value={f.due} onChange={e => set({ due: e.target.value })} /></label>
      <label>Questions <input type="number" min="1" max="30" value={f.target} onChange={e => set({ target: e.target.value })} /></label>
      <label>Note to students <input value={f.note} onChange={e => set({ note: e.target.value })} /></label>
      <button className="cta" type="submit">Assign</button>
    </form>
    <div className="card control-grid"><label>Enrol a student by email <input type="email" value={f.email} onChange={e => set({ email: e.target.value })} /></label><button onClick={enroll} disabled={!f.email}>Enrol</button></div>
    <div role="status" aria-live="polite">{msg}</div>
    <Loading state={list} />
    {list.data && <div className="table-wrap"><table><caption>Assignments</caption>
      <thead><tr><th scope="col">Title</th><th scope="col">Type</th><th scope="col">Difficulty</th><th scope="col">Due</th><th scope="col">Assigned</th><th scope="col">In progress</th><th scope="col">Completed</th></tr></thead>
      <tbody>{list.data.map(a => <tr key={a.id}><th scope="row">{a.title}</th><td>{a.kind}</td><td>{a.difficulty}</td><td>{a.due_date ? new Date(a.due_date).toLocaleDateString() : '—'}</td><td>{a.assigned}</td><td>{a.in_progress}</td><td>{a.completed}</td></tr>)}</tbody></table></div>}
  </>
}

function Documents({ cid }) {
  const docs = useApi('/api/documents'); const [msg, setMsg] = useState('')
  const pick = async e => {
    const file = e.target.files[0]; if (!file) return
    const form = new FormData(); form.append('file', file); form.append('course_id', cid); setMsg('Uploading and processing ' + file.name + '…')
    try { const r = await upload('/api/documents', form); setMsg('Processing started. It appears below when ready.'); setTimeout(docs.reload, 2500); return r } catch (er) { setMsg(er.message) }
  }
  const mine = (docs.data || []).filter(d => d.course_id === Number(cid))
  return <>
    <div className="card"><h3>Add a document to this course</h3><p className="muted">Enrolled students can open it. Scanned PDFs are supported through OCR.</p>
      <label>PDF file <input type="file" accept="application/pdf" onChange={pick} /></label><div role="status" aria-live="polite">{msg}</div></div>
    <Loading state={docs} />
    <div className="table-wrap"><table><caption>Course documents</caption><thead><tr><th scope="col">Name</th><th scope="col">Status</th><th scope="col">Type</th><th scope="col">Pages</th></tr></thead>
      <tbody>{mine.map(d => <tr key={d.id}><th scope="row">{d.name}</th><td>{d.status}{d.error ? ': ' + d.error : ''}</td><td>{d.pdf_type}</td><td>{d.pages}</td></tr>)}</tbody></table></div>
    <button className="ghost" onClick={docs.reload}>Refresh</button>
  </>
}

export default function TeacherDashboard({ route, go }) {
  const courses = useApi('/api/teacher/courses'); const [cid, setCid] = useState(''); const [title, setTitle] = useState(''); const [err, setErr] = useState('')
  useEffect(() => { if (!cid && courses.data?.length) setCid(String(courses.data[0].id)) }, [courses.data])
  const create = async e => { e.preventDefault(); try { const c = await post('/api/teacher/courses', { title }); setTitle(''); courses.reload(); setCid(String(c.id)) } catch (er) { setErr(er.message) } }
  return <StaffShell role="teacher" title="Teacher dashboard" tabs={TABS} route={route} go={go}>{tab => <>
    <h2>{TABS.find(t => t[0] === tab)[1]}</h2>
    {tab !== 'research' && <div className="card control-grid">
      <label>Course <select value={cid} onChange={e => setCid(e.target.value)}>{(courses.data || []).map(c => <option key={c.id} value={c.id}>{c.title} ({c.students} students){c.is_demo ? ' [demo]' : ''}</option>)}</select></label>
      <form onSubmit={create}><label>New course <input value={title} onChange={e => setTitle(e.target.value)} /></label><button type="submit" disabled={!title.trim()}>Create course</button></form>
      {err && <div className="error-box" role="alert">{err}</div>}</div>}
    {tab === 'research' ? <ResearchDashboard canImport={false} /> : !cid ? <p className="muted">Create a course to begin.</p> :
      tab === 'overview' ? <Overview cid={cid} key={cid} /> : tab === 'topics' ? <Topics cid={cid} key={cid} /> : tab === 'students' ? <Students cid={cid} key={cid} /> :
      tab === 'assignments' ? <Assignments cid={cid} key={cid} /> : <Documents cid={cid} key={cid} />}
  </>}</StaffShell>
}
