import { useState } from 'react'
import { post, api } from '../../lib/api.js'
import useApi from '../../hooks/useApi.js'
import StaffShell, { Loading } from '../layout/StaffShell.jsx'
import ReviewQueue from '../reviewer/ReviewQueue.jsx'
import ResearchDashboard from '../research/ResearchDashboard.jsx'

const TABS = [['system', 'System'], ['users', 'Users and roles'], ['documents', 'Documents'], ['courses', 'Courses'], ['errors', 'Errors'], ['review', 'Review queue'], ['research', 'Research'], ['settings', 'Settings']]
const ROLES = ['student', 'teacher', 'reviewer', 'admin']
const mb = b => (b / 1048576).toFixed(1) + ' MB'

function System() {
  const s = useApi('/api/admin/system'); const p = useApi('/api/admin/processing')
  if (s.loading || s.error) return <Loading state={s} />
  const d = s.data
  return <>
    <div className="stat-grid"><div><b>{d.database.ok ? 'OK' : 'DOWN'}</b><span>database ({d.database.dialect})</span></div><div><b>{d.counts.users}</b><span>users</span></div>
      <div><b>{d.counts.documents}</b><span>documents</span></div><div><b>{d.counts.attempts}</b><span>practice attempts</span></div>
      <div><b>{mb(d.storage.uploads_bytes)}</b><span>uploads</span></div><div><b>{mb(d.storage.disk_free_bytes)}</b><span>disk free</span></div></div>
    <section className="card"><h3>Model status</h3>
      <div className="status-cards">{d.models.map(m => <div className="status-card" key={m.kind}><b>{m.kind.toUpperCase()} <span className={'tag ' + (m.available ? 'ok' : 'warn')}>{m.available ? 'available' : 'unavailable'}</span></b>
        <span>{m.engine || '—'}</span>{!m.available && <><span>{m.reason}</span><span className="muted">{m.setup}</span></>}</div>)}</div>
      <p className="muted">Retrieval: {d.rag.vector_store}, embeddings {d.rag.embedding_provider}{d.rag.note ? '. ' + d.rag.note : ''}</p></section>
    {p.data && <section className="card"><h3>Processing</h3>
      <p>Status: {Object.entries(p.data.by_status).map(([k, v]) => k + ' ' + v).join(' · ')}. PDF types: {Object.entries(p.data.by_pdf_type).map(([k, v]) => k + ' ' + v).join(' · ')}.</p>
      <p>{p.data.pages_processed} pages processed, {p.data.ocr_pages} via OCR, {p.data.ocr_failed_pages} OCR failures. Average {p.data.average_seconds ?? 'n/a'} s. Review queue: {Object.entries(p.data.review_queue).map(([k, v]) => k + ' ' + v).join(' · ') || 'empty'}.</p></section>}
  </>
}

