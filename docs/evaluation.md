# Evaluation

The project ships **no evaluation results**. It ships the machinery to produce them honestly: metric implementations, a runner, dataset formats, and an import path into the Research dashboard. Until a run is imported the dashboard says *"Evaluation data not available"*.

## What the dashboard computes from stored data (no import needed)

| Metric | Definition |
|---|---|
| Documents / pages processed, OCR pages, failed OCR pages, average processing time | counts and mean over processed non-demo documents |
| Successful conversion rate | share of elements that passed automatic checks or were approved/edited by a reviewer |
| Review-required percentage | share of elements flagged `REVIEW` |
| Human correction rate | edited ÷ (approved + edited) review items; unresolved and pending are excluded; `n/a` until something is reviewed |
| Groundedness (proxy) | share of tutor answers that cited ≥ 1 retrieved source. A proxy, **not** factual accuracy |
| Source coverage | share of text-bearing elements that are in the vector index |
| Pre-test / post-test / improvement | per learner: accuracy on attempts with context `pretest` vs `posttest`, only learners with both, non-demo users |
| Mastery distribution, mean mastery score | from `concept_mastery` |

Demo documents and demo accounts are excluded unless "include demo data" is ticked.

## What needs a labelled dataset (import)

OCR (character/word accuracy), content classification (accuracy, precision, recall, F1), equation recognition and symbolic correctness, table extraction accuracy, graph data error and description correctness, retrieval precision / hit rate, and any learning study you run outside the app.

## Running an evaluation

From `backend/`:

```
python -m evaluation.run ocr            --dataset ../data/eval/ocr.json            --out results/ocr.json
python -m evaluation.run classification --dataset ../data/eval/classification.json --out results/cls.json
python -m evaluation.run equations      --dataset ../data/eval/equations.json      --out results/eq.json
python -m evaluation.run tables         --dataset ../data/eval/tables.json         --out results/tables.json
python -m evaluation.run graphs         --dataset ../data/eval/graphs.json         --out results/graphs.json
python -m evaluation.run rag            --dataset ../data/eval/rag.json            --out results/rag.json
python -m evaluation.run learning       --dataset ../data/eval/learning.json       --out results/learning.json
```
Then Admin → Research → *Import evaluation results* (paste or upload the JSON), or `POST /api/research/evaluation/import`.

### Dataset formats (JSON arrays)

| Task | Item |
|---|---|
| ocr | `{"pdf": "scan.pdf", "page": 1, "truth": "ground-truth text"}`; OCR is run with the configured engine (`OCR_ENGINE`) |
| classification | `{"text": "V = I * R", "label": "equation"}`; labels `text, equation, table, graph, diagram`; predictions come from the pipeline classifier |
| equations | `{"truth": "V = I*R", "predicted": "I = V/R"}` → recognition accuracy (exact after normalisation), **symbolic correctness** (SymPy: same solution for a shared variable), parse success |
| tables | `{"truth": [["a","b"],["1","2"]], "predicted": [[...]]}` → cell accuracy by position |
| graphs | `{"truth": [[x,y],...], "predicted": [[x,y],...], "description_correct": true}` → mean absolute error of y at true x; human-judged description correctness |
| rag | `{"relevant": ["c1"], "retrieved": ["c1","c4"]}` (chunk ids from `tutor.chunk_document`) → precision@4, hit-rate@4 |
| learning | `{"learner": "a", "pre": 0.4, "post": 0.7}` → means and improvement (no significance claim) |

Imported rows keep `metric`, `value`, `n`, `dataset` and notes, and are shown with their dataset name so a figure is never separated from its source.

## Recommended study design (for the paper)

1. Build a labelled corpus of real STEM PDFs (text-born and scanned) with page-level ground truth for text, equations (LaTeX), tables (cells), graphs (data points) and diagrams (components/relations). Report n per content type and per source.
2. Compare configurations: Tesseract vs PaddleOCR; with and without a vision model; hashing vs BGE retrieval; extractive vs LLM tutor (measure groundedness with human raters, not just citations).
3. Measure **human correction rate** and reviewer time per item on a held-out set. This is the metric that connects automation quality to accessibility outcomes.
4. For learning outcomes use a pre-registered pre/post design with a control condition, enough learners for the planned test, and accessibility-diverse participants with consent and ethics approval. The in-app pre/post contexts support data collection; they do not make a small demo an effectiveness study.
5. Evaluate accessibility with users: task success and time with their own assistive technology, plus an expert WCAG audit.

## Tests as a baseline

`python -m pytest` (backend, 94 tests) checks correctness of the code paths: OCR routing on a rasterised PDF, native table extraction, SymPy verification and injection safety, scoring arithmetic, mastery maths, recommendation text, RAG indexing and grounding, review audit trail, RBAC, privacy rules, research metrics not fabricating. These are software tests, not model-quality evidence.
