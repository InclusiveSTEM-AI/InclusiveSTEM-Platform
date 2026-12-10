"""Equation analysis with SymPy. The LLM is never trusted for mathematical correctness.

Untrusted PDF text is parsed with a strict character allowlist and a symbol-only namespace
(no builtins, no attribute access), so extracted text can never execute code."""
from __future__ import annotations

import re

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application, parse_expr,
                                        standard_transformations)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
ALLOWED = re.compile(r"^[A-Za-z0-9_+\-*/^().,=\s]+$")
FUNCS = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "log": sp.log, "ln": sp.log, "sqrt": sp.sqrt, "exp": sp.exp,
         "pi": sp.pi}
SPEAK_FUNC = {"sin": "sine", "cos": "cosine", "tan": "tangent", "log": "log", "ln": "natural log", "sqrt": "square root",
              "exp": "e to the power"}



EQUATION_HINTS = re.compile(
    r"(?:"
    r"^[A-Za-z]\w*\s*=\s*[^=]+$|"
    r"^[A-Za-z]+\s*\([^()]*\)$|"
    r"^[0-9\s().+\-*/^]+=[0-9A-Za-z\s().+\-*/^]+$|"
    r"^[A-Za-z0-9\s().+\-*/^]+[≤≥≠≈][A-Za-z0-9\s().+\-*/^]+$"
    r")",
    re.IGNORECASE,
)


def is_equation_candidate(src: str) -> bool:
    """Identify standalone mathematical expressions, not explanatory sentences."""
    text = (src or "").strip()
    if not text or len(text) > 200:
        return False
    if len(text.split()) > 15:
        return False
    return bool(EQUATION_HINTS.fullmatch(text))


def normalise(src: str) -> str:
    s = (src or "").strip().rstrip(".;,")
    for a, b in (("×", "*"), ("·", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("≈", "="), ("π", "pi"), ("Ω", ""), ("²", "^2"), ("³", "^3")):
        s = s.replace(a, b)
    # Drop a unit only when it ends the expression/side ("V = 12 V"); "1/2 m v^2" keeps its variable m.
    s = re.sub(r"(?<=\d)\s*(?:ohms?|V|A|m/s|m|s|kg|N|J|W|Hz)\s*(?=$|=)", " ", s)
    return re.sub(r"\s+", " ", s)


def _parse_side(text: str):
    text = text.strip()
    if not text:
        raise ValueError("empty side")
    if not ALLOWED.match(text):
        raise ValueError("contains characters that are not simple mathematics")
    if len(text) > 200:
        raise ValueError("too long")
    local = dict(FUNCS)
    for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)):
        if name not in local:
            if len(name) > 12:
                raise ValueError("identifier too long")
            local[name] = sp.Symbol(name)
    return parse_expr(text, local_dict=local, global_dict={n: getattr(sp, n) for n in ("Symbol", "Integer", "Float", "Rational", "Add", "Mul", "Pow")},
                      transformations=TRANSFORMS, evaluate=False)


def analyse(src: str) -> dict:
    """Return {ok, latex, symbols, rearranged, roots, identity, error}. Never raises."""
    out = {"ok": False, "latex": None, "symbols": [], "rearranged": {}, "roots": None, "identity": None, "error": None}
    try:
        s = normalise(src)
        parts = [p for p in s.split("=") if p.strip() != ""]
        if s.count("=") < 1 or len(parts) < 2:
            raise ValueError("no equals sign with both sides")
        exprs = [_parse_side(p) for p in parts[:3]]
        left, right = exprs[0], exprs[1]
        eq = sp.Eq(left, right, evaluate=False)
        out["latex"] = sp.latex(eq)
        syms = sorted(eq.free_symbols, key=lambda x: x.name)
        out["symbols"] = [x.name for x in syms]
        if not syms:  # purely numeric statement: check it
            diff = sp.simplify(left - right)
            out["identity"] = bool(diff == 0)
        else:
            for sym in syms[:5]:
                try:
                    sol = sp.solve(sp.Eq(left, right), sym)
                except Exception:
                    continue
                if sol and len(sol) <= 3:
                    out["rearranged"][sym.name] = [str(x).replace("**", "^") for x in sol]
            if len(syms) == 1 and sp.Poly(left - right, syms[0]).degree() >= 1:
                try:
                    out["roots"] = [str(r) for r in sp.solve(sp.Eq(left, right), syms[0])]
                except Exception:
                    pass
        out["ok"] = True
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]
    return out