function Users() {
  const u = useApi('/api/admin/users'); const [f, setF] = useState({ email: '', display_name: '', password: '', role: 'student' }); const [msg, setMsg] = useState('')
  const set = p => setF(x => ({ ...x, ...p }))
  const patch = async (id, body) => { setMsg(''); try { await post('/api/admin/users/' + id, body, 'PATCH'); u.reload(); setMsg('Updated. Their current sessions were ended so the change applies immediately.') } catch (e) { setMsg(e.message) } }
  const create = async e => { e.preventDefault(); setMsg(''); try { await post('/api/admin/users', f); setF({ email: '', display_name: '', password: '', role: 'student' }); u.reload(); setMsg('User created.') } catch (er) { setMsg(er.message) } }
  return <>
    <form className="card control-grid" onSubmit={create}><h3>Create a user</h3>
      <label>Name <input required value={f.display_name} onChange={e => set({ display_name: e.target.value })} /></label>
      <label>Email <input type="email" required value={f.email} onChange={e => set({ email: e.target.value })} /></label>
      <label>Temporary password <input type="password" required autoComplete="new-password" value={f.password} onChange={e => set({ password: e.target.value })} /></label>
      <label>Role <select value={f.role} onChange={e => set({ role: e.target.value })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select></label>
      <button className="cta" type="submit">Create</button></form>
    <div role="status" aria-live="polite">{msg}</div><Loading state={u} />
    {u.data && <div className="table-wrap"><table><caption>All users</caption>
      <thead><tr><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Role</th><th scope="col">Active</th><th scope="col">Last sign-in</th></tr></thead>
      <tbody>{u.data.map(x => <tr key={x.id}><th scope="row">{x.display_name}{x.is_demo && <span className="tag warn">demo</span>}</th><td>{x.email}</td>
        <td><label className="sr-only" htmlFor={'r' + x.id}>Role for {x.display_name}</label><select id={'r' + x.id} value={x.role} onChange={e => patch(x.id, { role: e.target.value })}>{ROLES.map(r => <option key={r}>{r}</option>)}</select></td>
        <td><label className="check"><input type="checkbox" checked={x.is_active} onChange={e => patch(x.id, { is_active: e.target.checked })} /> <span className="sr-only">Active for {x.display_name}</span>{x.is_active ? 'yes' : 'no'}</label></td>
        <td>{x.last_login ? new Date(x.last_login).toLocaleString() : 'never'}</td></tr>)}</tbody></table></div>}
  </>
}

function Documents() {
  const d = useApi('/api/admin/documents'); const [msg, setMsg] = useState('')
  const del = async x => { if (!window.confirm('Delete “' + x.name + '” and its extracted content?')) return; try { await api('/api/documents/' + x.id, { method: 'DELETE' }); d.reload(); setMsg('Deleted ' + x.name) } catch (e) { setMsg(e.message) } }
  return <><div role="status" aria-live="polite">{msg}</div><Loading state={d} />
    {d.data && <div className="table-wrap"><table><caption>All documents</caption><thead><tr><th scope="col">Name</th><th scope="col">Owner</th><th scope="col">Status</th><th scope="col">Type</th><th scope="col">Pages</th><th scope="col">Size</th><th scope="col">Seconds</th><th scope="col">Action</th></tr></thead>
      <tbody>{d.data.map(x => <tr key={x.id}><th scope="row">{x.name}{x.is_demo && <span className="tag warn">demo</span>}</th><td>{x.owner || '—'}</td><td>{x.status}{x.error ? ': ' + x.error : ''}</td><td>{x.pdf_type}</td><td>{x.pages}</td><td>{mb(x.size_bytes)}</td><td>{x.seconds}</td>
        <td><button className="link" onClick={() => del(x)}>Delete {x.name}</button></td></tr>)}</tbody></table></div>}</>
}

function Courses() {
  const c = useApi('/api/admin/courses'); const [title, setTitle] = useState(''); const [msg, setMsg] = useState('')
  const create = async e => { e.preventDefault(); try { await post('/api/teacher/courses', { title }); setTitle(''); c.reload() } catch (er) { setMsg(er.message) } }
  const del = async x => { if (!window.confirm('Delete course “' + x.title + '”? Documents stay, enrolments and assignments are removed.')) return; try { await api('/api/admin/courses/' + x.id, { method: 'DELETE' }); c.reload() } catch (e) { setMsg(e.message) } }
  return <><form className="card control-grid" onSubmit={create}><label>New course <input value={title} onChange={e => setTitle(e.target.value)} /></label><button type="submit" disabled={!title.trim()}>Create</button></form>
    <div role="status" aria-live="polite">{msg}</div><Loading state={c} />
    {c.data && <div className="table-wrap"><table><caption>Courses</caption><thead><tr><th scope="col">Title</th><th scope="col">Students</th><th scope="col">Teacher id</th><th scope="col">Action</th></tr></thead>
      <tbody>{c.data.map(x => <tr key={x.id}><th scope="row">{x.title}{x.is_demo && <span className="tag warn">demo</span>}</th><td>{x.students}</td><td>{x.teacher_id ?? '—'}</td><td><button className="link" onClick={() => del(x)}>Delete {x.title}</button></td></tr>)}</tbody></table></div>}</>
}

function Errors() {
  const [level, setLevel] = useState('all'); const e = useApi('/api/admin/errors?level=' + level, [level])
  return <><label>Level <select value={level} onChange={ev => setLevel(ev.target.value)}><option value="all">warnings and errors</option><option value="error">errors only</option><option value="warning">warnings only</option></select></label>
    <Loading state={e} />{e.data && (e.data.length === 0 ? <div className="empty">No events recorded.</div> :
      <div className="table-wrap"><table><caption>Processing errors and warnings</caption><thead><tr><th scope="col">When</th><th scope="col">Level</th><th scope="col">Category</th><th scope="col">Message</th><th scope="col">Detail</th></tr></thead>
        <tbody>{e.data.map(x => <tr key={x.id}><td>{new Date(x.at).toLocaleString()}</td><td>{x.level}</td><td>{x.category}</td><td>{x.message}</td><td><code>{JSON.stringify(x.detail)}</code></td></tr>)}</tbody></table></div>)}
    <button className="ghost" onClick={e.reload}>Refresh</button></>
}

function Settings() {
  const c = useApi('/api/admin/config'); const [msg, setMsg] = useState('')
  if (c.loading || c.error) return <Loading state={c} />
  const ed = c.data.editable
  const save = async body => { try { await post('/api/admin/config', body, 'PATCH'); c.reload(); setMsg('Saved.') } catch (e) { setMsg(e.message) } }
  return <section className="card"><h3>Runtime settings</h3>
    <label className="check"><input type="checkbox" checked={ed.allow_signup} onChange={e => save({ allow_signup: e.target.checked })} /> Allow students to create their own accounts</label>
    <label>Maximum upload size (MB) <input type="number" min="1" max="200" defaultValue={ed.max_upload_mb} onBlur={e => save({ max_upload_mb: Number(e.target.value) })} /></label>
    <label>Maximum pages per PDF <input type="number" min="1" max="1000" defaultValue={ed.max_pdf_pages} onBlur={e => save({ max_pdf_pages: Number(e.target.value) })} /></label>
    <div role="status" aria-live="polite">{msg}</div>
    <p className="muted">{c.data.note} Database: {c.data.read_only.database}. Token lifetime: {c.data.read_only.token_hours} h.</p></section>
}

export default function AdminDashboard({ route, go }) {
  return <StaffShell role="admin" title="Administration" tabs={TABS} route={route} go={go}>{tab => <>
    <h2>{TABS.find(t => t[0] === tab)[1]}</h2>
    {tab === 'system' ? <System /> : tab === 'users' ? <Users /> : tab === 'documents' ? <Documents /> : tab === 'courses' ? <Courses /> : tab === 'errors' ? <Errors /> :
      tab === 'review' ? <ReviewQueue /> : tab === 'research' ? <ResearchDashboard canImport /> : <Settings />}
  </>}</StaffShell>
}
