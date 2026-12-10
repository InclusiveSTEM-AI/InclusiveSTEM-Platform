import { useEffect, useMemo, useRef, useState } from 'react'
import { api, blobUrl, download } from '../../lib/api.js'
import { useA11y } from '../accessibility/A11yContext.jsx'

const TYPES = ['all', 'text', 'equation', 'table', 'graph', 'diagram', 'image']

function OriginalImage({ doc, element }) {
  const [url, setUrl] = useState(''); const [err, setErr] = useState('')
  const load = () => blobUrl('/api/documents/' + doc.id + '/elements/' + element.id + '/image').then(setUrl).catch(e => setErr(e.message))
  useEffect(() => () => url && URL.revokeObjectURL(url), [url])
  if (err) return <p className="muted">Original image unavailable: {err}</p>
  return url
    ? <img className="orig-img" src={url} alt={'Original ' + element.type + ' from page ' + element.page + ' of the document'} />
    : <button className="ghost" onClick={load}>Show the original from the PDF</button>
}

function Sonify({ doc, element }) {
  const audio = useRef(null); const [state, setState] = useState('')
  const play = async () => {
    setState('Loading sound…')
    try {
      const url = await blobUrl('/api/documents/' + doc.id + '/elements/' + element.id + '/sonify')
      audio.current.src = url; await audio.current.play(); setState('Playing: pitch rises with the value.')
    } catch (e) { setState('Cannot play: ' + e.message) }
  }
  return <span><button className="ghost" onClick={play}>🔈 Play graph as sound</button> <audio ref={audio} onEnded={() => setState('')} /><span role="status" className="muted"> {state}</span></span>
}

