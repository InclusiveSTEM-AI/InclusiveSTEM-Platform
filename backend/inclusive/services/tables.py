"""Accessible table output: summary, CSV and a screen-reader friendly HTML table."""
from __future__ import annotations

import csv
import html
import io
import re


def _num(v: str):
    m = re.fullmatch(r"\s*[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?\s*", str(v))
    return float(v) if m else None


def summarise(rows: list[list[str]]) -> str:
    if len(rows) < 2:
        return ""
    head, body = rows[0], rows[1:]
    bits = []
    for j, h in enumerate(head):
        col = [_num(r[j]) for r in body if j < len(r)]
        if col and all(c is not None for c in col) and len(col) >= 2:
            if all(b > a for a, b in zip(col, col[1:])): tr = "increases down the rows"
            elif all(b < a for a, b in zip(col, col[1:])): tr = "decreases down the rows"
            elif len(set(col)) == 1: tr = f"is constant at {col[0]:g}"
            else: tr = "varies"
            bits.append(f"{h} {tr} (from {min(col):g} to {max(col):g})")
    return "; ".join(bits) + "." if bits else ""


def to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def to_html(rows: list[list[str]], caption: str = "") -> str:
    if not rows:
        return "<p>No table data.</p>"
    out = ["<table>"]
    if caption:
        out.append(f"<caption>{html.escape(caption)}</caption>")
    out.append("<thead><tr>" + "".join(f'<th scope="col">{html.escape(c)}</th>' for c in rows[0]) + "</tr></thead><tbody>")
    for r in rows[1:]:
        out.append("<tr>" + "".join((f'<th scope="row">{html.escape(c)}</th>' if i == 0 else f"<td>{html.escape(c)}</td>") for i, c in enumerate(r)) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def enrich(rep: dict) -> None:
    rows = rep.get("table") or []
    s = summarise(rows)
    if s:
        rep["summary"] = s
        rep["detailed"] = (rep.get("detailed", "") + " Trends: " + s).strip()
