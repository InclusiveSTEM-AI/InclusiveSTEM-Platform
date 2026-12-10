"""Evaluation runner. Computes REAL metrics from datasets YOU provide and writes a JSON file that the
Research dashboard can import. It never ships or invents results.

    python -m evaluation.run ocr             --dataset data/eval/ocr.json          --out results/ocr.json
    python -m evaluation.run classification  --dataset data/eval/classification.json
    python -m evaluation.run equations       --dataset data/eval/equations.json
    python -m evaluation.run tables          --dataset data/eval/tables.json
    python -m evaluation.run graphs          --dataset data/eval/graphs.json
    python -m evaluation.run rag             --dataset data/eval/rag.json
    python -m evaluation.run learning        --dataset data/eval/learning.json

Dataset formats are documented in docs/evaluation.md. Run from the backend folder."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inclusive.services import evaluation as ev  # noqa: E402


def row(group, metric, value, n, dataset, notes=""):
    return {"group": group, "metric": metric, "value": round(float(value), 4), "n": n, "dataset": dataset, "notes": notes}


def run_ocr(items, name):
    """items: [{"pdf": "scan.pdf", "page": 1, "truth": "ground truth text"}]  (OCR is run with the configured engine)"""
    import pymupdf
    from inclusive.providers import ocr
    prov = ocr.get_ocr(); cers, wers = [], []
    for it in items:
        page = pymupdf.open(it["pdf"])[it.get("page", 1) - 1]
        hyp = " ".join(b["text"] for b in prov.recognize(page.get_pixmap(dpi=250).tobytes("png")))
        cers.append(ev.cer(it["truth"], hyp)); wers.append(ev.wer(it["truth"], hyp))
    return [row("ocr", "character_accuracy", max(0, 1 - statistics.mean(cers)), len(items), name, f"engine={prov.engine}; 1 - mean CER"),
            row("ocr", "word_accuracy", max(0, 1 - statistics.mean(wers)), len(items), name, f"engine={prov.engine}; 1 - mean WER")]


def run_classification(items, name):
    """items: [{"text": "...", "label": "equation"}]  (predictions come from the pipeline's classifier)"""
    import pipeline
    y_true = [i["label"] for i in items]; y_pred = [pipeline.classify(i["text"]) for i in items]
    r = ev.classification(y_true, y_pred)
    return [row("classification", k, r[k], r["n"], name) for k in ("accuracy", "macro_precision", "macro_recall", "macro_f1")]


def run_equations(items, name):
    """items: [{"truth": "V = I*R", "predicted": "I = V/R"}]  (predicted = what the system/OCR produced)"""
    parsed = [ev.equations.analyse(i["predicted"])["ok"] for i in items]
    sym = [ev.equation_equivalent(i["truth"], i["predicted"]) for i in items]
    exact = [ev.equations.normalise(i["truth"]).replace(" ", "") == ev.equations.normalise(i["predicted"]).replace(" ", "") for i in items]
    n = len(items)
    return [row("equations", "recognition_accuracy", sum(exact) / n, n, name, "exact match after normalisation"),
            row("equations", "symbolic_correctness", sum(sym) / n, n, name, "SymPy equivalence of solutions"),
            row("equations", "parse_success_rate", sum(parsed) / n, n, name)]


def run_tables(items, name):
    """items: [{"truth": [[..]], "predicted": [[..]]}]"""
    acc = [ev.table_cell_accuracy(i["truth"], i["predicted"]) for i in items]
    return [row("tables", "cell_accuracy", statistics.mean(acc), len(items), name, "cells matching at the same row/column")]


def run_graphs(items, name):
    """items: [{"truth": [[x,y],..], "predicted": [[x,y],..], "description_correct": true|false|null}]"""
    maes = [e["mae"] for e in (ev.graph_value_error([tuple(p) for p in i["truth"]], [tuple(p) for p in i["predicted"]]) for i in items) if e["mae"] is not None]
    out = []
    if maes:
        out.append(row("graphs", "data_mae", statistics.mean(maes), len(maes), name, "mean absolute error of y at true x"))
    graded = [i["description_correct"] for i in items if i.get("description_correct") is not None]
    if graded:
        out.append(row("graphs", "description_correctness", sum(graded) / len(graded), len(graded), name, "human-judged"))
    return out


def run_rag(items, name):
    """items: [{"relevant": ["c1"], "retrieved": ["c1","c4"]}]  (ids as produced by tutor.chunk_document)"""
    rel = [set(i["relevant"]) for i in items]; got = [i["retrieved"] for i in items]
    return [row("rag", "precision_at_4", ev.retrieval_precision_at_k(rel, got, 4), len(items), name),
            row("rag", "hit_rate_at_4", ev.retrieval_hit_rate(rel, got, 4), len(items), name)]


def run_learning(items, name):
    """items: [{"learner": "a", "pre": 0.4, "post": 0.7}]"""
    r = ev.pre_post([(i["pre"], i["post"]) for i in items])
    return [row("learning", "pre_test_mean", r["pre_mean"], r["n"], name), row("learning", "post_test_mean", r["post_mean"], r["n"], name),
            row("learning", "mean_improvement", r["mean_improvement"], r["n"], name, "no significance claim; report n and design alongside")] if r["n"] else []


RUNNERS = {"ocr": run_ocr, "classification": run_classification, "equations": run_equations, "tables": run_tables, "graphs": run_graphs, "rag": run_rag, "learning": run_learning}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=sorted(RUNNERS)); ap.add_argument("--dataset", required=True); ap.add_argument("--out")
    a = ap.parse_args(argv)
    items = json.loads(Path(a.dataset).read_text(encoding="utf-8"))
    if not items:
        sys.exit("The dataset is empty; nothing to evaluate.")
    results = RUNNERS[a.task](items, Path(a.dataset).name)
    text = json.dumps({"results": results}, indent=2)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(text, encoding="utf-8"); print("Wrote", a.out)
    print(text)


if __name__ == "__main__":
    main()
