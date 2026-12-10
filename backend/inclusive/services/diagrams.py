"""Diagram helpers: structured description and a tactile-ready SVG PROTOTYPE (not physically validated)."""
from __future__ import annotations

import html


def tactile_svg(components: list[str], relationships: list[tuple[str, str]] | None = None) -> str:
    comps = [c for c in components if c][:12]
    if not comps:
        return ""
    cols = 3
    w, h, gx, gy = 150, 60, 50, 60
    pos = {c: (20 + (i % cols) * (w + gx), 20 + (i // cols) * (h + gy)) for i, c in enumerate(comps)}
    rows = (len(comps) + cols - 1) // cols
    W, H = 40 + cols * w + (cols - 1) * gx, 40 + rows * h + (rows - 1) * gy
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img"><title>Tactile-ready diagram prototype</title>',
             '<defs><marker id="a" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#000"/></marker></defs>']
    for a, b in relationships or []:
        if a in pos and b in pos:
            (x1, y1), (x2, y2) = pos[a], pos[b]
            parts.append(f'<line x1="{x1 + w / 2}" y1="{y1 + h / 2}" x2="{x2 + w / 2}" y2="{y2 + h / 2}" stroke="#000" stroke-width="4" marker-end="url(#a)"/>')
    for c, (x, y) in pos.items():
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" stroke="#000" stroke-width="4"/>'
                     f'<text x="{x + w / 2}" y="{y + h / 2 + 6}" font-size="18" text-anchor="middle" font-family="sans-serif">{html.escape(c[:18])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def enrich(rep: dict) -> None:
    labels = rep.get("labels") or []
    rels = [tuple(r) for r in rep.get("relations") or [] if isinstance(r, (list, tuple)) and len(r) == 2]
    if labels:
        rep["svg"] = tactile_svg(labels, rels)
        rep["components"] = labels
        rep["high_level"] = f"A diagram with {len(labels)} labelled parts: {', '.join(labels)}."
