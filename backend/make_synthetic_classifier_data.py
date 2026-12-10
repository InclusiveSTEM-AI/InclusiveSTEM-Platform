"""Create a CLEARLY LABELLED synthetic dataset for testing the XGBoost pipeline.

This is not real labelled data and must not be used to claim real-world
classification performance. It exists only to exercise feature extraction,
training, evaluation, model saving and inference plumbing.

Run from the backend folder:
    python make_synthetic_classifier_data.py
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

LABELS = ["text", "equation", "table", "graph", "diagram"]

TEXT_SAMPLES = [
    "Ohm's Law states that current through a conductor is proportional to voltage. Resistance opposes current.",
    "Photosynthesis is the process by which green plants make food using sunlight, water and carbon dioxide.",
    "The nucleus stores genetic material inside the cell. The membrane controls what enters and leaves.",
    "A hypothesis is a testable explanation. An experiment produces evidence that can support or reject it.",
    "The acceleration of an object depends on the net force and its mass. The relationship is stated below.",
    "A sorting algorithm puts items in order. It compares items and swaps them until no more swaps are needed.",
    "Probability is a measure of how likely an event is to happen. Its value lies between zero and one.",
    "A computer network connects computers so that they can share data and resources.",
    "Energy can be transferred from one store to another but the total amount is conserved.",
    "The digestive system breaks food into nutrients that the body can absorb and use.",
    "A right triangle has one angle of exactly ninety degrees. The longest side is the hypotenuse.",
    "Force is a push or a pull. A net force changes an object's motion.",
    "The operating system manages hardware and lets application programs run.",
    "Water is formed when hydrogen reacts with oxygen. The reaction releases energy.",
    "A variable is a named place in a program that stores a value.",
]

EQUATION_SAMPLES = [
    "V = I * R",
    "I = V / R",
    "a^2 + b^2 = c^2",
    "F = m * a",
    "P = f / n",
    "2H2 + O2 = 2H2O",
    "E = m * c^2",
    "P = V * I",
    "v = d / t",
    "y = m * x + b",
    "6CO2 + 6H2O = C6H12O6 + 6O2",
    "A = π * r^2",
    "V = I × R",
    "R = V / I",
    "n = m / M",
    "Q = C * V",
    "p = F / A",
    "s = u * t + 0.5 * a * t^2",
]

TABLE_SAMPLES = [
    "Voltage (V) | Current (A) | Resistance (ohm)\n2 | 0.2 | 10\n4 | 0.4 | 10\n6 | 0.6 | 10",
    "Requirement | Source\nSunlight | The Sun\nWater | The soil\nCarbon dioxide | The air",
    "Organ | Main function\nMouth | Chews food\nStomach | Breaks food down\nSmall intestine | Absorbs nutrients",
    "Type | Coverage\nLAN | A building\nMAN | A city\nWAN | A large area",
    "Event | Probability\nHeads | 0.5\nSix on a die | 0.17\nAce from cards | 0.08",
    "Trial | Voltage (V) | Current (A)\n1 | 2.0 | 0.21\n2 | 4.0 | 0.39\n3 | 6.0 | 0.62",
    "Matrix | Size\nRow matrix | 1 by n\nColumn matrix | n by 1\nSquare matrix | n by n",
    "Task | Handled by\nMemory | Operating system\nStorage | Operating system\nDevices | Operating system",
    "Material | Density (g/cm3)\nWater | 1.0\nAluminium | 2.7\nIron | 7.9",
    "Month | Rainfall (mm)\nJanuary | 42\nFebruary | 38\nMarch | 55",
]

GRAPH_SAMPLES = [
    "Figure 1: Graph of Current vs Voltage. x-axis: Voltage (V); y-axis: Current (A); data: (2,0.2),(4,0.4),(6,0.6)",
    "Figure 2: Graph of Plant Height vs Days. x-axis: Days; y-axis: Height (cm); data: (1,2),(5,6),(10,12)",
    "Figure 3: Plot of Probability vs Favourable Outcomes. x-axis: Favourable outcomes; y-axis: Probability; data: (1,0.17),(2,0.33),(3,0.5)",
    "Figure 4: Graph of Force vs Extension. x-axis: Extension (cm); y-axis: Force (N); data: (1,2),(2,4),(3,6)",
    "Figure 5: Line graph of Temperature vs Time. x-axis: Time (s); y-axis: Temperature (C); data: (0,20),(5,30),(10,40)",
    "Figure 6: Scatter chart of Speed vs Time. x-axis: Time (s); y-axis: Speed (m/s); data: (1,3),(2,6),(3,9)",
    "Figure 7: Bar chart of Oxygen Released vs Sunlight. x-axis: Sunlight (hours); y-axis: Oxygen (units); data: (2,4),(4,8),(6,12)",
    "Figure 8: Graph of Resistance vs Length. x-axis: Length (m); y-axis: Resistance (ohm); data: (1,5),(2,10),(3,15)",
]

DIAGRAM_SAMPLES = [
    "Figure 1: Circuit diagram of a battery and resistor. Labels: battery, resistor, ammeter",
    "Figure 2: Diagram of a right triangle. Labels: side a, side b, hypotenuse c",
    "Figure 3: Diagram of an animal cell. Labels: nucleus, membrane, mitochondria",
    "Figure 4: Diagram of a leaf during photosynthesis. Labels: sunlight, carbon dioxide, water, glucose, oxygen",
    "Figure 5: Diagram of a flowchart. Labels: start, compare, found, end",
    "Figure 6: Diagram of the human digestive system. Labels: mouth, food pipe, stomach, small intestine, large intestine",
    "Figure 7: Diagram of a simple network. Labels: server, switch, computer, printer",
    "Figure 8: Diagram of operating system layers. Labels: hardware, operating system, applications",
]


def _meta(label: str, rng: random.Random) -> dict:
    jitter = lambda low, high: round(rng.uniform(low, high), 3)
    if label == "graph":
        return {"aspect_ratio": jitter(2.0, 5.0), "image_count": rng.randint(1, 2),
                "drawing_count": rng.randint(8, 24), "line_count_page": rng.randint(18, 60),
                "image_coverage": jitter(0.2, 0.75)}
    if label == "diagram":
        return {"aspect_ratio": jitter(1.5, 4.0), "image_count": rng.randint(1, 2),
                "drawing_count": rng.randint(12, 45), "line_count_page": rng.randint(25, 110),
                "image_coverage": jitter(0.3, 0.9)}
    if label == "table":
        return {"aspect_ratio": jitter(4.0, 14.0), "image_count": 0,
                "drawing_count": rng.randint(0, 4), "line_count_page": rng.randint(2, 20),
                "image_coverage": 0.0}
    if label == "equation":
        return {"aspect_ratio": jitter(3.0, 10.0), "image_count": 0,
                "drawing_count": rng.randint(0, 2), "line_count_page": rng.randint(0, 8),
                "image_coverage": 0.0}
    return {"aspect_ratio": jitter(6.0, 22.0), "image_count": rng.randint(0, 1),
            "drawing_count": rng.randint(0, 3), "line_count_page": rng.randint(0, 10),
            "image_coverage": jitter(0.0, 0.1)}


def generate(rows_per_class: int = 50, seed: int = 42, groups_per_class: int = 12):
    rng = random.Random(seed)
    pools = {"text": TEXT_SAMPLES, "equation": EQUATION_SAMPLES, "table": TABLE_SAMPLES,
             "graph": GRAPH_SAMPLES, "diagram": DIAGRAM_SAMPLES}
    rows = []
    group_counter = 0
    for label in LABELS:
        pool = pools[label]
        groups = [f"{label}-doc-{i + 1}" for i in range(groups_per_class)]
        group_counter += groups_per_class
        for i in range(rows_per_class):
            source = pool[i % len(pool)]
            if label == "text" and i >= len(pool):
                source = source + " This is an additional explanatory sentence for practice."
            group = groups[i % len(groups)]
            rows.append({
                "source_text": source,
                "content_type": label,
                "document_id": group,
                "synthetic": "true",
                **_meta(label, rng),
            })
    rng.shuffle(rows)
    return rows, group_counter


def main():
    parser = argparse.ArgumentParser(description="Generate a clearly labelled synthetic classifier dataset.")
    parser.add_argument("--rows-per-class", type=int, default=50)
    parser.add_argument("--groups-per-class", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "classifier" / "synthetic_demo.csv"))
    args = parser.parse_args()
    rows, _ = generate(args.rows_per_class, args.seed, args.groups_per_class)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} SYNTHETIC rows to {out}")
    print("These rows are generated templates, not real labelled documents. Do not report real-world performance from this file.")


if __name__ == "__main__":
    main()