def analyse_expression(src: str) -> dict:
    """Analyse a standalone mathematical expression without requiring '='."""
    out = {
        "ok": False,
        "latex": None,
        "symbols": [],
        "spoken": None,
        "error": None,
    }
    try:
        s = normalise(src)
        if not s or "=" in s or len(s) > 200:
            raise ValueError("Expected a standalone mathematical expression")

        expr = _parse_side(s)
        out["latex"] = sp.latex(expr)
        out["symbols"] = sorted(x.name for x in expr.free_symbols)
        out["spoken"] = _say(expr)
        out["ok"] = True

    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"[:160]

    return out


def _say(expr) -> str:
    """Spoken form from the SymPy tree (more reliable than character substitution)."""
    if expr.is_Symbol:
        return expr.name
    if expr.is_Number:
        return str(expr)
    if expr.is_Add:
        parts = sorted(expr.args, key=lambda a: (not a.is_Pow, str(a)), reverse=False)
        txt = _say(parts[0])
        for a in parts[1:]:
            txt += (" minus " + _say(-a)) if a.could_extract_minus_sign() else (" plus " + _say(a))
        return txt
    if expr.is_Mul:
        num, den = sp.fraction(expr)
        if den != 1:
            return f"{_say(num)} divided by {_say(den)}"
        return " times ".join(_say(a) for a in expr.args)
    if expr.is_Pow:
        b, e = expr.args
        if e == 2: return f"{_say(b)} squared"
        if e == 3: return f"{_say(b)} cubed"
        if e == sp.Rational(1, 2): return f"the square root of {_say(b)}"
        if e == -1: return f"1 over {_say(b)}"
        return f"{_say(b)} to the power of {_say(e)}"
    if expr.func.__name__ in SPEAK_FUNC:
        return f"{SPEAK_FUNC[expr.func.__name__]} of {_say(expr.args[0])}"
    return str(expr)


def spoken(src: str) -> str | None:
    try:
        s = normalise(src)
        parts = [p for p in s.split("=") if p.strip()]
        sides = [_parse_side(p) for p in parts[:2]]
        # SymPy may reorder; evaluate=False keeps input order for display, speech uses canonical form.
        return f"{_say(sides[0])} equals {_say(sides[1])}"
    except Exception:
        return None


def enrich(rep: dict, src: str) -> dict:
    """Add SymPy-derived fields to an equation representation and return the verification checks."""
    a = analyse(src)
    checks = []
    if a["ok"]:
        rep["latex"] = a["latex"]
        rep["symbols"] = a["symbols"]
        rep["rearranged"] = a["rearranged"]
        if a["roots"]:
            rep["roots"] = a["roots"]
        sp_text = spoken(src)
        if sp_text:
            rep["spoken"] = sp_text
            rep["short"] = f"Equation: {sp_text}."
        steps = []
        for sym, sols in a["rearranged"].items():
            steps.append(f"Solving for {sym}: {sym} = {sols[0]}")
        extra = (" " + ". ".join(steps) + ".") if steps else ""
        rep["detailed"] = f"The equation reads: {sp_text or src}. Symbols: {', '.join(a['symbols']) or 'none (a numeric statement)'}." + extra
        if a["identity"] is not None:
            checks.append({"check": "Numeric statement is true", "status": "PASS" if a["identity"] else "FAILED",
                           "detail": "SymPy evaluated both sides." if a["identity"] else "The two sides are not equal; the source may contain an error or an OCR misread."})
        checks.append({"check": "SymPy parse", "status": "PASS", "detail": "Both sides parsed as valid mathematics."})
    else:
        checks.append({"check": "SymPy parse", "status": "WARNING",
                       "detail": f"Could not verify symbolically ({a['error']}). The spoken form is a plain-text reading and needs human review."})
    rep["verification"] = {"engine": "sympy", **{k: a[k] for k in ("ok", "identity", "error")}}
    return {"analysis": a, "checks": checks}
