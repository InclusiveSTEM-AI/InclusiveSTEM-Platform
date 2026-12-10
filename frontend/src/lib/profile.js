// Accessibility preferences are user choices, not diagnoses. They are stored in
// this browser only. Users can combine modes freely and reset everything.

export const DEFAULT_SHORTCUTS = {
  enabled: true,
  upload: 'u',
  sample: 's',
  learn: 'l',
  home: 'h',
  tutor: 't',
  help: '?',
  space: true,
  repeat: true,
  escape: true,
}

export const DEFAULT_PROFILE = {
  // speech
  rate: 1,
  detail: 'short',
  volume: 1,
  voice: '',
  auto: false,
  // reading / low vision
  size: 17,
  lh: 1.55,
  lsp: 0,
  theme: 'light',
  contrast: 'normal',
  font: 'system',
  simple: false,
  reducedMotion: false,
  largeTargets: false,
  // hearing / captions
  captions: true,
  autoAnnounce: false,
  autoReadAnswers: false,
  // modes are independent preferences; they do not lock other settings
  modes: {
    blind: false,
    lowVision: false,
    dyslexia: false,
    hearing: false,
    motor: false,
  },
  shortcuts: { ...DEFAULT_SHORTCUTS },
}

export const MODE_INFO = [
  {
    id: 'blind',
    title: 'Voice-first / blind-friendly',
    description: 'Spoken status messages, clear screen-reader landmarks and captions for every spoken answer. Microphone access is always started explicitly.',
  },
  {
    id: 'lowVision',
    title: 'Low vision',
    description: 'Applies larger text, high contrast and larger targets. You can still fine-tune every value.',
  },
  {
    id: 'dyslexia',
    title: 'Dyslexia-friendly reading',
    description: 'Applies a readable sans-serif font, wider spacing and short-line layout. No font is claimed to treat dyslexia.',
  },
  {
    id: 'hearing',
    title: 'Hearing-accessible',
    description: 'Keeps a text transcript of spoken content visible and never relies on sound alone.',
  },
  {
    id: 'motor',
    title: 'Motor-accessible',
    description: 'Enlarges controls and keeps every action keyboard-operable. Numeric inputs accompany every slider.',
  },
]

export const MODE_PRESETS = {
  blind: { captions: true, autoAnnounce: true, autoReadAnswers: true },
  lowVision: { size: 20, contrast: 'high', largeTargets: true },
  dyslexia: { font: 'readable', lh: 1.9, lsp: 0.04, simple: true },
  hearing: { captions: true },
  motor: { largeTargets: true },
}

export function loadProfile() {
  try {
    const raw = localStorage.getItem('inclusivestem.profile.v3') || localStorage.getItem('accessstem.profile.v2')
    const saved = raw ? JSON.parse(raw) : {}
    return {
      ...DEFAULT_PROFILE,
      ...saved,
      // migrate the old high-contrast flag
      contrast: saved.contrast || (saved.hc ? 'high' : DEFAULT_PROFILE.contrast),
      size: Number(saved.size) || DEFAULT_PROFILE.size,
      modes: { ...DEFAULT_PROFILE.modes, ...(saved.modes || {}) },
      shortcuts: { ...DEFAULT_SHORTCUTS, ...(saved.shortcuts || {}) },
    }
  } catch {
    return { ...DEFAULT_PROFILE, modes: { ...DEFAULT_PROFILE.modes }, shortcuts: { ...DEFAULT_SHORTCUTS } }
  }
}

export function saveProfile(profile) {
  try {
    localStorage.setItem('inclusivestem.profile.v3', JSON.stringify(profile))
  } catch {
    // Storage can be unavailable in private browsing; the app still works.
  }
}

export function bodyClasses(profile) {
  return [
    'contrast-' + (profile.contrast || 'normal'),
    'theme-' + (profile.theme || 'light'),
    'font-' + (profile.font || 'system'),
    profile.simple && 'simple',
    profile.reducedMotion && 'reduce-motion',
    profile.largeTargets && 'large-targets',
    profile.modes.blind && 'blind-mode',
    profile.modes.lowVision && 'low-vision-mode',
    profile.modes.dyslexia && 'dyslexia-mode',
    profile.modes.hearing && 'hearing-mode',
    profile.modes.motor && 'motor-mode',
    profile.focusMode && 'focus-mode',
    profile.reduceClutter && 'reduce-clutter',
    profile.noDrag && 'no-drag',
  ].filter(Boolean)
}

export function resetProfile() {
  return {
    ...DEFAULT_PROFILE,
    modes: { ...DEFAULT_PROFILE.modes },
    shortcuts: { ...DEFAULT_SHORTCUTS },
  }
}

// The account's Accessibility Profile is resolved by the backend (services/accessibility.py).
// This only TRANSLATES the resolved configuration into the display/voice knobs the UI already has;
// it makes no decisions of its own.
export function fromConfig(profile, resolved) {
  const c = resolved?.config
  if (!c) return profile
  const needs = new Set(resolved.needs || [])
  const has = (...k) => k.some(x => needs.has(x))
  return {
    ...profile,
    size: Math.round(17 * c.display.font_scale),
    lh: c.display.line_height,
    lsp: c.display.letter_spacing,
    contrast: c.display.contrast === 'high' ? 'high' : profile.contrast === 'high' && !needs.size ? 'high' : 'normal',
    reducedMotion: c.display.reduced_motion || profile.reducedMotion,
    largeTargets: c.interaction.large_targets,
    simple: c.text.simplified || c.display.reduce_clutter,
    reduceClutter: c.display.reduce_clutter,
    focusMode: c.learning.focus_mode,
    noDrag: c.interaction.no_drag,
    captions: c.captions.show || profile.captions,
    autoAnnounce: c.audio.auto_announce,
    autoReadAnswers: c.audio.read_aloud,
    sentenceHighlight: c.audio.sentence_highlight,
    rate: c.audio.rate,
    font: has('increased_spacing', 'simplified_language', 'chunked_content', 'reduced_clutter', 'read_aloud', 'sentence_highlighting') ? 'readable' : profile.font,
    modes: {
      blind: has('blindness', 'screen_reader'),
      lowVision: has('low_vision', 'large_text', 'zoom', 'high_contrast'),
      dyslexia: has('simplified_language', 'increased_spacing', 'sentence_highlighting', 'chunked_content'),
      hearing: has('captions', 'transcripts', 'visual_notifications', 'text_first'),
      motor: has('keyboard_first', 'large_controls', 'reduced_precision', 'no_drag', 'voice_commands'),
    },
  }
}
