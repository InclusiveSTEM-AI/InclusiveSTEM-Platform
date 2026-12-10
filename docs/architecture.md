# Architecture

InclusiveSTEM AI is a FastAPI backend (SQLite/PostgreSQL via SQLAlchemy) and a React + Vite frontend. The AI parts are small, replaceable adapters; the parts that must be correct (mathematics, mastery, scoring, permissions) are deterministic code, not language models.

```
 Browser (React)  ──HTTPS/JSON, Bearer token──►  FastAPI  ──► SQLAlchemy ──► SQLite / PostgreSQL
   Student | Teacher | Reviewer | Admin               │
                                                      ├─ Document engine   (PyMuPDF, OCR, find_tables, figure regions)
                                                      ├─ Understanding     (rule classifier, SymPy, NumPy/pandas, optional VLM)
                                                      ├─ Verification      (checks per element → PASS / REVIEW → human reviewer)
                                                      ├─ Accessibility engine (profile → configuration) + quality score
                                                      ├─ RAG               (chunks → embeddings → FAISS/numpy → tutor)
                                                      ├─ Adaptive engine   (attempts → mastery → recommendations)
                                                      └─ Model adapters    (OCR · vision · text · embeddings · STT · TTS)
```

## Document pipeline

```
upload ─► validate (type, size, header, password, page limit) ─► detect type per page
      ─► text page:  PyMuPDF blocks (font size → headings), find_tables, figure regions
      ─► scanned page: render @ OCR_DPI ─► OCR provider ─► paragraphs with confidence, bbox, reading order
      ─► classify (rules; optional XGBoost) ─► convert (equation / table / graph / diagram / text)
      ─► enrich (SymPy for equations, NumPy/pandas for graph data, tactile SVG prototype)
      ─► verify (checks) ─► PASS or REVIEW (review item created) ─► score ─► report
```

* Page types: `text` (≥30 selectable characters), `scanned` (little text, image covers ≥30% of the page), `mixed`, `blank`. A document is `text`, `scanned`, `mixed` or `empty` (rejected with a clear message).
* Processing runs as a background task. `Document.stage` is updated at each step and polled by the UI (`GET /api/documents/{id}/status`).
* If OCR is unavailable the page is flagged `unavailable`, a placeholder element is created with a FAILED check, a review item is raised, and the OCR score component is 0. Nothing is fabricated.
* Figures (embedded images and clustered vector drawings) are described by the vision model if one is running. Otherwise the element is type `image`, flagged for human description. Values a vision model reads from a graph are always flagged "unverified until a reviewer approves".

## Where each piece lives

| Area | Code |
|---|---|
| Config, DB, models, security, RBAC | `backend/inclusive/{config,db,models,security,deps}.py` |
| Routers (API boundaries) | `backend/inclusive/routers/*.py` (auth, accessibility, documents, practice, student, tutor, review, teacher, admin, research, voice) |
| Services | `backend/inclusive/services/` — ingest, equations, graphs, tables, diagrams, scoring, accessibility, mastery, recommendations, questions, rag, tutor_service, evaluation, events |
| Model adapters | `backend/inclusive/providers/` — ocr, vision, embedding, speech, registry |
| Original rule-based modules (kept, reused) | `backend/{pipeline,content_classifier,learn,quiz,practice,tutor,quality,llm}.py` |
| Frontend | `frontend/src/components/{auth,layout,accessibility,documents,tutor,practice,labs,student,dashboard,teacher,reviewer,admin,research,charts}`, `lib/`, `hooks/` |
| Evaluation + tools | `backend/evaluation/run.py`, `backend/tools/{check_hardware,gen_docs}.py` |

## Roles and access control

Roles: `student`, `teacher`, `reviewer`, `admin` (table `roles`). Self-signup always creates a student; other roles are assigned by an admin. Every protected endpoint depends on `current_user` / `require_roles(...)`, which loads the user and role from the database for each request. Changing a role or deactivating a user revokes their sessions immediately. Document access: owner, anyone enrolled in the document's course, the teacher of that course, reviewers/admins, or anyone for demo documents. Missing and forbidden documents both return 404.

The frontend route guard (`Shell.jsx`) only keeps people on screens that suit their role; it is not a security boundary.

## Privacy model

* A student's accessibility profile is visible only to that student. Teachers see the list of supports only when the student turned on "share with teachers". Admins see only a count.
* Tutor conversations and practice attempts belong to the user; teachers see aggregate and per-student performance for their own courses.

## Security summary

PBKDF2-HMAC-SHA256 password hashing with per-user salt; signed JWTs with server-side session records (logout and role changes revoke); login throttling; strict upload validation (extension, size, header, password-protected, page limit) with server-chosen storage paths; parameterised queries through the ORM; equation parsing with a character allow-list and a symbol-only namespace (extracted PDF text can never execute code); secrets only from the environment; generic error messages with details logged to `system_events`; security headers on every response. See the README for known gaps (no HTTPS termination, no rate limiting beyond login, no malware scanning of uploads).
