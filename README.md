# InclusiveSTEM AI

**Learn STEM your way.**

*InclusiveSTEM AI: An AI-Powered Adaptive and Inclusive STEM Learning Platform for Students with Diverse Accessibility Needs*

A research platform that converts STEM documents (including scanned pages, equations, tables, graphs and diagrams) into accessible representations, verifies what it generates, adapts to each student's accessibility profile, tutors from the student's own document with cited sources, and adapts practice to measured mastery. Teachers, accessibility reviewers and administrators each have their own dashboard.

> Status: a working, tested research prototype. It has **not** been evaluated with learners or audited for accessibility conformance, and several optional model integrations were written but could not be run in the development environment. See [Limitations](#19-limitations) and [`docs/ai-models.md`](docs/ai-models.md) before making any claim about it.

## 1–3. Problem, motivation, research gap

STEM material mixes text, equations, tables, graphs, diagrams and scanned pages. A blind student, a student with dyslexia, a deaf student and a student with a motor impairment need different representations of the *same* content, and conversion errors in mathematics or graphs are silent and costly. Typical tools stop at "PDF to audio": they ignore scanned pages, cannot verify equations or graph values, treat accessibility as a single mode, and give no feedback loop into learning.

**Gap addressed here:** content-aware conversion with explicit verification and human review, multi-need accessibility profiles resolved in one place, and a measurable learning loop, with honest reporting of what was and was not verified (human correction rate, per-component quality score, "evaluation data not available" instead of invented figures).

## 4. Proposed solution

```
PDF → detect text / scanned pages → extract (PyMuPDF) or OCR → segment → classify
    → understand (equations, tables, graphs, diagrams, figures) → verify (SymPy, NumPy/pandas, checks)
    → PASS or human REVIEW → accessible content + Accessibility Quality Score
    → Learn → Tutor (RAG, cited) → Practice → mastery → recommendations → dashboards
```

## 5. Key features

* **Documents:** validation; per-page text/scanned detection; real OCR (PaddleOCR or Tesseract) with confidence and review flags; heading detection; native table extraction; figure region detection; processing stages shown live.
* **Mathematics:** SymPy parsing and verification (never an LLM), LaTeX, spoken form, rearrangements, roots; injection-safe parser.
* **Graphs:** NumPy/pandas analysis (trend, extremes, regions, linear fit) on *extracted* points only, sonification (graph as pitch), tactile-ready SVG prototype.
* **Tables:** screen-reader-friendly view, trend summary, CSV/HTML download.
* **Accessibility Profile:** multi-select across visual, hearing, speech, motor, reading and cognitive needs, resolved by a single engine; sentence highlighting; focus / one-concept Learn Mode.
* **AI Tutor:** hybrid lexical + vector retrieval, page/section citations, refuses unsupported document-specific questions, quick-action buttons, modes including explain this equation/graph/diagram.
* **Adaptive learning:** server-graded practice, transparent mastery score, trend, recommendations, assignments, pre/post-test contexts.
* **Dashboards:** student progress; teacher class/topic/student/assignment views; reviewer queue with audit trail; admin (users, roles, documents, courses, models, errors, storage, settings); research metrics.
* **Interactive labs:** Ohm's Law, projectile motion, wave explorer, all keyboard operable with text explanations.
* **Security:** hashed passwords, revocable tokens, server-side RBAC, upload validation, privacy controls.

## 6. Architecture

See [`docs/architecture.md`](docs/architecture.md). FastAPI + SQLAlchemy (SQLite, PostgreSQL-ready) backend with model *adapters*; React + Vite frontend.

```
backend/
  main.py                      app, middleware, error handling
  inclusive/                   config · db · models · security · deps · seed
    routers/                   auth accessibility documents practice student tutor review teacher admin research voice
    services/                  ingest equations graphs tables diagrams scoring accessibility mastery recommendations
                               questions rag tutor_service evaluation events
    providers/                 ocr vision embedding speech registry
  pipeline.py learn.py quiz.py practice.py tutor.py quality.py llm.py content_classifier.py   (original rule-based modules, reused)
  evaluation/run.py            evaluation runner      tools/check_hardware.py, gen_docs.py
  tests/ + test_*.py           94 tests
frontend/src/components/       auth layout accessibility documents tutor practice labs student dashboard teacher reviewer admin research charts
docs/                          architecture ai-models accessibility adaptive-learning evaluation api database setup
```

## 7. AI models

Local-first, modular, each with a working fallback. Full table, sizing guidance and verification status in [`docs/ai-models.md`](docs/ai-models.md).

| Capability | Works with no downloads | Optional upgrade |
|---|---|---|
| OCR | Tesseract | PaddleOCR |
| Figures | flagged for human description | Qwen3-VL / Qwen2.5-VL via Ollama etc. |
| Math / graphs | SymPy, NumPy, pandas | — |
| Tutor | extractive, labelled | Qwen2.5 Instruct (local) or a commercial API |
| Embeddings / store | hashing embedder + numpy | BGE + FAISS |
| Speech | browser STT/TTS | Whisper, Piper |

## 8. Accessibility support

[`docs/accessibility.md`](docs/accessibility.md): the profile catalog, what the engine decides, the Accessibility Quality Score formula with a worked example, and the report contents. The interface follows WCAG 2.2 AA practice but is **unaudited**.

## 9. Adaptive learning

[`docs/adaptive-learning.md`](docs/adaptive-learning.md): mastery formula, states, trend, difficulty selection, recommendation rules, assumptions. Deterministic; no LLM.

## 10. Database

26 tables, generated reference in [`docs/database.md`](docs/database.md): users, roles, sessions, accessibility profiles, courses, enrolments, documents, pages, content elements, concepts, questions, attempts, mastery, activities, recommendations, assignments, submissions, review items/actions, tutor conversations/messages, embedding metadata, accessibility reports, system events, audio assets, evaluation results.

## 11. Tech stack

Python, FastAPI, SQLAlchemy, PyMuPDF, Tesseract/PaddleOCR, SymPy, NumPy, pandas, scikit-learn, FAISS (optional), JWT; React 18, Vite 5, Vitest, Testing Library, ESLint.

## 12–14. Install and run

Full instructions: [`docs/setup.md`](docs/setup.md). Quick start:

```
pip install -r requirements.txt            # in a virtual environment
sudo apt install tesseract-ocr             # or the Windows/macOS equivalent, for scanned PDFs
cp .env.example .env                       # optional
cd backend && python -m inclusive.seed && uvicorn main:app --reload --port 8000

cd frontend && npm install && npm run dev  # http://localhost:5173
```
Sign in with `student@demo.inclusivestem.test` / `Demo-Pass-2026` (development demo data; teacher, reviewer and admin demo accounts use the same pattern), or sign up as a student. Check your hardware before adding optional models: `python backend/tools/check_hardware.py`.

## 15. Environment variables

Complete table in [`docs/setup.md`](docs/setup.md#5-environment-variables) and annotated in [`.env.example`](.env.example). Nothing requires an API key.

## 16. API documentation

[`docs/api.md`](docs/api.md) (generated from the code: 79 endpoints with access rules) and live at `/docs`.

## 17–18. Evaluation methodology and research metrics

[`docs/evaluation.md`](docs/evaluation.md). The dashboard computes real operational metrics from stored data and shows "Evaluation data not available" for anything that needs a labelled dataset; `python -m evaluation.run <task>` computes OCR, classification, equation, table, graph, retrieval and learning metrics from datasets you supply, and results are imported into the dashboard.

## Tests

```
cd backend  && python -m pytest -q                       # 94 tests
cd frontend && npm run lint && npm test && npm run build  # 22 tests
```
Covered: authentication, authorisation matrix, role changes and session revocation, upload validation, text and scanned (real Tesseract) pipeline, OCR failure handling, native table extraction, equation verification and injection safety, graph processing and sonification, accessibility engine and profile API, practice grading, mastery maths, recommendations, assignments, RAG indexing and grounding, tutor modes and refusal, reviewer workflow and correction rate, teacher privacy, admin and research endpoints, evaluation runner, hardware tool, plus frontend sign-in, role routing, every student tab, practice flow, sentence highlighting and Learn paging.

## 19. Limitations

* **Unverified integrations.** PaddleOCR, the vision-language adapter, sentence-transformer embeddings, Whisper and Piper are implemented behind adapters with status/fallback paths, but were not run against the real models (the development sandbox had no GPU, 4 GB RAM and no model-host access). Treat them as untested until you run and evaluate them.
* **Scanned equations and tables.** Scanned pages are OCR'd as text. There is no LaTeX/math OCR and no table-structure recognition for scanned tables; misread mathematics is caught by SymPy parse warnings and routed to review, but not repaired.
* **Graph data.** Values come only from the document text/captions or a reviewed vision-model reading. There is no pixel-level plot digitiser. Graphs with no extractable data are flagged, not described.
* **Retrieval.** Without an embedding model the hashing embedder is lexical, not semantic. The tutor without a text model is extractive.
* **Scores.** Element confidence is a heuristic; mastery constants are reasoned defaults, uncalibrated.
* **Accessibility.** No external WCAG audit, no testing with screen readers or disabled learners. Tactile SVGs and sonification are prototypes. The labs are simplified models.
* **Voice.** The backend voice endpoints (Whisper STT, Piper TTS with caching, voice commands, speech→tutor→speech) are implemented and tested for their degraded paths; the web interface still uses the browser's speech recognition/synthesis and its own keyboard shortcuts, and does not yet record audio to the server or list server audio assets in the Audio Library.
* **Reviewer "Regenerate"** re-runs the same rule-based conversion (or the vision model if available), so it only changes output when something upstream changed.
* **Operations.** Processing is an in-process background task (single worker); no job queue, no schema migrations (add Alembic), no HTTPS termination, login-only rate limiting, no malware scanning of uploads, tokens kept in browser storage. Review before any real deployment.
* **Scale and data.** Tested on small synthetic and rasterised sample PDFs, not on a real corpus. The bundled classifier demo model is trained on synthetic data and is ignored at runtime.

## 20. Future work

Evaluate on a real labelled corpus and with accessibility-diverse learners; wire browser recording to the server speech endpoints and show server audio in the Audio Library; add math OCR (LaTeX) and table-structure recognition for scans; a plot digitiser for raster graphs; calibrate mastery against an IRT/knowledge-tracing baseline; Alembic migrations, a job queue and PostgreSQL deployment guide; external WCAG audit; localisation and multilingual OCR/tutoring.

## Licence and data

Sample PDFs are synthetic and generated by `backend/make_sample.py`. No personal data or real learner data is included.
