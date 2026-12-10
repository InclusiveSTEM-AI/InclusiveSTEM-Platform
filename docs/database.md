# Database schema

Generated from the SQLAlchemy models (`backend/inclusive/models.py`) by `python backend/tools/gen_docs.py`. SQLite is used for development (`data/inclusivestem.db`); set `DATABASE_URL` for PostgreSQL. Tables are created at start-up (`init_db`); there is no migration tool yet, so schema changes need a new database or a manual migration (see Limitations in the README).

JSON columns are used only for free-form payloads (a model's structured output, a list of checks, the selected accessibility needs). Everything queried or aggregated is a real column.

## `roles`

| Column | Type | Notes |
|---|---|---|
| `name` | VARCHAR(20) | primary key |
| `description` | VARCHAR(200) | required |

## `users`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `email` | VARCHAR(254) | unique, indexed, required |
| `display_name` | VARCHAR(120) | required |
| `password_hash` | VARCHAR(300) | required |
| `role` | VARCHAR(20) | FK → `roles.name`, indexed, required |
| `is_active` | BOOLEAN | required |
| `is_demo` | BOOLEAN | required |
| `created_at` | DATETIME | required |
| `last_login` | DATETIME |  |

## `accessibility_profiles`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, unique, required |
| `needs` | JSON | required |
| `preferences` | JSON | required |
| `share_with_teachers` | BOOLEAN | required |
| `updated_at` | DATETIME | required |

## `auth_sessions`

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(40) | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `created_at` | DATETIME | required |
| `expires_at` | DATETIME | required |
| `revoked` | BOOLEAN | required |

## `courses`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `title` | VARCHAR(200) | required |
| `description` | TEXT | required |
| `teacher_id` | INTEGER | FK → `users.id` |
| `is_demo` | BOOLEAN | required |
| `created_at` | DATETIME | required |

## `evaluation_results`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `group` | VARCHAR(30) | indexed, required |
| `metric` | VARCHAR(60) | required |
| `value` | FLOAT | required |
| `n` | INTEGER |  |
| `dataset` | VARCHAR(200) | required |
| `notes` | TEXT | required |
| `imported_by` | INTEGER | FK → `users.id` |
| `created_at` | DATETIME | required |

## `learning_activities`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `kind` | VARCHAR(30) | required |
| `document_id` | VARCHAR(16) |  |
| `detail` | JSON | required |
| `created_at` | DATETIME | indexed, required |

## `system_events`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `level` | VARCHAR(10) | indexed, required |
| `category` | VARCHAR(30) | indexed, required |
| `message` | TEXT | required |
| `detail` | JSON | required |
| `user_id` | INTEGER | FK → `users.id` |
| `created_at` | DATETIME | indexed, required |

## `documents`

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(16) | primary key |
| `owner_id` | INTEGER | FK → `users.id`, indexed |
| `course_id` | INTEGER | FK → `courses.id` |
| `name` | VARCHAR(255) | required |
| `status` | VARCHAR(20) | required |
| `stage` | VARCHAR(40) | required |
| `pdf_type` | VARCHAR(20) | required |
| `pages` | INTEGER | required |
| `domain` | VARCHAR(40) | required |
| `seconds` | FLOAT | required |
| `size_bytes` | INTEGER | required |
| `stored_path` | VARCHAR(500) |  |
| `error` | TEXT |  |
| `diagnostics` | JSON | required |
| `is_demo` | BOOLEAN | required |
| `created_at` | DATETIME | required |

## `enrollments`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `course_id` | INTEGER | FK → `courses.id`, indexed, required |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `created_at` | DATETIME | required |

## `accessibility_reports`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed, required |
| `overall_score` | FLOAT |  |
| `data` | JSON | required |
| `generated_at` | DATETIME | required |

## `audio_assets`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id` |
| `element_id` | VARCHAR(40) |  |
| `kind` | VARCHAR(24) | required |
| `text_hash` | VARCHAR(64) | required |
| `text` | TEXT | required |
| `engine` | VARCHAR(40) | required |
| `voice` | VARCHAR(80) |  |
| `path` | VARCHAR(500) | required |
| `mime` | VARCHAR(40) | required |
| `duration_seconds` | FLOAT |  |
| `created_at` | DATETIME | required |

## `concepts`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `name` | VARCHAR(120) | indexed, required |
| `domain` | VARCHAR(40) | required |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed |
| `course_id` | INTEGER | FK → `courses.id` |

## `document_pages`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed, required |
| `page_number` | INTEGER | required |
| `kind` | VARCHAR(12) | required |
| `text_chars` | INTEGER | required |
| `image_count` | INTEGER | required |
| `ocr_status` | VARCHAR(20) | required |
| `ocr_engine` | VARCHAR(40) |  |
| `ocr_confidence` | FLOAT |  |
| `ocr_note` | TEXT |  |
| `needs_review` | BOOLEAN | required |

## `embedding_metadata`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed, required |
| `chunk_id` | VARCHAR(60) | indexed, required |
| `element_id` | VARCHAR(40) |  |
| `page` | INTEGER | required |
| `section` | VARCHAR(200) | required |
| `content_type` | VARCHAR(20) | required |
| `concept` | VARCHAR(120) | required |
| `text` | TEXT | required |
| `provider` | VARCHAR(60) | required |
| `dim` | INTEGER | required |
| `vector_index` | INTEGER | required |

## `tutor_conversations`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `document_id` | VARCHAR(16) | FK → `documents.id` |
| `created_at` | DATETIME | required |

## `assignments`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `course_id` | INTEGER | FK → `courses.id`, indexed, required |
| `teacher_id` | INTEGER | FK → `users.id`, required |
| `concept_id` | INTEGER | FK → `concepts.id` |
| `kind` | VARCHAR(12) | required |
| `difficulty` | VARCHAR(14) | required |
| `title` | VARCHAR(200) | required |
| `note` | TEXT | required |
| `target_questions` | INTEGER | required |
| `due_date` | DATETIME |  |
| `created_at` | DATETIME | required |

## `concept_mastery`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `concept_id` | INTEGER | FK → `concepts.id`, indexed, required |
| `attempts` | INTEGER | required |
| `correct` | INTEGER | required |
| `incorrect` | INTEGER | required |
| `skipped` | INTEGER | required |
| `recent_accuracy` | FLOAT |  |
| `avg_difficulty` | FLOAT |  |
| `mastery_score` | FLOAT | required |
| `state` | VARCHAR(20) | required |
| `trend` | VARCHAR(12) | required |
| `last_attempted` | DATETIME |  |
| `updated_at` | DATETIME | required |

## `content_elements`

| Column | Type | Notes |
|---|---|---|
| `id` | VARCHAR(40) | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed, required |
| `page` | INTEGER | indexed, required |
| `ordinal` | INTEGER | required |
| `type` | VARCHAR(20) | indexed, required |
| `role` | VARCHAR(20) |  |
| `origin` | VARCHAR(12) | required |
| `source` | TEXT | required |
| `rep` | JSON | required |
| `checks` | JSON | required |
| `confidence` | FLOAT | required |
| `ocr_confidence` | FLOAT |  |
| `status` | VARCHAR(12) | required |
| `review` | VARCHAR(20) | required |
| `classification` | JSON | required |
| `features` | JSON | required |
| `bbox` | JSON |  |
| `concept_id` | INTEGER | FK → `concepts.id` |

## `questions`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed |
| `concept_id` | INTEGER | FK → `concepts.id`, indexed |
| `external_id` | VARCHAR(80) | indexed, required |
| `prompt` | TEXT | required |
| `qtype` | VARCHAR(20) | required |
| `difficulty` | VARCHAR(14) | required |
| `options` | JSON | required |
| `correct_answer` | TEXT | required |
| `explanation` | TEXT | required |
| `accessible_explanation` | TEXT | required |
| `hint` | TEXT | required |
| `is_demo` | BOOLEAN | required |

## `recommendations`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `concept_id` | INTEGER | FK → `concepts.id` |
| `kind` | VARCHAR(20) | required |
| `message` | TEXT | required |
| `params` | JSON | required |
| `created_at` | DATETIME | required |

## `tutor_messages`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `conversation_id` | INTEGER | FK → `tutor_conversations.id`, indexed, required |
| `role` | VARCHAR(10) | required |
| `content` | TEXT | required |
| `mode` | VARCHAR(20) |  |
| `sources` | JSON | required |
| `support` | JSON | required |
| `provider` | VARCHAR(60) |  |
| `created_at` | DATETIME | required |

## `assignment_submissions`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `assignment_id` | INTEGER | FK → `assignments.id`, indexed, required |
| `student_id` | INTEGER | FK → `users.id`, indexed, required |
| `status` | VARCHAR(12) | required |
| `attempts` | INTEGER | required |
| `correct` | INTEGER | required |
| `completed_at` | DATETIME |  |

## `practice_attempts`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `user_id` | INTEGER | FK → `users.id`, indexed, required |
| `document_id` | VARCHAR(16) | FK → `documents.id` |
| `concept_id` | INTEGER | FK → `concepts.id`, indexed |
| `question_ref` | VARCHAR(80) | required |
| `difficulty` | VARCHAR(14) | required |
| `correct` | BOOLEAN |  |
| `skipped` | BOOLEAN | required |
| `hints_used` | INTEGER | required |
| `context` | VARCHAR(12) | required |
| `assignment_id` | INTEGER | FK → `assignments.id` |
| `created_at` | DATETIME | indexed, required |

## `review_items`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `document_id` | VARCHAR(16) | FK → `documents.id`, indexed, required |
| `element_id` | VARCHAR(40) | FK → `content_elements.id`, indexed |
| `page` | INTEGER |  |
| `review_type` | VARCHAR(24) | required |
| `reason` | TEXT | required |
| `status` | VARCHAR(12) | indexed, required |
| `original` | JSON | required |
| `corrected` | JSON |  |
| `reviewer_id` | INTEGER | FK → `users.id` |
| `created_at` | DATETIME | required |
| `resolved_at` | DATETIME |  |

## `review_actions`

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | primary key |
| `item_id` | INTEGER | FK → `review_items.id`, indexed, required |
| `reviewer_id` | INTEGER | FK → `users.id` |
| `action` | VARCHAR(12) | required |
| `before` | JSON | required |
| `after` | JSON |  |
| `note` | TEXT | required |
| `created_at` | DATETIME | required |
