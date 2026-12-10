import { useEffect, useState } from 'react'
import { api, download, upload } from '../../lib/api.js'
import { BarList } from '../charts/Charts.jsx'

const STAGES = [
  ['uploading', 'Uploading file'], ['validating', 'Checking the file'], ['detecting_type', 'Detecting text or scanned pages'],
  ['extracting', 'Extracting text, running OCR where needed'], ['classifying', 'Classifying content'],
  ['understanding', 'Understanding equations, tables, graphs and diagrams'], ['verifying', 'Verifying and scoring'], ['processed', 'Ready'],
]
const LABEL = { overall: 'Overall', text_extraction: 'Text extraction', ocr: 'OCR', equations: 'Equations', tables: 'Tables', graphs: 'Graphs', diagrams: 'Diagrams', verification: 'Verification' }

export default function Analysis({ proc, procErr, stage, doc, onNavigate, onReset }) {
  const [report, setReport] = useState(null)
  const [mathResult, setMathResult] = useState(null)
  const [mathError, setMathError] = useState('')
  const [mathLoading, setMathLoading] = useState(false)
  const [mathFile, setMathFile] = useState(null)

  async function recognizeMath(file) {
    if (!file) return
    setMathResult(null)
    setMathError('')

    if (!['image/png', 'image/jpeg'].includes(file.type)) {
      setMathError('Please select a PNG or JPEG image.')
      return
    }

    const form = new FormData()
    form.append('image', file)
    setMathLoading(true)

    try {
      const result = await upload('/api/math-ocr/recognize', form)
      setMathResult(result)
    } catch (e) {
      setMathError(e.message)
    } finally {
      setMathLoading(false)
    }
  }
  const [err, setErr] = useState('')
  useEffect(() => {
    setReport(null); setErr('')
    if (proc === 'done' && doc) api('/api/documents/' + doc.id + '/report').then(setReport).catch(e => setErr(e.message))
  }, [proc, doc?.id])

  const idx = Math.max(0, STAGES.findIndex(s => s[0] === stage))
  return <>
    <h2>Document analysis</h2>
    {proc === 'idle' && !doc && <div className="empty">Upload a PDF or choose a sample from Home to begin.</div>}
	  <div className="card">
      <h3>Mathematical Equation Reader</h3>
      <p className="muted">Upload a PNG image containing a mathematical equation or expression. The reader will extract and analyse the mathematics.</p>

      <label htmlFor="math-image">Choose equation image (PNG)</label>
      <input
        id="math-image"
        type="file"
        accept="image/png,image/jpeg,.png,.jpg,.jpeg"
        disabled={mathLoading}
        onChange={e => { setMathFile(e.target.files?.[0] || null); setMathResult(null); setMathError('') }}
      />

      <button type="button" disabled={!mathFile || mathLoading} onClick={() => recognizeMath(mathFile)}>Analyze Equation</button>

      {mathLoading && <p role="status" aria-live="polite">Recognizing mathematical content...</p>}
      {mathError && <div className="error-box" role="alert">{mathError}</div>}

      {mathResult && <>
        <div className={mathResult.ok ? 'notice' : 'error-box'}
          role={mathResult.ok ? 'status' : 'alert'}>
          <strong>
            {mathResult.ok ? 'Expression parsed' : 'Recognition not verified'}
          </strong>
          {' — Confidence: '}{Math.round((mathResult.confidence || 0) * 100)}%
          {mathResult.needs_review && <p>Human review is required. Compare the extracted expression with the original image.</p>}
          {!mathResult.ok && <p>The expression failed mathematical validation or did not meet the OCR confidence threshold. Do not rely on this transcription.</p>}
        </div>
        <p><b>Recognized expression:</b> {mathResult.plain_text || 'Not available'}</p>
        <p><b>LaTeX:</b> <code>{mathResult.latex || 'Not available'}</code></p>
        <p><b>Accessible spoken form:</b> {mathResult.spoken || 'Not available'}</p>
        {mathResult.notes && <p className="muted">{mathResult.notes}</p>}
        {mathResult.checks && <details>
          <summary>Mathematical analysis</summary>
          <pre>{JSON.stringify(mathResult.checks, null, 2)}</pre>
        </details>}
      </>}
    </div>
    {proc === 'processing' && <>
      <p role="status" aria-live="polite"><span className="spinner" /> Current stage: <b>{STAGES[idx][1]}</b> (step {idx + 1} of {STAGES.length})</p>
      <ol className="workflow">{STAGES.map(([id, label], i) => <li key={id} className={i < idx ? 'done' : i === idx ? 'active' : ''}>
        <span className="wf-mark">{i < idx ? '✓' : i === idx ? '…' : i + 1}</span><span className="wf-body"><b>{label}</b></span></li>)}</ol>
    </>}
    {proc === 'error' && <div className="error-box" role="alert">
      <h3>This document could not be processed</h3><p>{procErr}</p>
      <button onClick={onReset}>Try another PDF</button></div>}
    {proc === 'done' && doc && <>
      <div className="card">
        <b>{doc.name}</b> <span className="tag">{doc.domain}</span> <span className="tag">{doc.pdf_type} PDF</span> {doc.is_demo && <span className="tag warn">demo</span>}
        <p className="muted">{doc.pages} page(s) · {doc.elements.length} content block(s) · processed in {doc.seconds}s</p>
        <div className="analysis-actions">
          <button onClick={() => onNavigate('Learn')}>Start Learn Mode</button>
          <button onClick={() => onNavigate('Tutor')}>Ask the AI Tutor</button>
          <button onClick={() => onNavigate('Practice')}>Practice</button>
          <button className="ghost" onClick={() => onNavigate('Explorer')}>Content Explorer</button>
          <button className="ghost" onClick={() => onNavigate('Comparison')}>Comparison</button>
        </div>
      </div>

      <div className="card">
        <h3>Pages</h3>
        <div className="table-wrap"><table>
          <caption>How each page was read</caption>
          <thead><tr><th scope="col">Page</th><th scope="col">Type</th><th scope="col">OCR</th><th scope="col">OCR confidence</th></tr></thead>
          <tbody>{(doc.pages_info || []).map(p => <tr key={p.page}>
            <th scope="row">{p.page}</th><td>{p.kind}</td>
            <td>{p.ocr_status === 'not_needed' ? 'not needed' : p.ocr_status === 'done' ? 'done (' + p.ocr_engine + ')' : p.ocr_status + (p.ocr_note ? ': ' + p.ocr_note : '')}</td>
            <td>{p.ocr_confidence != null ? p.ocr_confidence + ' / 100' + (p.needs_review ? ' (flagged for review)' : '') : '—'}</td></tr>)}</tbody>
        </table></div>
        {doc.diagnostics?.ocr_needed && doc.diagnostics.ocr_failed_pages > 0 && <div className="error-box" role="alert">OCR problem: {doc.diagnostics.ocr_note}</div>}
      </div>

      {err && <div className="notice">{err}</div>}
      {report && <div className="card">
        <h3>Accessibility Quality Score: {report.score.overall == null ? 'n/a' : report.score.overall + ' / 100'}</h3>
        <BarList title="Score breakdown" rows={Object.entries(report.score.components).map(([k, v]) => ({ label: LABEL[k], value: v }))}
          describe="n/a means this document has no content of that kind, so the component is excluded from the score. See docs/accessibility.md for the exact calculation." />
        <p>Detected: {Object.entries(report.detected).map(([k, v]) => k.replace(/_/g, ' ') + ' ' + v).join(' · ')}</p>
        <p>{report.verification.elements_flagged} element(s) flagged for human review; {report.verification.human_resolved} already resolved by a reviewer.</p>
        {report.needs_human_review.length > 0 && <details><summary>Items waiting for review ({report.needs_human_review.length})</summary>
          <ul>{report.needs_human_review.map(i => <li key={i.element_id}>Page {i.page}, {i.type}: {i.reason}</li>)}</ul></details>}
        <p className="muted">{report.confidence_note}</p>
        <div className="element-actions">
          <button className="ghost" onClick={() => download('/api/documents/' + doc.id + '/report?format=html', 'accessibility-report.html')}>Download report (HTML)</button>
          <button className="ghost" onClick={() => download('/api/documents/' + doc.id + '/report?format=download', 'accessibility-report.json')}>Download report (JSON)</button>
        </div>
      </div>}
    </>}
  </>
}
