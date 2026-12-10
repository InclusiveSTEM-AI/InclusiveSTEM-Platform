"""Evaluation metrics. Pure functions: feed them ground truth + predictions to get real numbers.
Nothing here ships results; see backend/evaluation/ for runnable scripts and dataset formats."""
from __future__ import annotations

import re

from . import equations


def _lev(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    """Character error rate = edit distance / reference length (accuracy = 1 - CER, floored at 0)."""
    return _lev(ref, hyp) / max(1, len(ref))


def wer(ref: str, hyp: str) -> float:
    r, h = ref.split(), hyp.split()
    return _lev(r, h) / max(1, len(r))


def classification(y_true: list[str], y_pred: list[str]) -> dict:
    from sklearn.metrics import accuracy_score, precision_recall_fscore_support
    labels = sorted(set(y_true) | set(y_pred))
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    return {"accuracy": float(accuracy_score(y_true, y_pred)), "n": len(y_true),
            "macro_precision": float(p.mean()), "macro_recall": float(r.mean()), "macro_f1": float(f.mean()),
            "per_class": {l: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "support": int(s[i])} for i, l in enumerate(labels)}}


def table_cell_accuracy(truth: list[list[str]], pred: list[list[str]]) -> float:
    """Share of ground-truth cells reproduced at the same (row, column) position."""
    total = sum(len(r) for r in truth)
    ok = sum(1 for i, row in enumerate(truth) for j, c in enumerate(row)
             if i < len(pred) and j < len(pred[i]) and re.sub(r"\s+", "", pred[i][j]).lower() == re.sub(r"\s+", "", c).lower())
    return ok / max(1, total)


def equation_equivalent(truth: str, pred: str) -> bool:
    """Symbolic correctness: the two equations have the same solution for a shared variable (checked with
    SymPy, so 'V = I*R' and 'I = V/R' are equivalent while 'V = I + R' is not)."""
    import sympy as sp
    def sides(src):
        parts = [x.strip() for x in equations.normalise(src).split("=") if x.strip()][:2]
        return [equations._parse_side(x) for x in parts]
    try:
        (tl, tr), (pl, pr) = sides(truth), sides(pred)
        shared = sorted((tl.free_symbols | tr.free_symbols) & (pl.free_symbols | pr.free_symbols), key=lambda x: x.name)
        if not shared:
            return bool(sp.simplify((tl - tr) - (pl - pr)) == 0)
        for sym in shared:
            a = {sp.simplify(x) for x in sp.solve(sp.Eq(tl, tr), sym)}
            b = {sp.simplify(x) for x in sp.solve(sp.Eq(pl, pr), sym)}
            if a and a == b:
                return True
        return False
    except Exception:
        return False


def retrieval_precision_at_k(relevant: list[set[str]], retrieved: list[list[str]], k: int = 4) -> float:
    vals = [len(set(r[:k]) & rel) / max(1, min(k, len(r))) for rel, r in zip(relevant, retrieved) if r]
    return sum(vals) / len(vals) if vals else 0.0


def retrieval_hit_rate(relevant: list[set[str]], retrieved: list[list[str]], k: int = 4) -> float:
    return sum(bool(set(r[:k]) & rel) for rel, r in zip(relevant, retrieved)) / max(1, len(relevant))


def graph_value_error(truth: list[tuple[float, float]], pred: list[tuple[float, float]]) -> dict:
    """Mean absolute error of predicted y at the true x values (linear interpolation); None when impossible."""
    import numpy as np
    if len(pred) < 2 or not truth:
        return {"mae": None, "n": len(truth)}
    px, py = zip(*sorted(pred)); tx, ty = zip(*truth)
    est = np.interp(tx, px, py)
    return {"mae": float(np.mean(np.abs(est - np.array(ty)))), "n": len(truth)}


def pre_post(pairs: list[tuple[float, float]]) -> dict:
    """Paired pre/post scores per learner -> mean change. Reports n; no significance claims are made here."""
    if not pairs:
        return {"n": 0}
    d = [b - a for a, b in pairs]
    return {"n": len(pairs), "pre_mean": sum(a for a, _ in pairs) / len(pairs), "post_mean": sum(b for _, b in pairs) / len(pairs),
            "mean_improvement": sum(d) / len(d)}
