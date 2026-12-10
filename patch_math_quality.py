
from pathlib import Path

p = Path("backend/inclusive/providers/math_ocr.py")
s = p.read_text(encoding="utf-8")

start = s.index("def _recognize_with_tesseract")
end = s.index("\ndef recognize", start)

section = s[start:end]

old = '"ok": analysis["ok"],'
new = '"ok": bool(analysis["ok"] and confidence >= 0.85),'

assert section.count(old) == 1, "Expected fallback result not found."

section = section.replace(old, new, 1)
s = s[:start] + section + s[end:]

p.write_text(s, encoding="utf-8")

print("Math OCR confidence gate added successfully.")
