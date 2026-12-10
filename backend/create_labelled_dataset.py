import pipeline
import glob
import csv
from pathlib import Path

files = glob.glob("../data/sample_pdfs/**/*.pdf", recursive=True)

output = "../data/classifier/real_labelled.csv"

rows = []

for f in files:
    p = Path(f)

    result = pipeline.process_pdf(
        open(f, "rb").read(),
        p.name
    )

    for e in result.get("elements", []):
        classification = e.get("classification", {})

        rows.append({
            "source_text": e.get("source", "").strip(),
            "content_type": classification.get("label", ""),
            "document_id": p.stem,
            "synthetic": "false"
        })

with open(output, "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "source_text",
            "content_type",
            "document_id",
            "synthetic"
        ]
    )

    writer.writeheader()
    writer.writerows(rows)

print("Created:", output)
print("Rows:", len(rows))