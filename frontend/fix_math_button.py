
from pathlib import Path

p = Path("src/components/documents/Analysis.jsx")
s = p.read_text(encoding="utf-8")

old_state = "  const [mathLoading, setMathLoading] = useState(false)"
assert old_state in s and "const [mathFile" not in s
s = s.replace(
    old_state,
    old_state + "\n  const [mathFile, setMathFile] = useState(null)",
    1
)

old_form = "    form.append('image', file)"
assert old_form in s
s = s.replace(
    old_form,
    "    const form = new FormData()\n" + old_form,
    1
)

old_input = "        onChange={e => recognizeMath(e.target.files?.[0])}"
assert old_input in s
s = s.replace(
    old_input,
    "        onChange={e => { setMathFile(e.target.files?.[0] || null); setMathResult(null); setMathError('') }}",
    1
)

old_loading = "      {mathLoading &&"
assert old_loading in s
s = s.replace(
    old_loading,
    "      <button type=\"button\" disabled={!mathFile || mathLoading} onClick={() => recognizeMath(mathFile)}>Analyze Equation</button>\n\n" + old_loading,
    1
)

p.write_text(s, encoding="utf-8")
print("Math OCR button and FormData fix applied successfully.")
