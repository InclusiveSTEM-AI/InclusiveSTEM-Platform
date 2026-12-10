import { useEffect, useState } from 'react'
import { blobUrl, post } from '../../lib/api.js'
import useApi from '../../hooks/useApi.js'
import { Loading } from '../layout/StaffShell.jsx'
import { percent } from '../charts/Charts.jsx'

const TYPES = ['', 'equation', 'table', 'graph', 'diagram', 'ocr', 'accessibility_description']

function Img({ path, alt }) {
  const [url, setUrl] = useState(''); const [err, setErr] = useState(false)
  useEffect(() => { let u = ''; setUrl(''); setErr(false); blobUrl(path).then(x => { u = x; setUrl(x) }).catch(() => setErr(true)); return () => u && URL.revokeObjectURL(u) }, [path])
  if (err) return <p className="muted">Image not available.</p>
  return url ? <img className="orig-img" src={url} alt={alt} /> : <p className="muted">Loading image…</p>
}

const tableToText = t => (t || []).map(r => r.join(' | ')).join('\n')
const textToTable = s => s.split('\n').map(l => l.split('|').map(c => c.trim())).filter(r => r.some(Boolean))

export default function ReviewQueue() {
  const [status, setStatus] = useState('pending'); const [type, setType] = useState(''); const [sel, setSel] = useState(null)
  const q = useApi('/api/review/queue?status=' + status + (type ? '&review_type=' + type : '')); const stats = useApi('/api/review/stats')
  const [form, setForm] = useState({ description: '', source: '', latex: '', table: '', note: '' }); const [msg, setMsg] = useState(''); const [busy, setBusy] = useState(false)
  const item = (q.data || []).find(i => i.id === sel)
  useEffect(() => {
    if (item) setForm({ description: '', source: item.element?.source || '', latex: item.element?.rep?.latex || '', table: tableToText(item.element?.rep?.table), note: '' })
  }, [sel, item?.status])

  const act = async action => {
    setBusy(true); setMsg('')
    try {
      const body = { action, note: form.note }
      if (action === 'edit') {
        if (form.description.trim()) body.description = form.description
        if (item.element?.source !== form.source) body.source = form.source
        if (item.review_type === 'equation' && form.latex && form.latex !== item.element?.rep?.latex) body.latex = form.latex
        if (item.review_type === 'table' && form.table !== tableToText(item.element?.rep?.table)) body.table = textToTable(form.table)
      }
      await post('/api/review/items/' + item.id + '/action', body)
      setMsg('Recorded: ' + action + '. The accessibility score for this document has been recalculated.')
      q.reload(); stats.reload(); if (action !== 'regenerate') setSel(null)
    } catch (e) { setMsg(e.message) } finally { setBusy(false) }
  }

  const st = stats.data
  return <>
    {st && <div className="stat-grid">
      <div><b>{st.by_status.pending || 0}</b><span>pending</span></div><div><b>{st.by_status.approved || 0}</b><span>approved</span></div>
      <div><b>{st.by_status.edited || 0}</b><span>edited</span></div><div><b>{st.by_status.unresolved || 0}</b><span>unresolved</span></div>
      <div><b>{percent(st.human_correction_rate)}</b><span>human correction rate</span></div></div>}
    {st && <p className="muted">Correction rate: {st.definition}</p>}
    <div className="filters" role="group" aria-label="Queue filters">
      <label>Status <select value={status} onChange={e => { setStatus(e.target.value); setSel(null) }}>{['pending', 'approved', 'edited', 'unresolved', 'all'].map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Type <select value={type} onChange={e => { setType(e.target.value); setSel(null) }}>{TYPES.map(t => <option key={t} value={t}>{t || 'all types'}</option>)}</select></label>
    </div>
    <div role="status" aria-live="polite">{msg}</div>
    <Loading state={q} />
    {q.data && q.data.length === 0 && <div className="empty">Nothing to review with these filters.</div>}
    <div className="review-layout">
      <ul className="plain queue-list" aria-label="Review items">{(q.data || []).map(i => <li key={i.id}>
        <button className={'queue-item' + (i.id === sel ? ' active' : '')} aria-pressed={i.id === sel} onClick={() => { setSel(i.id); setMsg('') }}>
          <span className="tag">{i.review_type}</span> {i.document_name}, page {i.page} <span className="muted">({i.status})</span></button></li>)}</ul>
      {item && <section className="card review-detail" aria-labelledby="rv-h">
        <h3 id="rv-h">{item.review_type} · {item.document_name} · page {item.page}</h3>
        <p><b>Why it was flagged:</b> {item.reason}</p>
        <div className="compare-grid">
          <div><h4>Original (from the PDF)</h4>
            {item.element?.has_image ? <Img path={'/api/documents/' + item.document_id + '/elements/' + item.element_id + '/image'} alt={'Original content on page ' + item.page} /> : <Img path={'/api/documents/' + item.document_id + '/pages/' + item.page + '/image'} alt={'Page ' + item.page} />}
            <pre className="src">{item.element?.source}</pre></div>
          <div><h4>Generated accessible version</h4>
            <p>{item.element?.rep?.short}</p><p className="muted">{item.element?.rep?.detailed}</p>
            {item.element?.rep?.latex && <p>LaTeX: <code>{item.element.rep.latex}</code></p>}
            {item.element?.ocr_confidence != null && <p>OCR confidence: {Math.round(item.element.ocr_confidence)}/100</p>}
            <h4>Automatic checks</h4><ul>{(item.element?.checks || []).map((c, k) => <li key={k}><b>{c.status}</b> {c.check}: {c.detail}</li>)}</ul></div>
        </div>
        <h4>Your correction</h4>
        <label>Corrected source text <textarea rows="3" value={form.source} onChange={e => setForm(f => ({ ...f, source: e.target.value }))} /></label>
        {item.review_type === 'equation' && <label>Corrected LaTeX <input value={form.latex} onChange={e => setForm(f => ({ ...f, latex: e.target.value }))} /></label>}
        {item.review_type === 'table' && <label>Table rows (cells separated by |, one row per line) <textarea rows="5" value={form.table} onChange={e => setForm(f => ({ ...f, table: e.target.value }))} /></label>}
        <label>Corrected accessible description <textarea rows="3" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))} /></label>
        <label>Note <input value={form.note} onChange={e => setForm(f => ({ ...f, note: e.target.value }))} /></label>
        <div className="element-actions">
          <button className="cta" disabled={busy} onClick={() => act('approve')}>Approve</button>
          <button disabled={busy} onClick={() => act('edit')}>Save edit</button>
          <button className="ghost" disabled={busy} onClick={() => act('regenerate')}>Regenerate</button>
          <button className="ghost" disabled={busy} onClick={() => act('unresolved')}>Mark unresolved</button>
        </div>
      </section>}
    </div>
  </>
}
