import { useState, useEffect, useRef, useImperativeHandle, forwardRef } from 'react'

// Interactive practice questions. All questions come from /api/quiz (generated from the
// document). Progress is computed only from what the student actually answers.
// The component can be driven by voice through the imperative handle exposed to Learn.jsx:
//   enter()               -> reset to the first question, returns spoken intro text
//   voiceCommand(text)     -> interpret a spoken answer/command, returns { say, exit? }
//   count()                -> number of questions
const ORIGIN = { derived: 'From the data', general: 'General knowledge', document: 'From the document' }
const NUM = { one: 0, two: 1, three: 2, four: 3, five: 4, six: 5, seven: 6, eight: 7,
  first: 0, second: 1, third: 2, fourth: 3, fifth: 4, sixth: 5,
  '1': 0, '2': 1, '3': 2, '4': 3, '5': 4, '6': 5 }

const norm = s => (s || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim()

function questionText(q, i, n) {
  const head = `Question ${i + 1} of ${n}. ${q.prompt}`
  if (q.type === 'mcq' || q.type === 'truefalse')
    return head + ' ' + q.options.map((o, k) => `Option ${k + 1}: ${o}.`).join(' ') + ' Say the option, for example, say option one.'
  if (q.type === 'fill') return head + ' Say your answer.'
  return head + ' This is an open question. Say your answer in your own words, then say reveal to hear the document’s answer.'
}

// Map a spoken phrase to an option index: number/ordinal words first, then text similarity.
function matchOption(t, options) {
  const n = norm(t)
  for (const [w, k] of Object.entries(NUM))
    if (new RegExp('\\b' + w + '\\b').test(n) && k < options.length) return k
  let best = -1, bestScore = 1
  options.forEach((o, k) => {
    const on = norm(o); let score = 0
    if (n === on) score = 100
    else if (on && (n.includes(on) || on.includes(n))) score = 40 + Math.min(on.length, n.length)
    else { const set = new Set(on.split(' ')); score = n.split(' ').filter(w => w.length > 2 && set.has(w)).length }
    if (score > bestScore) { bestScore = score; best = k }
  })
  return best
}

function Quiz({ doc, api, say }, ref) {
  const [qz, setQz] = useState(null), [err, setErr] = useState(''), [idx, setIdx] = useState(0), [ans, setAns] = useState({})
  const idxRef = useRef(0), ansRef = useRef({}), qzRef = useRef(null)
  useEffect(() => { idxRef.current = idx }, [idx])
  useEffect(() => { ansRef.current = ans }, [ans])
  useEffect(() => { qzRef.current = qz }, [qz])
  useEffect(() => { setQz(null); setErr(''); setIdx(0); setAns({})
    if (doc) api('/api/quiz/' + doc.id).then(setQz).catch(e => setErr('Could not load questions (' + e.message + ').')) }, [doc])

  const attempted = () => { const qs = qzRef.current?.questions || []; return qs.filter(x => ansRef.current[x.id]?.checked).length }
  const correctN = () => { const qs = qzRef.current?.questions || []; return qs.filter(x => ansRef.current[x.id]?.correct).length }

  // ---- voice control (called from Learn.jsx) ----
  const enter = () => { const qs = qzRef.current?.questions || []; setIdx(0)
    return qs.length ? 'Practice questions. You can answer out loud. ' + questionText(qs[0], 0, qs.length)
      : 'There are no practice questions for this document.' }

  const voiceCommand = raw => {
    const qs = qzRef.current?.questions || []
    if (!qs.length) return { say: 'There are no practice questions for this document.', exit: true }
    const n = qs.length, t = norm(raw), has = (...w) => w.some(x => t.includes(x))
    let i = idxRef.current
    if (has('back to learning', 'stop quiz', 'exit quiz', 'leave quiz', 'stop practice', 'end quiz', 'back to learn'))
      return { say: 'Leaving practice questions.', exit: true }
    if (has('next', 'skip', 'continue')) { i = Math.min(n - 1, i + 1); setIdx(i); return { say: questionText(qs[i], i, n) } }
    if (has('previous', 'go back', 'last question')) { i = Math.max(0, i - 1); setIdx(i); return { say: questionText(qs[i], i, n) } }
    if (has('progress', 'my score', 'how am i doing'))
      return { say: `You have answered ${attempted()} of ${n} questions, ${correctN()} correct so far.` }
    const q = qs[i]
    if (has('repeat', 'say again', 'read again', 'read the question')) return { say: questionText(q, i, n) }

    if (q.type === 'mcq' || q.type === 'truefalse') {
      let chosen
      if (q.type === 'truefalse') chosen = has('true', 'yes', 'correct', 'right') ? 0 : has('false', 'no', 'wrong', 'incorrect') ? 1 : matchOption(t, q.options)
      else chosen = matchOption(t, q.options)
      if (chosen < 0) return { say: "I didn't catch which option you meant. " + questionText(q, i, n) }
      const ok = chosen === q.answer
      setAns(A => ({ ...A, [q.id]: { chosen, checked: true, correct: ok } }))
      return { say: (ok ? 'Correct. ' : `Not quite. The correct answer is option ${q.answer + 1}: ${q.options[q.answer]}. `) + (q.explanation || '') + ' Say next to continue.' }
    }
    if (q.type === 'fill') {
      const guess = raw.trim()
      const ok = guess.toLowerCase() === q.answer.toLowerCase() || (guess && norm(guess).includes(norm(q.answer)))
      setAns(A => ({ ...A, [q.id]: { text: guess, checked: true, correct: !!ok } }))
      return { say: (ok ? 'Correct. ' : `Not quite. The expected answer is ${q.answer}. `) + (q.explanation || '') + ' Say next to continue.' }
    }
    // concept (open, self-assessed)
    const st = ansRef.current[q.id] || {}
    if (st.revealed) {
      if (has('understood', 'i understand', 'got it', 'makes sense')) { setAns(A => ({ ...A, [q.id]: { ...st, checked: true, correct: true } })); return { say: 'Marked as understood. Say next to continue.' } }
      if (has('revise', 'not sure', 'review it', 'need to')) { setAns(A => ({ ...A, [q.id]: { ...st, checked: true, correct: false } })); return { say: 'Marked for revision. Say next to continue.' } }
      return { say: 'You can say, I understood it, or, I need to revise. Or say next to continue.' }
    }
    setAns(A => ({ ...A, [q.id]: { ...st, revealed: true } }))
    return { say: 'The document’s answer is: ' + (q.model_answer || '') + ' If you understood, say I understood it. Otherwise say I need to revise.' }
  }

  useImperativeHandle(ref, () => ({ enter, voiceCommand, count: () => (qz?.questions?.length || 0), ready: () => !!qz }), [qz])

  if (!doc) return null
  if (err) return <p role="alert">{err}</p>
  if (!qz) return <p role="status"><span className="spinner" /> Preparing questions…</p>
  if (qz.count === 0) return <p className="muted">There was not enough content in this document to generate practice questions.</p>

  const qs = qz.questions, q = qs[idx], a = ans[q.id] || {}
  const set = (id, v) => setAns(A => ({ ...A, [id]: { ...A[id], ...v } }))
  const choose = i => !a.checked && set(q.id, { chosen: i })
  const submit = () => { let correct = null
    if (q.type === 'mcq' || q.type === 'truefalse') correct = a.chosen === q.answer
    else if (q.type === 'fill') correct = (a.text || '').trim().toLowerCase() === q.answer.toLowerCase()
    set(q.id, { checked: true, correct }) }
  const selfMark = ok => set(q.id, { checked: true, correct: ok, revealed: true })
  const retry = () => setAns(A => ({ ...A, [q.id]: {} }))

  const done = qs.filter(x => ans[x.id]?.checked).length
  const good = qs.filter(x => ans[x.id]?.correct).length
  const revise = [...new Set(qs.filter(x => ans[x.id]?.checked && !ans[x.id]?.correct).map(x => x.concept).filter(Boolean))]

  const optClass = i => { if (!a.checked) return 'quiz-opt' + (a.chosen === i ? ' active' : '')
    if (i === q.answer) return 'quiz-opt correct'
    if (i === a.chosen) return 'quiz-opt wrong'; return 'quiz-opt' }

  return (<div>
    <p className="muted">Question {idx + 1} of {qs.length} · <span className="badge">{ORIGIN[q.basis] || q.basis}</span></p>
    <div className="bar-track"><div className="bar" style={{ width: (idx + 1) / qs.length * 100 + '%' }} /></div>

    <div role="group" aria-label={'Question ' + (idx + 1)}>
      <p><b>{q.prompt}</b></p>

      {(q.type === 'mcq' || q.type === 'truefalse') && q.options.map((o, i) =>
        <button key={i} className={optClass(i)} disabled={a.checked} onClick={() => choose(i)}>{o}</button>)}

      {q.type === 'fill' && <input aria-label="Your answer" placeholder="Type your answer" value={a.text || ''}
        disabled={a.checked} onChange={e => set(q.id, { text: e.target.value })} style={{ width: 'min(60%,320px)' }} />}

      {q.type === 'concept' && <>
        <p className="muted">This is an open question — write or say your answer, then reveal the document's answer to compare.</p>
        {a.revealed && <div className="feedback ok"><b>Model answer (from the document):</b> {q.model_answer}</div>}</>}
    </div>

    <div className="quiz-nav">
      {q.type === 'concept'
        ? (!a.checked && <><button onClick={() => selfMark(true)} disabled={!a.revealed}>I understood it</button>
            <button className="ghost" onClick={() => selfMark(false)} disabled={!a.revealed}>I need to revise</button>
            {!a.revealed && <button onClick={() => set(q.id, { revealed: true })}>Reveal answer</button>}</>)
        : (!a.checked && <button onClick={submit} disabled={a.chosen == null && !a.text}>Submit</button>)}
      {a.checked && <button className="ghost" onClick={retry}>Try again</button>}
      <button className="ghost" onClick={() => setIdx(i => Math.max(0, i - 1))} disabled={idx === 0}>Previous</button>
      <button className="ghost" onClick={() => setIdx(i => Math.min(qs.length - 1, i + 1))} disabled={idx === qs.length - 1}>{a.checked ? 'Next' : 'Skip'}</button>
      {q.type !== 'concept' && <button className="link" onClick={() => say(q.prompt + '. ' + (q.type !== 'fill' ? q.options.join(', ') : ''), 'question')}>🔊 Read</button>}
    </div>

    <div className="feedback-region" aria-live="polite">
      {a.checked && q.type !== 'concept' && <div className={'feedback ' + (a.correct ? 'ok' : 'no')}>
        <b>{a.correct ? 'Correct!' : 'Not quite.'}</b> {q.explanation}
        {q.type === 'fill' && !a.correct && <> The expected answer was: <b>{q.answer}</b>.</>}</div>}
      {a.checked && q.type === 'concept' && <div className={'feedback ' + (a.correct ? 'ok' : 'no')}>
        {a.correct ? 'Marked as understood.' : 'Marked for revision.'} {q.explanation}</div>}
    </div>

    <div className="card" style={{ marginTop: 18 }} aria-live="polite">
      <b>Your learning progress</b>
      <p>Questions attempted: {done} / {qs.length}<br />
        Correct so far: {good}
        {revise.length > 0 && <><br />Topics to revise: {revise.join(', ')}</>}</p>
      <div className="bar-track"><div className="bar" style={{ width: done / qs.length * 100 + '%' }} /></div>
      <p className="muted">These numbers only count questions you have answered.</p></div>
  </div>)
}

export default forwardRef(Quiz)