export default function Explorer({ doc, filter, setFilter, focusEl, spokenText, say, stop, onAsk }) {
  const { account } = useA11y()
  const cfg = account?.config
  const [page, setPage] = useState('all'); const [concept, setConcept] = useState('all'); const [concepts, setConcepts] = useState([])
  useEffect(() => { if (doc) api('/api/documents/' + doc.id + '/concepts').then(setConcepts).catch(() => setConcepts([])) }, [doc?.id])
  const shown = useMemo(() => (doc?.elements || []).filter(e => (filter === 'all' || e.type === filter) && (page === 'all' || e.page === Number(page))
    && (concept === 'all' || e.concept_id === Number(concept))), [doc, filter, page, concept])
  if (!doc) return <><h2>Content Explorer</h2><div className="empty">Open a document from Home first.</div></>
  const pages = [...new Set(doc.elements.map(e => e.page))].sort((a, b) => a - b)
  const eqMode = cfg?.equations.mode || 'both'
  const linearTables = cfg?.tables.mode === 'accessible_linear'

  return <>
    <h2>Content Explorer</h2>
    <p className="muted">Every element the pipeline extracted, with the accessible representation your profile prefers. Choose an element to hear it, see the original, or ask the tutor.</p>
    <div className="filters" role="group" aria-label="Filters">
      <label>Type <select value={filter} onChange={e => setFilter(e.target.value)}>{TYPES.map(t => <option key={t}>{t}</option>)}</select></label>
      <label>Page <select value={page} onChange={e => setPage(e.target.value)}><option value="all">all</option>{pages.map(p => <option key={p}>{p}</option>)}</select></label>
      <label>Concept <select value={concept} onChange={e => setConcept(e.target.value)}><option value="all">all</option>{concepts.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <span className="muted" role="status">{shown.length} of {doc.elements.length} elements</span>
    </div>
    {shown.length === 0 && <div className="empty">No elements match these filters.</div>}
    {shown.map(e => {
      const r = e.rep || {}
      return (
        <div className={'card element-card' + (focusEl === e.id ? ' focus-target' : '')} key={e.id} id={'el-' + e.id} tabIndex={-1} aria-labelledby={'el-h-' + e.id}>
          <h3 id={'el-h-' + e.id}><span className="tag">{e.type}</span>{e.role === 'heading' && <span className="tag">heading</span>} {e.id}
            <span className="muted"> · page {e.page}</span>
            {e.status === 'REVIEW' && <span className="tag warn">{e.review === 'pending' ? 'awaiting review' : e.review}</span>}
            {e.review === 'approved' || e.review === 'edited' ? <span className="tag ok">human-verified</span> : null}
            {e.origin === 'ocr' && e.ocr_confidence != null && <span className="tag">OCR {Math.round(e.ocr_confidence)}/100</span>}</h3>
          <p>{spokenText(e)}</p>

          {e.type === 'equation' && <div>
            {eqMode !== 'spoken' && r.latex && <p>LaTeX: <code>{r.latex}</code></p>}
            {eqMode !== 'latex' && r.spoken && <p>Spoken: {r.spoken}</p>}
            {r.rearranged && Object.keys(r.rearranged).length > 0 && <details open={cfg?.learning.step_by_step}><summary>Step-by-step rearrangements (verified with SymPy)</summary>
              <ul>{Object.entries(r.rearranged).map(([k, v]) => <li key={k}>Solve for {k}: {k} = {v.join(' or ')}</li>)}</ul></details>}
            {r.verification && <p className="muted">Symbolic check: {r.verification.ok ? 'parsed successfully' : 'could not be verified (' + r.verification.error + ')'}</p>}
          </div>}

          {e.type === 'table' && r.table && (linearTables
            ? <ol>{r.table.slice(1).map((row, i) => <li key={i}>{row.map((c, j) => r.table[0][j] + ': ' + c).join(', ')}</li>)}</ol>
            : <div className="table-wrap"><table><caption>Table from page {e.page}</caption>
              <tbody>{r.table.map((row, i) => <tr key={i}>{row.map((c, j) => i ? (j ? <td key={j}>{c}</td> : <th key={j} scope="row">{c}</th>) : <th key={j} scope="col">{c}</th>)}</tr>)}</tbody></table></div>)}
          {e.type === 'table' && r.summary && <p>Trends: {r.summary}</p>}

          {e.type === 'graph' && <div>
            {r.axes && <p>x-axis: {r.axes.x || 'not found'} · y-axis: {r.axes.y || 'not found'}</p>}
            {r.data?.length > 0
              ? <details><summary>{r.data.length} extracted data points</summary><div className="table-wrap"><table><caption>Extracted graph data</caption>
                <thead><tr><th scope="col">x</th><th scope="col">y</th></tr></thead><tbody>{r.data.map((p, i) => <tr key={i}><td>{p[0]}</td><td>{p[1]}</td></tr>)}</tbody></table></div></details>
              : <p className="muted">No data points could be extracted, so no values are reported.</p>}
          </div>}

          {(e.type === 'graph' || e.type === 'diagram' || e.type === 'image') && e.bbox && <OriginalImage doc={doc} element={e} />}
          {r.svg && <div><b>Tactile-ready digital representation (prototype, not physically validated)</b>
            <div dangerouslySetInnerHTML={{ __html: r.svg }} style={{ width: 220 }} /></div>}

          <div className="element-actions">
            <button onClick={() => say(spokenText(e), e.type + ' on page ' + e.page)}>🔊 Play audio</button>
            <button className="ghost" onClick={stop}>Stop</button>
            {e.type === 'graph' && r.data?.length >= 2 && <Sonify doc={doc} element={e} />}
            {e.type === 'table' && r.table && <button className="ghost" onClick={() => download('/api/documents/' + doc.id + '/elements/' + e.id + '/table?format=csv', 'table-' + e.id + '.csv')}>Download accessible table (CSV)</button>}
            {r.svg && <button className="ghost" onClick={() => download('/api/documents/' + doc.id + '/elements/' + e.id + '/svg', 'tactile-' + e.id + '.svg')}>Download tactile-ready SVG</button>}
            <button className="ghost" onClick={() => onAsk(e)}>Ask the tutor about this {e.type}</button>
          </div>
        </div>)
    })}
  </>
}
