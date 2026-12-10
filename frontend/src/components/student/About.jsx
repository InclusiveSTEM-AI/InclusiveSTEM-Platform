export default function About({ caps, shortcutText, onNavigate }) {
  const m = k => (caps?.models || []).find(x => x.kind === k)
  const line = (k, label) => { const x = m(k); return <li><b>{label}:</b> {x ? (x.available ? 'available (' + x.engine + ')' : 'not available. ' + x.reason) : 'status unavailable'}</li> }
  return <>
    <h2>About InclusiveSTEM AI</h2>
    <p><b>InclusiveSTEM AI: An AI-Powered Adaptive and Inclusive STEM Learning Platform for Students with Diverse Accessibility Needs.</b></p>
    <section className="card">
      <h3>What it does</h3>
      <ul>
        <li>Reads text PDFs directly and scanned PDFs with OCR, then separates text, equations, tables, graphs, diagrams and figures.</li>
        <li>Converts each into representations that match your accessibility profile, and verifies them (SymPy for equations, NumPy/pandas for graph data).</li>
        <li>Sends anything uncertain to a human accessibility reviewer, and shows an Accessibility Quality Score computed from real results.</li>
        <li>Tutors from your document with cited sources, and adapts practice using a transparent mastery calculation.</li>
      </ul>
    </section>
    <section className="card">
      <h3>What is available on this server</h3>
      <ul>{line('ocr', 'OCR')}{line('vision', 'Vision-language model (figures)')}{line('text', 'Text model (tutor wording)')}{line('embedding', 'Embeddings (retrieval)')}{line('stt', 'Speech-to-text')}{line('tts', 'Text-to-speech')}</ul>
      <p className="muted">Anything marked unavailable falls back honestly: for example the tutor quotes your document instead of generating text, and figures without a vision model are sent for human description.</p>
    </section>
    <section className="card">
      <h3>Limits you should know about</h3>
      <ul>
        <li>The interface follows accessibility guidance but has not been certified by an audit; testing with real assistive technology is still required.</li>
        <li>Confidence figures are heuristics, not calibrated probabilities. Mastery scores describe your recent answers, not your ability.</li>
        <li>Graph values are only reported when they were extracted from the document or read by a vision model and then reviewed.</li>
        <li>Tactile SVGs are digital prototypes and have not been validated on physical tactile output.</li>
        <li>Labs are simplified teaching models, not laboratory-grade simulations.</li>
      </ul>
    </section>
    <section className="card">
      <h3>Your data</h3>
      <p>Your documents, answers and tutor conversations are stored on this server under your account. Your accessibility profile is visible only to you unless you choose to share it with your teachers.</p>
    </section>
    <section className="card">
      <h3>Keyboard shortcuts</h3><p>{shortcutText()}</p>
      <button className="ghost" onClick={() => onNavigate('Accessibility')}>Change shortcuts and accessibility settings</button>
    </section>
  </>
}
