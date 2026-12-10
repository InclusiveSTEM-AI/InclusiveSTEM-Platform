import { useState } from 'react'
import { post } from '../../lib/api.js'
import useApi from '../../hooks/useApi.js'
import { Loading, NA } from '../layout/StaffShell.jsx'
import { percent } from '../charts/Charts.jsx'

const GROUP_LABEL = { ocr: 'OCR', classification: 'Content classification', equations: 'Equation recognition', tables: 'Table extraction', graphs: 'Graph interpretation', diagrams: 'Diagram understanding' }

function Metric({ label, value, fmt = v => v, note }) {
  const na = value == null || value === NA
  return <div className="metric"><span>{label}</span><b className={na ? 'na' : ''}>{na ? NA : fmt(value)}</b>{note && <small className="muted">{note}</small>}</div>
}

function Imported({ rows }) {
  if (!Array.isArray(rows)) return <p className="na">{NA}</p>
  return <div className="table-wrap"><table><thead><tr><th scope="col">Metric</th><th scope="col">Value</th><th scope="col">n</th><th scope="col">Dataset</th></tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}><th scope="row">{r.metric}</th><td>{r.value}</td><td>{r.n ?? '—'}</td><td>{r.dataset || '—'}</td></tr>)}</tbody></table></div>
}

export default function ResearchDashboard({ canImport }) {
  const [demo, setDemo] = useState(false)
  const s = useApi('/api/research/metrics?include_demo=' + demo, [demo])
  const [json, setJson] = useState(''); const [msg, setMsg] = useState('')
  if (s.loading || s.error) return <Loading state={s} />
  const m = s.data; const p = m.document_processing; const a = m.accessibility; const r = m.rag; const l = m.learning

  const doImport = async () => {
    setMsg('')
    try {
      const parsed = JSON.parse(json); const results = Array.isArray(parsed) ? parsed : parsed.results
      const out = await post('/api/research/evaluation/import', { results }); setMsg('Imported ' + out.imported + ' result(s).'); setJson(''); s.reload()
    } catch (e) { setMsg(e instanceof SyntaxError ? 'That is not valid JSON.' : e.message) }
  }
  const fromFile = e => { const f = e.target.files[0]; if (f) f.text().then(setJson) }

  return <>
    <p className="muted">{m.note}</p>
    <label className="check"><input type="checkbox" checked={demo} onChange={e => setDemo(e.target.checked)} /> Include demo/development data (excluded by default{m.excluded_demo.documents ? '; ' + m.excluded_demo.documents + ' demo document(s) hidden' : ''})</label>

    <section className="card"><h3>Document processing</h3><div className="metric-grid">
      <Metric label="Documents processed" value={p.documents_processed} /><Metric label="Pages processed" value={p.pages_processed} />
      <Metric label="OCR pages (completed)" value={p.ocr_pages} /><Metric label="OCR pages failed or unavailable" value={p.ocr_pages_failed_or_unavailable} />
      <Metric label="Average processing time" value={p.average_processing_seconds} fmt={v => v + ' s'} /><Metric label="Documents failed" value={p.documents_failed} /></div></section>

    <section className="card"><h3>Content understanding (imported evaluation results)</h3>
      <p className="muted">Accuracy figures appear only after a labelled evaluation run is imported (see docs/evaluation.md). The pipeline never reports an accuracy it has not measured.</p>
      {Object.entries(GROUP_LABEL).map(([g, label]) => <div key={g}><h4>{label}</h4><Imported rows={m.content_understanding[g]} /></div>)}</section>

    <section className="card"><h3>Retrieval and tutor grounding</h3><div className="metric-grid">
      <Metric label="Tutor answers" value={r.tutor_answers} /><Metric label="Answers citing a source (groundedness proxy)" value={r.groundedness_proxy} fmt={percent} note={r.groundedness_note} />
      <Metric label="Source coverage (elements indexed)" value={r.source_coverage} fmt={percent} />
      <Metric label="Retrieval accuracy" value={Array.isArray([r.retrieval_accuracy]) && typeof r.retrieval_accuracy === 'object' ? r.retrieval_accuracy.value : NA} fmt={v => v} /></div></section>

    <section className="card"><h3>Accessibility conversion</h3><div className="metric-grid">
      <Metric label="Elements converted" value={a.elements} /><Metric label="Successful conversion rate" value={a.successful_conversion_rate} fmt={percent} />
      <Metric label="Review required" value={a.review_required_percentage} fmt={v => v + '%'} />
      <Metric label="Human correction rate" value={a.human_correction_rate} fmt={percent} note={a.human_correction_definition} />
      <Metric label="Items reviewed by humans" value={a.reviewed_items} /></div></section>

    <section className="card"><h3>Learning</h3><div className="metric-grid">
      <Metric label="Learners with pre- and post-test" value={l.learners_with_pre_and_post} /><Metric label="Pre-test mean accuracy" value={l.pre_test_mean_accuracy} fmt={percent} />
      <Metric label="Post-test mean accuracy" value={l.post_test_mean_accuracy} fmt={percent} /><Metric label="Mean improvement" value={l.mean_improvement} fmt={v => (v >= 0 ? '+' : '') + Math.round(v * 100) + ' pts'} />
      <Metric label="Mean mastery score" value={l.mean_mastery_score} fmt={v => v + '/100'} /></div>
      <p>Mastery states: {Object.entries(l.mastery_distribution).map(([k, v]) => k.replace('_', ' ') + ' ' + v).join(' · ')}</p><p className="muted">{l.note}</p></section>

    {canImport && <section className="card"><h3>Import evaluation results</h3>
      <p className="muted">Paste JSON produced by <code>python -m evaluation.run</code>, in the form <code>{'{"results":[{"group":"ocr","metric":"character_accuracy","value":0.93,"n":120,"dataset":"my-scans"}]}'}</code>.</p>
      <label>JSON file <input type="file" accept="application/json" onChange={fromFile} /></label>
      <label>Or paste JSON <textarea rows="5" value={json} onChange={e => setJson(e.target.value)} /></label>
      <button className="cta" disabled={!json.trim()} onClick={doImport}>Import</button><div role="status" aria-live="polite">{msg}</div></section>}
  </>
}
