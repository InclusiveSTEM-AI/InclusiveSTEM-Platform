
from pathlib import Path

p = Path("../backend/inclusive/routers/math_ocr.py")
s = p.read_text(encoding="utf-8")

anchor = '''    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(422, "The uploaded file is not a valid PNG or JPEG image.")
'''

assert anchor in s, "Expected insertion point not found."
assert "return math_ocr_provider.recognize(data)" not in s

addition = '''
    try:
        return math_ocr_provider.recognize(data)
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
'''

s = s.replace(anchor, anchor + addition, 1)
p.write_text(s, encoding="utf-8")

print("Math OCR backend route fixed successfully.")
