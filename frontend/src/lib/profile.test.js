import { describe, expect, it } from 'vitest'
import { fromConfig, loadProfile } from './profile.js'

const base = () => loadProfile()
const resolved = (needs, over = {}) => ({ needs, config: {
  display: { font_scale: 1.4, line_height: 1.9, letter_spacing: 0.05, contrast: 'high', reduce_clutter: false, reduced_motion: false, ...over.display },
  interaction: { large_targets: true, no_drag: true, ...over.interaction }, text: { simplified: true },
  learning: { focus_mode: false }, captions: { show: false }, audio: { auto_announce: false, read_aloud: false, rate: 1 } } })

describe('fromConfig', () => {
  it('translates the backend configuration into display settings', () => {
    const p = fromConfig(base(), resolved(['low_vision', 'simplified_language', 'no_drag']))
    expect(p.size).toBe(Math.round(17 * 1.4)); expect(p.lh).toBe(1.9); expect(p.contrast).toBe('high')
    expect(p.largeTargets).toBe(true); expect(p.noDrag).toBe(true); expect(p.simple).toBe(true)
    expect(p.modes.lowVision).toBe(true); expect(p.modes.blind).toBe(false)
  })
  it('supports several needs at once', () => {
    const p = fromConfig(base(), resolved(['low_vision', 'sentence_highlighting', 'keyboard_first']))
    expect(p.modes.lowVision && p.modes.dyslexia && p.modes.motor).toBe(true)
  })
  it('leaves the profile untouched without a resolved configuration', () => {
    const b = base(); expect(fromConfig(b, null)).toBe(b)
  })
})
