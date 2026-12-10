# Setup

Tested with Python 3.11–3.13 and Node 18+ (Node 20 recommended). Windows, macOS and Linux work; commands are given for each where they differ.

## 1. Backend

```
python -m venv venv
# Windows PowerShell:  .\venv\Scripts\Activate.ps1        macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
```

### OCR engine (needed only for scanned PDFs)

Tesseract is the built-in fallback and is small:

* Windows: install the UB-Mannheim build from <https://github.com/UB-Mannheim/tesseract/wiki>, tick English data, add it to `PATH` (or set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` in `.env`).
* Ubuntu/Debian: `sudo apt install tesseract-ocr tesseract-ocr-eng`. macOS: `brew install tesseract`.

Without any OCR engine the app still runs: scanned pages are reported as "OCR unavailable", flagged for review, and lower the OCR score. Nothing is faked.

### Configuration

```
cp .env.example .env        # Windows: copy .env.example .env
```
Edit only what you need. For anything shared beyond your own machine set `SECRET_KEY`, and create your first administrator with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

### Create data and accounts

The database is created automatically on first start (`data/inclusivestem.db`). Development demo data (clearly labelled, no fabricated activity):

```
cd backend
python -m inclusive.seed
```
Creates `student@`, `teacher@`, `reviewer@`, `admin@demo.inclusivestem.test` (password `Demo-Pass-2026` unless `DEMO_PASSWORD` is set), the course "Introductory Physics (DEMO)" with a processed sample document. Sample PDFs are in `data/sample_pdfs` (regenerate with `python make_sample.py`). **Do not use demo accounts in production.**

### Run

```
cd backend
uvicorn main:app --reload --port 8000        # or scripts/run_backend.sh / scripts/run_backend.ps1
```
API docs: <http://localhost:8000/docs>.

## 2. Frontend

```
cd frontend
npm install
npm run dev            # http://localhost:5173
```
If the API is not on port 8000: set `VITE_API=http://localhost:8001` before `npm run dev` / `npm run build`. Production build: `npm run build` (output in `frontend/dist`).

## 3. Tests and checks

```
cd backend  && python -m pytest -q          # backend
cd frontend && npm run lint && npm test && npm run build
scripts/run_tests.sh                         # all of the above
python backend/tools/gen_docs.py             # regenerate docs/api.md and docs/database.md
```

## 4. Optional AI components

First look at your hardware (downloads nothing):

```
python backend/tools/check_hardware.py
```
Then add only what fits. Each is detected at runtime and shown under Home / Admin → System → Model status.

| Component | Install | `.env` |
|---|---|---|
| PaddleOCR | `pip install paddlepaddle paddleocr` (weights download on first use) | `OCR_ENGINE=paddleocr` |
| Vision-language + tutor models | install Ollama, then `ollama pull qwen2.5vl:7b` and `ollama pull qwen2.5:7b-instruct` (use `:3b` variants on small machines) | `VISION_MODEL=qwen2.5vl:7b`, `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=qwen2.5:7b-instruct` |
| Semantic embeddings | `pip install sentence-transformers` | `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` |
| FAISS | `pip install faiss-cpu` (auto-detected; numpy search otherwise) | — |
| Whisper | `pip install faster-whisper` | `STT_MODEL=base.en` (or `small.en`) |
| Piper | download Piper and a voice `.onnx` from the Piper releases | `PIPER_BIN=…`, `PIPER_MODEL=…/voice.onnx` |

Restart the backend after changing `.env`. Remember the verification status in `docs/ai-models.md`: several of these integrations were written but could not be run in the development sandbox.

## 5. Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | generated into `data/.secret_key` | token signing key (set your own when shared) |
| `TOKEN_HOURS` | 12 | login lifetime |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | unset | first administrator, created when no admin exists |
| `SEED_DEMO`, `DEMO_PASSWORD` | 0 / `Demo-Pass-2026` | seed demo data at start-up (development only) |
| `ALLOW_SIGNUP` | 1 | allow student self-registration (admins can toggle at runtime) |
| `CORS_ORIGINS` | local dev origins | allowed browser origins |
| `DATABASE_URL` | SQLite in `data/` | any SQLAlchemy URL, e.g. PostgreSQL |
| `DATA_DIR`, `UPLOAD_DIR` | `data/`, `data/uploads` | storage locations |
| `MAX_UPLOAD_MB`, `MAX_PDF_PAGES` | 25, 150 | upload limits (admins can change at runtime) |
| `OCR_ENGINE`, `OCR_DPI`, `OCR_LANG`, `TESSERACT_CMD` | paddleocr→tesseract, 250, eng | OCR |
| `VISION_MODEL`, `VISION_BASE_URL`, `VISION_API_KEY` | unset | figure understanding |
| `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | unset | tutor wording model (local or commercial) |
| `EMBEDDING_MODEL`, `RAG_MIN_SCORE` | hashing embedder, auto | retrieval |
| `STT_MODEL`, `PIPER_BIN`, `PIPER_MODEL` | `base.en`, unset | speech |
| `CLASSIFIER_META`, `CLASSIFIER_ALLOW_SYNTHETIC` | unset | optional XGBoost classifier |
| `VITE_API` | `http://localhost:8000` | frontend API base (build time) |

No API key is required for anything. Never commit `.env` (it is git-ignored).

## 6. Moving to PostgreSQL / a shared server

Set `DATABASE_URL=postgresql+psycopg://user:pass@host/db` and `pip install "psycopg[binary]"`. Tables are created on start-up; there is no migration tool yet (add Alembic before evolving a production schema). Put the API behind HTTPS (a reverse proxy), set `SECRET_KEY`, `ALLOW_SIGNUP` as appropriate, restrict `CORS_ORIGINS`, and run more than one worker only after moving document processing to a proper job queue (it currently runs as an in-process background task).

## Troubleshooting

* *"The server could not be reached"* in the UI: the backend is not running, or `VITE_API` / `CORS_ORIGINS` do not match.
* *Scanned PDF produces an "OCR unavailable" warning*: install Tesseract (or PaddleOCR) and restart the backend; check Admin → Model status.
* *"This document is still being processed"* (409): wait for the stage indicator to reach "Ready".
* *Tutor says "Local retrieval"*: no text model is configured; this is expected and labelled.
