import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AuthProvider } from '../auth/AuthContext.jsx'
import Shell from '../layout/Shell.jsx'
import { setToken } from '../../lib/api.js'
import { mockFetch } from '../../test/setup.js'

const DOC = { id: 'd1', name: 'physics.pdf', domain: 'physics', pages: 1, status: 'processed', stage: 'processed', pdf_type: 'text', seconds: 1.2, is_demo: false,
  diagnostics: {}, pages_info: [{ page: 1, kind: 'text', ocr_status: 'not_needed', ocr_confidence: null }],
  elements: [{ id: 'd1-p1-e1', page: 1, type: 'equation', source: 'V = I * R', rep: { short: 'Equation: V equals I times R.', spoken: 'V equals I times R', latex: 'V = I R', rearranged: { I: ['V/R'] } }, checks: [], status: 'PASS', review: 'not_required', concept_id: 1 }] }

const routes = {
  'GET /api/auth/me': () => [200, { id: 1, email: 's@x.co', display_name: 'Sam', role: 'student' }],
  'GET /api/accessibility/profile': () => [200, { needs: ['low_vision'], preferences: {}, share_with_teachers: false, config: {
    display: { font_scale: 1.4, line_height: 1.5, letter_spacing: 0, contrast: 'high', reduce_clutter: false, reduced_motion: false }, interaction: { large_targets: true, no_drag: false, keyboard_first: false, quick_actions: false },
    text: { simplified: false, chunking: 'full' }, learning: { focus_mode: false, questions_per_page: 5, show_hints: false, step_by_step: false }, captions: { show: false, transcripts: false }, audio: { auto_announce: false, read_aloud: false, rate: 1, describe_visuals: false },
    graphs: { mode: 'chart_and_description' }, diagrams: { mode: 'visual_and_description' }, tables: { mode: 'visual' }, equations: { mode: 'both' } } }],
  'GET /api/accessibility/catalog': () => [200, { note: 'Preferences, not diagnoses.', categories: [{ id: 'visual', label: 'Visual', needs: [{ id: 'low_vision', label: 'Low vision' }] }] }],
  'GET /api/documents': () => [200, [{ id: 'd1', name: 'physics.pdf', domain: 'physics', status: 'processed', elements: 1, pdf_type: 'text', is_demo: false }]],
  'GET /api/samples': () => [200, { samples: [{ id: 'physics_ohms_law', title: 'Physics Ohms Law', subject: 'Physics' }] }],
  'GET /api/capabilities': () => [200, { models: [{ kind: 'ocr', available: true, engine: 'tesseract' }, { kind: 'tts', available: false, engine: '', reason: 'Piper not found', setup: 'Install Piper' }] }],
  'GET /api/documents/d1': () => [200, DOC],
  'GET /api/documents/d1/concepts': () => [200, [{ id: 1, name: 'Ohm' }]],
  'GET /api/documents/d1/report': () => [200, { score: { overall: 91.2, components: { text_extraction: 100, ocr: null, equations: 100 } }, detected: { equations: 1 }, verification: { elements_flagged: 0, human_resolved: 0 }, needs_human_review: [], confidence_note: 'Heuristic.' }],
  'GET /api/student/dashboard': () => [200, { current_document: null, totals: { attempted: 0, answered: 0, correct: 0, incorrect: 0, skipped: 0, accuracy: null }, accuracy_trend: [],
    concepts: { mastered: [], learning: [], needs_revision: [], total_studied: 0 }, recent_activity: [], active_days_last_7: 0, recommendations: [{ kind: 'start', concept_id: null, message: 'Open or upload a document.', params: {} }] }],
  'GET /api/student/assignments': () => [200, []],
  'GET /api/practice/d1': () => [200, { doc_id: 'd1', difficulty: 'beginner', adaptive: { concept: 'Ohm', reason: 'You have not practised this concept yet.', rule: 'rule' },
    questions: [{ id: 5, prompt: 'What is V?', type: 'mcq', difficulty: 'beginner', options: ['Voltage', 'Volume'], concept: 'Ohm' }] }],
  'POST /api/practice/attempt': () => [200, { recorded: { correct: true, skipped: false }, correct: true, correct_answer: 'Voltage', explanation: 'V is voltage.', accessible_explanation: 'The correct answer is: Voltage.', mastery: { concept: 'Ohm', mastery_score: 40, state: 'learning', correct: 1, incorrect: 0, skipped: 0 }, recommendations: [] }],
  'GET /api/tutor/status': () => [200, { llm: false, modes: [], quick_actions: [] }],
}

