import { useState, useEffect } from 'react'

// Side-by-side: the document's own content (left) next to what InclusiveSTEM AI makes of it (right).
// Everything shown comes from the actual processed document — nothing is invented here.
const ORIGIN = { derived: 'Worked out from the data', general: 'General explanation', review: 'Reviewer edit' }
const Badge = ({ o }) => ORIGIN[o] ? <span className="badge">{ORIGIN[o]}</span> : null
const VIEWS = ['Simplified', 'Key points', 'Definitions', 'Questions']

function Original({ e }) {
  if (e.type === 'table' && e.rep.table)
    return <div className="table-wrap"><table><tbody>{e.rep.table.map((r, i) => <tr key={i}>{r.map((c, j) => i ? <td key={j}>{c}</td> : <th key={j}>{c}</th>)}</tr>)}</tbody></table></div>
  if (e.type === 'equation') return <p><code>{e.source}</code></p>
  return <p>{e.source}</p>
}

export default function Compare({ doc, api, say }) {
  const [view, setView] = useState('Simplified')
  const [les, setLes] = useState(null), [quiz, setQuiz] = useState(null), [err, setErr] = useState('')
  useEffect(() => { setLes(null); setQuiz(null); setErr('')
    if (doc) {
      api('/api/learn/' + doc.id).then(setLes).catch(e => setErr('Could not load the analysis (' + e.message + ').'))
      api('/api/quiz/' + doc.id).then(setQuiz).catch(() => {})
    } }, [doc])

  if (!doc) return <><h2>Comparison</h2><div className="empty">Open a document from Home or Analysis first.</div></>
  if (err) return <><h2>Comparison</h2><div className="error-box" role="alert"><p>{err}</p></div></>
  if (!les) return <><h2>Comparison</h2><p role="status"><span className="spinner" /> Preparing the comparison…</p></>

  const terms = []
  les.concepts.forEach(c => { terms.push({ term: c.name, meaning: c.simple_meaning, origin: 'document' })
    c.plain_words.forEach(w => terms.push({ term: w.term, meaning: w.meaning, origin: 'general' })) })
  const seen = new Set()
  const defs = terms.filter(t => !seen.has(t.term.toLowerCase()) && seen.add(t.term.toLowerCase()))

  const Analysis = () => {
    if (view === 'Simplified') return <>{les.overview && <p><b>In simple words.</b> {les.overview}</p>}
      {doc.elements.map(e => <div key={e.id} className="learn-item">
        <span className="tag">{e.type}</span>
        <p>{e.rep.short}</p>
        <button className="link" onClick={() => say(e.rep.detailed || e.rep.short, e.type + ' on page ' + e.page)}>🔊 Listen to explanation</button></div>)}</>
    if (view === 'Key points') return <>{les.important_points.length === 0 && les.takeaways.length === 0 && <p className="muted">The document did not yield distinct key points.</p>}
      <ul>{les.important_points.map((i, k) => <li key={'i' + k}>{i.text} <Badge o={i.origin} /></li>)}
        {les.takeaways.map((i, k) => <li key={'t' + k}>{i.text} <Badge o={i.origin} /></li>)}</ul></>
    if (view === 'Definitions') return defs.length === 0 ? <p className="muted">No key terms were detected.</p>
      : <ul>{defs.map((d, k) => <li key={k}><b>{d.term}:</b> {d.meaning} <Badge o={d.origin} /></li>)}</ul>
    // Questions
    const qs = quiz?.questions || []
    return qs.length === 0 ? <p className="muted">Not enough content to generate practice questions.</p>
      : <><p className="muted">Answer these interactively in Learn Mode.</p>
        <ol>{qs.map(q => <li key={q.id} style={{ margin: '6px 0' }}><span className="tag">{q.type}</span> {q.prompt} <Badge o={q.basis} /></li>)}</ol></>
  }

  return (<><h2>Comparison</h2>
    <p className="muted">The uploaded document on the left; how InclusiveSTEM AI represents the same content on the right. Choose what to compare:</p>
    <div className="compare-controls" role="tablist" aria-label="Comparison view">
      {VIEWS.map(v => <button key={v} role="tab" aria-selected={view === v} className={view === v ? 'on' : ''} onClick={() => setView(v)}>{v}</button>)}</div>
    <div className="compare">
      <div className="col orig"><h3>Original PDF content</h3>
        {doc.elements.length === 0 ? <p className="muted">No text could be extracted from this PDF.</p>
          : doc.elements.map(e => <Original key={e.id} e={e} />)}</div>
      <div className="arrow" aria-hidden="true">↓</div>
      <div className="col"><h3>InclusiveSTEM AI analysis — {view}</h3><Analysis /></div>
    </div>
    <p className="muted">Every item on the right is produced by rule-based analysis of this document and labelled with its origin. Nothing is added that the document does not contain.</p>
  </>)
}
