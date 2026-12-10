export default function Home({ samples, docs, caps, shortcuts, pickFile, loadSample, onUseSample, goLearn, goTutor, onNavigate, doc, announce, openDocById }) {
  const models = caps?.models || []
  return <>
    <section className="hero">
      <h1>Learn STEM your way.</h1>
      <p>InclusiveSTEM AI turns STEM documents, including scanned pages, equations, tables, graphs and diagrams, into representations
        that fit your accessibility profile. It verifies what it generates, tutors you from your own document, and adapts practice to what you have actually mastered.</p>
      <p className="steps">Upload → Understand → Convert → Verify → Learn → Practice → Adapt.</p>
      <div className="hero-actions">
        <button className="cta" onClick={pickFile}>Choose a PDF</button>
        <button className="ghost" onClick={() => samples[0] ? loadSample(samples[0].id) : onUseSample()}>Try a sample</button>
        <button className="ghost" onClick={() => onNavigate('Accessibility')}>Set up my accessibility profile</button>
        <button className="ghost" onClick={() => onNavigate('Labs')}>Open the STEM labs</button>
      </div>
    </section>

    <div className="card">
      <h3>Upload a STEM document (PDF)</h3>
      <p className="muted">Text-based and scanned PDFs are both supported (scanned pages use OCR). Press <kbd>{shortcuts.upload || 'U'}</kbd> or use the button.</p>
      <button className="cta" onClick={pickFile}>Choose PDF</button>
    </div>

    <div className="card">
      <h3>Sample documents</h3>
      <p className="muted">Synthetic demonstration PDFs, processed by the same pipeline as a real upload and marked as demo data.</p>
      {samples.length === 0
        ? <p className="muted">No samples found. Run <code>python make_sample.py</code> in the backend folder.</p>
        : <div className="grid">{samples.map(s => <div className="sample-card" key={s.id}><span className="subj">{s.subject}</span><b>{s.title}</b><button onClick={() => loadSample(s.id)}>Use sample</button></div>)}</div>}
    </div>

    <div className="card">
      <h3>What you can do</h3>
      <div className="feature-grid">
        <div><b>Learn Mode</b><p>A step-by-step lesson built only from your document.</p><button className="link" onClick={goLearn}>Open Learn Mode</button></div>
        <div><b>AI Tutor</b><p>Ask questions. Answers cite the document, page and section.</p><button className="link" onClick={goTutor}>Ask the tutor</button></div>
        <div><b>Adaptive practice</b><p>Questions chosen from your measured mastery of each concept.</p><button className="link" onClick={() => doc ? onNavigate('Practice') : announce('Open a document first to start practice.')}>Start practice</button></div>
        <div><b>My progress</b><p>Mastery, accuracy and recommendations from your real activity.</p><button className="link" onClick={() => onNavigate('Dashboard')}>Open my progress</button></div>
      </div>
    </div>

    <div className="card">
      <h3>What is running on this server</h3>
      {models.length === 0 ? <p className="muted">Status unavailable.</p> :
        <div className="status-cards">{models.map(m => (
          <div className="status-card" key={m.kind}>
            <b>{m.kind.toUpperCase()} <span className={'tag ' + (m.available ? 'ok' : 'warn')}>{m.available ? 'available' : 'not installed'}</span></b>
            <span>{m.available ? m.engine : m.reason}</span>
            {!m.available && m.setup && <span className="muted">{m.setup}</span>}
          </div>))}</div>}
      <p className="muted">When a model is missing the feature shows its status and a fallback. Nothing is simulated.</p>
    </div>

    {docs.length > 0 && <div className="card">
      <h3>My documents</h3>
      {docs.map(d => <div key={d.id} className="recent-doc">
        <span>{d.name} <span className="tag">{d.domain}</span> {d.is_demo && <span className="tag warn">demo</span>} · {d.status === 'processed' ? d.elements + ' elements, ' + d.pdf_type + ' PDF' : d.status}</span>
        {d.status === 'processed' && <button className="link" onClick={() => openDocById(d.id)}>Open</button>}
      </div>)}
    </div>}
  </>
}