const mount = async () => {
  setToken('tok'); mockFetch(routes)
  render(<AuthProvider><Shell /></AuthProvider>)
  return screen.findByRole('heading', { name: /Learn STEM your way/ })
}
const nav = () => within(screen.getByRole('navigation'))

describe('student workspace', () => {
  it('mounts, shows model status honestly and lists my documents', async () => {
    await mount()
    expect(await screen.findByText('not installed')).toBeInTheDocument()
    expect(screen.getByText(/Piper not found/)).toBeInTheDocument()
    expect(screen.getByText('physics.pdf', { exact: false })).toBeInTheDocument()
  })
  it('every tab renders without crashing with a document open', async () => {
    await mount()
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    for (const label of ['My Progress', 'Analysis', 'Learn', 'AI Tutor', 'Practice', 'Interactive Labs', 'Comparison', 'Explorer', 'Audio Library', 'Accessibility Report', 'My Accessibility', 'About']) {
      await userEvent.click(nav().getByRole('button', { name: label }))
      expect(screen.getAllByRole('heading').length).toBeGreaterThan(0)
    }
  })
  it('Explorer shows the equation with LaTeX and verified rearrangement', async () => {
    await mount(); await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    await userEvent.click(nav().getByRole('button', { name: 'Explorer' }))
    expect(await screen.findByText('V = I R')).toBeInTheDocument()
    expect(screen.getByText(/verified with SymPy/)).toBeInTheDocument()
  })
  it('Practice grades on the server, then reveals the answer and mastery', async () => {
    await mount(); await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    await userEvent.click(nav().getByRole('button', { name: 'Practice' }))
    expect(await screen.findByText('What is V?')).toBeInTheDocument()
    expect(screen.queryByText(/The answer is/)).toBeNull()                     // not shown before answering
    await userEvent.click(screen.getByLabelText('Voltage')); await userEvent.click(screen.getByRole('button', { name: 'Check answer' }))
    expect(await screen.findByText(/The answer is: Voltage/)).toBeInTheDocument()
    expect(screen.getByText(/mastery 40\/100/)).toBeInTheDocument()
  })
  it('the progress dashboard never invents numbers for a new learner', async () => {
    await mount(); await userEvent.click(nav().getByRole('button', { name: 'My Progress' }))
    expect(await screen.findByText(/No answered questions yet/)).toBeInTheDocument()
    expect(screen.getByText('questions attempted').previousSibling).toHaveTextContent('0')
  })
})

describe('sentence highlighting', () => {
  it('marks the sentence currently being read when the profile asks for it', async () => {
    const utterances = []
    window.SpeechSynthesisUtterance = function (text) { this.text = text; utterances.push(this) }
    window.speechSynthesis = { speak: () => {}, cancel: () => {}, getVoices: () => [], pause: () => {}, resume: () => {}, addEventListener: () => {}, removeEventListener: () => {} }
    setToken('tok')
    mockFetch({ ...routes, 'GET /api/accessibility/profile': () => [200, { needs: ['sentence_highlighting'], preferences: {}, share_with_teachers: false,
      config: { ...JSON.parse(JSON.stringify(routes['GET /api/accessibility/profile']()[1].config)), audio: { auto_announce: false, read_aloud: true, rate: 1, describe_visuals: false, sentence_highlight: true } }}] })
    render(<AuthProvider><Shell /></AuthProvider>)
    await userEvent.click(await screen.findByRole('button', { name: 'Open' }))
    await userEvent.click(nav().getByRole('button', { name: 'Explorer' }))
    await userEvent.click(await screen.findByRole('button', { name: /Play audio/ }))
    utterances[0].onstart()
    const panel = await screen.findByRole('region', { name: /current sentence highlighted/ })
    expect(panel.querySelector('.hl')).not.toBeNull()
    expect(panel.querySelector('[aria-current="true"]')).not.toBeNull()
  })
})
