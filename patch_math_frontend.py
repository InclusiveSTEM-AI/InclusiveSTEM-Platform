
from pathlib import Path

p = Path("frontend/src/components/documents/Analysis.jsx")
s = p.read_text(encoding="utf-8")

start = s.index('        <div className="notice" role="status">', s.index('{mathResult &&'))
end = s.index('        <p><b>Recognized expression:</b>', start)

replacement = """        <div className={mathResult.ok ? 'notice' : 'error-box'}
          role={mathResult.ok ? 'status' : 'alert'}>
          <strong>
            {mathResult.ok ? 'Expression parsed' : 'Recognition not verified'}
          </strong>
          {' — Confidence: '}{Math.round((mathResult.confidence || 0) * 100)}%
          {mathResult.needs_review && <p>Human review is required. Compare the extracted expression with the original image.</p>}
          {!mathResult.ok && <p>The expression failed mathematical validation or did not meet the OCR confidence threshold. Do not rely on this transcription.</p>}
        </div>
"""

s = s[:start] + replacement + s[end:]

p.write_text(s, encoding="utf-8")
print("Math OCR frontend warning updated successfully.")
