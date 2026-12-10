"""Graph data analysis (NumPy/pandas) and sonification. Never invents values: callers pass real points."""
from __future__ import annotations

import io
import wave

import numpy as np
import pandas as pd


def analyse_series(points: list[tuple[float, float]], x_label: str | None = None, y_label: str | None = None,
                   name: str = "series") -> dict:
    if len(points) < 2:
        return {"ok": False, "reason": "Fewer than two data points; nothing can be analysed."}
    df = pd.DataFrame(points, columns=["x", "y"]).sort_values("x").reset_index(drop=True)
    x, y = df["x"].to_numpy(float), df["y"].to_numpy(float)
    slope, intercept = np.polyfit(x, y, 1) if np.ptp(x) > 0 else (0.0, float(y.mean()))
    pred = slope * x + intercept
    ss_res, ss_tot = float(((y - pred) ** 2).sum()), float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 if ss_tot == 0 else 1 - ss_res / ss_tot
    d = np.diff(y)
    regions, start = [], 0
    def sign(v): return 1 if v > 0 else -1 if v < 0 else 0
    for i in range(1, len(d) + 1):
        if i == len(d) or sign(d[i]) != sign(d[start]):
            kind = {1: "increasing", -1: "decreasing", 0: "flat"}[sign(d[start])]
            regions.append({"from_x": float(x[start]), "to_x": float(x[i]), "trend": kind})
            start = i
    imax, imin = int(y.argmax()), int(y.argmin())
    overall = "increasing" if y[-1] > y[0] else "decreasing" if y[-1] < y[0] else "flat"
    if len(regions) > 1:
        overall = "mixed" if len({r["trend"] for r in regions}) > 1 else overall
    return {"ok": True, "name": name, "n": len(df), "x_range": [float(x.min()), float(x.max())],
            "y_range": [float(y.min()), float(y.max())], "max": {"x": float(x[imax]), "y": float(y[imax])},
            "min": {"x": float(x[imin]), "y": float(y[imin])}, "trend": overall, "regions": regions,
            "linear_fit": {"slope": float(slope), "intercept": float(intercept), "r2": round(r2, 4)},
            "proportional": bool(abs(intercept) < 0.05 * (np.ptp(y) or 1) and r2 > 0.99)}


def describe(a: dict, x_label: str | None, y_label: str | None) -> str:
    if not a.get("ok"):
        return a.get("reason", "")
    xl, yl = x_label or "x", y_label or "y"
    t = (f"{a['n']} data points. {yl} is {a['trend']} as {xl} goes from {a['x_range'][0]:g} to {a['x_range'][1]:g}. "
         f"Maximum {yl}: {a['max']['y']:g} at {xl} = {a['max']['x']:g}. Minimum {yl}: {a['min']['y']:g} at {xl} = {a['min']['x']:g}.")
    fit = a["linear_fit"]
    if fit["r2"] > 0.98:
        t += f" The points lie close to a straight line with slope {fit['slope']:g} (R squared {fit['r2']:g})."
        if a["proportional"]:
            t += f" The line passes near the origin, so {yl} is proportional to {xl}."
    if len(a["regions"]) > 1:
        t += " Regions: " + "; ".join(f"{r['trend']} from {r['from_x']:g} to {r['to_x']:g}" for r in a["regions"]) + "."
    return t


def compare(series: dict[str, list[tuple[float, float]]]) -> str:
    """Textual comparison of several curves (only from supplied data)."""
    rows = {k: analyse_series(v, name=k) for k, v in series.items() if len(v) >= 2}
    if len(rows) < 2:
        return "At least two curves with data are needed to compare."
    names = list(rows)
    steepest = max(names, key=lambda n: abs(rows[n]["linear_fit"]["slope"]))
    highest = max(names, key=lambda n: rows[n]["max"]["y"])
    return f"{steepest} changes fastest (slope {rows[steepest]['linear_fit']['slope']:g}). {highest} reaches the highest value ({rows[highest]['max']['y']:g})."


def sonify_wav(points: list[tuple[float, float]], rate: int = 22050, note_s: float = 0.28) -> bytes:
    """Map y to pitch (220-880 Hz), one short tone per data point, ordered by x."""
    if len(points) < 2:
        raise ValueError("At least two data points are required for sonification.")
    pts = sorted(points)
    ys = np.array([p[1] for p in pts], float)
    span = np.ptp(ys)
    norm = (ys - ys.min()) / span if span else np.full_like(ys, 0.5)
    freqs = 220.0 * 2 ** (2 * norm)  # two octaves
    t = np.linspace(0, note_s, int(rate * note_s), endpoint=False)
    env = np.minimum(1, np.minimum(t / 0.02, (note_s - t) / 0.04))
    gap = np.zeros(int(rate * 0.04))
    sig = np.concatenate([np.concatenate([0.4 * env * np.sin(2 * np.pi * f * t), gap]) for f in freqs])
    pcm = (sig * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm.tobytes())
    return buf.getvalue()


def enrich(rep: dict) -> list[dict]:
    """Add analysis to a graph representation; returns verification checks."""
    pts = [tuple(p) for p in rep.get("data") or []]
    ax = rep.get("axes") or {}
    a = analyse_series(pts, ax.get("x"), ax.get("y"))
    checks = []
    if a.get("ok"):
        rep["analysis"] = a
        rep["detailed"] = (rep.get("short", "") + " " + describe(a, ax.get("x"), ax.get("y"))).strip()
        rep["trend"] = a["trend"] if a["trend"] != "mixed" else rep.get("trend", "mixed")
        rep["sonification"] = True
        checks.append({"check": "Data analysed", "status": "PASS", "detail": f"{a['n']} extracted points analysed with NumPy/pandas."})
    else:
        rep["sonification"] = False
        rep["detailed"] = (rep.get("short", "") + " No data points could be extracted, so no values are reported. A human or vision-model description is needed.").strip()
        checks.append({"check": "Data analysed", "status": "WARNING", "detail": a.get("reason", "")})
    return checks
