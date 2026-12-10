import pipeline
import glob
from pathlib import Path

files = glob.glob("../data/sample_pdfs/**/*.pdf", recursive=True)

for f in files:
    p = Path(f)
    print("\n===", p.name, "===")

    result = pipeline.process_pdf(
        open(f, "rb").read(),
        p.name
    )

    for i, e in enumerate(result.get("elements", [])):
        print(
            i + 1,
            ":",
            e.get("classification", {}).get("label"),
            "|",
            repr(e.get("source", ""))[:250]
        )