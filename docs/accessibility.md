# Accessibility profile, adaptation engine and quality score

## Accessibility Profile

There are no separate "blind mode" / "deaf mode" switches. A student chooses any combination of needs from six categories; the choices are stored per account (`accessibility_profiles.needs`) with optional explicit overrides, and resolved by one function, `services/accessibility.py → adapt(needs, preferences)`. The frontend only translates the resolved configuration into CSS/voice settings (`lib/profile.js → fromConfig`); it makes no decisions of its own.

| Category | Needs |
|---|---|
| Visual | blindness, low vision, high contrast, large text, zoom, audio descriptions, screen-reader optimised content, tactile-ready diagrams |
| Hearing | captions, transcripts, visual notifications, text-first communication |
| Speech / communication | typed interaction, quick action buttons, optional speech-to-text, communication shortcuts |
| Motor | keyboard-first navigation, large controls, reduced precision, no drag-only interaction, optional voice commands |
| Reading / dyslexia | simplified language, increased spacing, read aloud, sentence highlighting, chunked content, reduced clutter |
| Cognitive / learning | focus mode, one concept at a time, step-by-step explanations, hints, repetition, reduced information density |

These are preferences, not diagnoses. Needs combine additively; the most supportive value wins (for example Low vision + Increased spacing gives 140% text *and* 1.9 line height). Explicit overrides win over derived values and are clamped to safe ranges. Unknown needs are rejected by the API.

### What the engine decides

| Decision | Examples |
|---|---|
| Display | font scale, line height, letter/word spacing, contrast, reduced motion/clutter, zoom controls |
| Text | simplified language first, chunking (full / sections / single concept), density |
| Audio | read aloud, auto-announce, describe visuals, sentence highlighting, speech rate |
| Captions | captions, transcripts, visual notifications |
| Equations | LaTeX / spoken / both |
| Graphs | chart + description / description / description + sonification (graph played as pitch) |
| Diagrams | visual + description / description / tactile-ready SVG + description |
| Tables | grid / linearised "column: value" reading for screen readers |
| Learning | focus mode, one concept at a time, step-by-step, default hints, repetition, questions per page |
| Interaction | keyboard-first, large targets, reduced precision, no drag, voice commands, quick actions |
| Representation order | e.g. blindness → spoken equation, audio, graph description, diagram description, accessible table |

Explorer, Practice and Learn read this configuration directly (Learn shows one section at a time for focus mode and "one concept at a time"); the display, captions, read-aloud and sentence-highlighting settings are applied app-wide through the translated profile. The interactive labs offer keyboard-operable sliders and number inputs and never require dragging.

## Accessibility Quality Score

Computed per document from stored processing results (`services/scoring.py`). Every component is 0–100; a component with no evidence is `null` ("not applicable") and is excluded, never replaced by a made-up number.

| Component | Definition |
|---|---|
| Text extraction | % of non-blank pages that produced at least one text-bearing element |
| OCR | mean engine-reported OCR confidence over scanned pages (a failed or unavailable page counts 0) |
| Equations / Tables / Graphs / Diagrams | % of elements of that type whose automatic checks all passed, or that a human reviewer approved or edited |
| Verification | the same rule over all elements |

`overall = Σ wᵢ·scoreᵢ / Σ wᵢ` over the applicable components, with weights text .25, OCR .15, equations .15, tables .15, graphs .10, diagrams .10, verification .10.

Worked example: text 100, OCR n/a, equations 100, tables n/a, graphs n/a, diagrams 100, verification 100 → weights used .25+.15+.10+.10 = .60 → overall 100. If equations drop to 50: (25 + 7.5 + 10 + 10)/.60 = 87.5.

Caveats: element "confidence" is the share of automatic checks passed (a heuristic), not a calibrated probability; OCR confidence is the engine's own estimate; "passed" means the automatic checks found no problem, not that the content was proven correct. Human review is what raises trust, and the human correction rate quantifies how often the automation needed fixing.

## Document accessibility report

`GET /api/documents/{id}/report` (JSON; `?format=html` or `?format=download` for files) contains: document name, pages, PDF type, extracted characters, OCR-required/completed/failed pages and mean confidence, counts of detected equations/tables/graphs/diagrams/undescribed images, verification totals, items awaiting human review with reasons, mean confidence per type, and the score with its breakdown and weights.

## Interface conformance

The interface was built to WCAG 2.2 AA practices: skip link, landmarks, visible focus (3 px outline), labelled controls, `role="status"`/`alert` live regions for processing, errors and feedback, tables with captions and header scopes, a text alternative for every chart, state is also conveyed in text rather than by colour alone, reduced-motion support, and keyboard operation throughout. **It has not been audited.** Automated tests cover rendering and key flows, but no screen-reader, switch-device or user testing with disabled learners has been performed; do that before making any conformance claim.
