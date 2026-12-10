# API reference

Generated from the code by `python backend/tools/gen_docs.py`. Interactive docs: `http://localhost:8000/docs` while the backend runs.

## Authentication

Send `Authorization: Bearer <token>` (returned by `POST /api/auth/login` or `/signup`). Permissions are enforced on the server for every call; the role is read from the database, not from the token. Binary downloads (images, audio, exports) are fetched with the same header.

Errors are JSON `{"detail": "human-readable message"}`; technical detail is written to the system-event log (visible to admins), never returned. Typical statuses: 401 not signed in, 403 role not allowed, 404 not found *or not yours*, 409 document not ready, 422 invalid input, 503 optional model unavailable (with setup help).

## Access column

*signed in (own data)*: you only ever see your own records. *signed in (document-scoped)*: you need access to the document (owner, enrolled in its course, a demo document, or reviewer/admin).

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/accessibility/adapt` | signed in (own data) | Preview the configuration a set of needs would produce, without saving. |
| GET | `/api/accessibility/catalog` | signed in (own data) | catalog |
| GET | `/api/accessibility/profile` | signed in (own data) | get profile |
| PUT | `/api/accessibility/profile` | signed in (own data) | put profile |
| GET | `/api/admin/config` | admin | get config |
| PATCH | `/api/admin/config` | admin | patch config |
| GET | `/api/admin/courses` | admin | courses |
| DELETE | `/api/admin/courses/{cid}` | admin | delete course |
| PATCH | `/api/admin/courses/{cid}` | admin | patch course |
| GET | `/api/admin/documents` | admin | documents |
| GET | `/api/admin/errors` | admin | errors |
| GET | `/api/admin/models` | admin | model status |
| GET | `/api/admin/processing` | admin | processing |
| GET | `/api/admin/system` | admin | system |
| GET | `/api/admin/users` | admin | users |
| POST | `/api/admin/users` | admin | create user |
| PATCH | `/api/admin/users/{uid}` | admin | patch user |
| GET | `/api/audio` | signed in (document-scoped) | library |
| GET | `/api/audio/{asset_id}/file` | signed in (document-scoped) | audio file |
| POST | `/api/auth/login` | public | login |
| POST | `/api/auth/logout` | signed in (document-scoped) | logout |
| GET | `/api/auth/me` | signed in (document-scoped) | me |
| PATCH | `/api/auth/me` | signed in (document-scoped) | update me |
| POST | `/api/auth/signup` | public | signup |
| GET | `/api/capabilities` | signed in (document-scoped) | What AI components are actually available right now (any signed-in user). |
| POST | `/api/chat` | signed in (document-scoped) | chat |
| GET | `/api/documents` | signed in (document-scoped) | list documents |
| POST | `/api/documents` | signed in (document-scoped) | upload |
| DELETE | `/api/documents/{doc_id}` | signed in (document-scoped) | delete document |
| GET | `/api/documents/{doc_id}` | signed in (document-scoped) | get document |
| GET | `/api/documents/{doc_id}/concepts` | signed in (document-scoped) | doc concepts |
| GET | `/api/documents/{doc_id}/elements/{eid}` | signed in (document-scoped) | element detail |
| GET | `/api/documents/{doc_id}/elements/{eid}/image` | signed in (document-scoped) | element image |
| GET | `/api/documents/{doc_id}/elements/{eid}/sonify` | signed in (document-scoped) | sonify |
| GET | `/api/documents/{doc_id}/elements/{eid}/svg` | signed in (document-scoped) | tactile |
| GET | `/api/documents/{doc_id}/elements/{eid}/table` | signed in (document-scoped) | table export |
| GET | `/api/documents/{doc_id}/pages/{n}/image` | signed in (document-scoped) | page image |
| GET | `/api/documents/{doc_id}/report` | signed in (document-scoped) | report |
| GET | `/api/documents/{doc_id}/status` | signed in (document-scoped) | doc status |
| GET | `/api/health` | public | Public, minimal. Detailed model/system status requires an admin (GET /api/admin/system). |
| GET | `/api/learn/{doc_id}` | signed in (document-scoped) | learn mode |
| POST | `/api/practice/attempt` | signed in (own data) | attempt |
| POST | `/api/practice/hint/{question_id}` | signed in (own data) | hint |
| GET | `/api/practice/{doc_id}` | signed in (own data) | session |
| GET | `/api/quality/{doc_id}` | signed in (document-scoped) | quality report |
| GET | `/api/quiz/{doc_id}` | signed in (document-scoped) | quiz mode |
| DELETE | `/api/research/evaluation` | admin | clear eval |
| GET | `/api/research/evaluation` | admin, teacher, reviewer | list eval |
| POST | `/api/research/evaluation/import` | admin | import eval |
| GET | `/api/research/metrics` | admin, teacher, reviewer | metrics |
| GET | `/api/review/items/{item_id}` | reviewer, admin | get item |
| POST | `/api/review/items/{item_id}/action` | reviewer, admin | act |
| GET | `/api/review/queue` | reviewer, admin | queue |
| GET | `/api/review/stats` | reviewer, admin | stats |
| GET | `/api/samples` | signed in (document-scoped) | samples |
| POST | `/api/samples/{sample_id}` | signed in (document-scoped) | load sample |
| POST | `/api/student/activity` | signed in (own data) | log activity |
| GET | `/api/student/assignments` | signed in (own data) | my assignments |
| GET | `/api/student/courses` | signed in (own data) | my courses |
| GET | `/api/student/dashboard` | signed in (own data) | dashboard |
| GET | `/api/student/mastery` | signed in (own data) | my mastery |
| GET | `/api/teacher/courses` | teacher, admin | courses |
| POST | `/api/teacher/courses` | teacher, admin | create course |
| GET | `/api/teacher/courses/{course_id}/assignments` | teacher, admin | list assignments |
| POST | `/api/teacher/courses/{course_id}/assignments` | teacher, admin | create assignment |
| GET | `/api/teacher/courses/{course_id}/concepts` | teacher, admin | concepts |
| POST | `/api/teacher/courses/{course_id}/enroll` | teacher, admin | enroll |
| GET | `/api/teacher/courses/{course_id}/overview` | teacher, admin | overview |
| GET | `/api/teacher/courses/{course_id}/students` | teacher, admin | students |
| GET | `/api/teacher/courses/{course_id}/students/{student_id}` | teacher, admin | student detail |
| GET | `/api/teacher/courses/{course_id}/topics` | teacher, admin | topics |
| POST | `/api/tutor` | signed in (document-scoped) | ask |
| GET | `/api/tutor/conversations/{doc_id}` | signed in (document-scoped) | conversations |
| GET | `/api/tutor/status` | signed in (document-scoped) | status |
| POST | `/api/voice/ask` | signed in (document-scoped) | Speech -> Whisper -> text -> RAG tutor -> answer -> TTS (when available). |
| POST | `/api/voice/command` | signed in (document-scoped) | command |
| POST | `/api/voice/speak` | signed in (document-scoped) | speak |
| GET | `/api/voice/status` | signed in (document-scoped) | status |
| POST | `/api/voice/transcribe` | signed in (document-scoped) | transcribe |

## Processing stages

`GET /api/documents/{id}/status` reports `stage`, one of: `uploaded, validating, detecting_type, extracting, classifying, understanding, verifying, scoring, processed` (or `failed` with a user-facing `error`).
