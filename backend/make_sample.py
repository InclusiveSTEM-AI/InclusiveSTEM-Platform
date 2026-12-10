"""Generates SYNTHETIC/DEMO PDFs into data/sample_pdfs. Run: python make_sample.py

Two groups are written:
  * flat files at the root (kept for backward compatibility with the original demo)
  * subject folders (biology/, computer_science/, mathematics/, ...) for the
    "Try with a sample PDF" cards in the app
All content is synthetic and written to exercise the pipeline (text, equations,
tables, graphs, diagrams). It is not copied from any textbook.
"""
from pathlib import Path
import fitz

DOCS = {
 "physics_ohms_law": ["Ohm's Law", "Ohm's Law states that current through a conductor is proportional to voltage.", "V = I * R",
   "Voltage (V) | Current (A) | Resistance (ohm)\n2 | 0.2 | 10\n4 | 0.4 | 10\n6 | 0.6 | 10",
   "Figure 1: Graph of Current vs Voltage. x-axis: Voltage (V); y-axis: Current (A); data: (2,0.2),(4,0.4),(6,0.6)",
   "Figure 2: Circuit diagram of a battery and resistor. Labels: battery, resistor, ammeter"],
 "mathematics_geometry": ["Pythagorean Theorem", "In a right triangle the squares of the legs sum to the square of the hypotenuse.", "a^2 + b^2 = c^2",
   "Figure 1: Diagram of a right triangle. Labels: side a, side b, hypotenuse c"],
 "chemistry_reaction": ["Water formation", "Hydrogen reacts with oxygen to form water.", "2H2 + O2 = 2H2O",
   "Figure 1: Diagram of a water molecule. Labels: oxygen, hydrogen, hydrogen"],
 "biology_cell": ["The Cell", "The nucleus stores genetic material inside the cell.",
   "Figure 1: Diagram of an animal cell. Labels: nucleus, membrane, mitochondria"],
 "cs_algorithm": ["Linear Search", "The algorithm checks each item in a loop until the target is found.",
   "Figure 1: Diagram of a flowchart. Labels: start, compare, found, end"],
 "science_method": ["Scientific Method", "A hypothesis is tested with an experiment and revised.",
   "Figure 1: Graph of Plant Height vs Days. x-axis: Days; y-axis: Height (cm); data: (1,2),(5,6),(10,12)"],
}

# ---- subject-organised demo PDFs for the "Try with a sample PDF" cards ----
SUBJECTS = {
 "biology": {
   "photosynthesis": ["Photosynthesis",
     "Photosynthesis is the process by which green plants make their own food using sunlight, water and carbon dioxide.",
     "Chlorophyll is a green pigment in the leaves that absorbs sunlight so it can be used as energy.",
     "1. The leaves absorb sunlight using chlorophyll.\n2. The roots absorb water from the soil.\n3. The leaves take in carbon dioxide from the air.\n4. Light energy is used to combine water and carbon dioxide.\n5. Glucose is produced as food for the plant.\n6. Oxygen is released into the air.",
     "6CO2 + 6H2O = C6H12O6 + 6O2",
     "Requirement | Source\nSunlight | The Sun\nWater | The soil\nCarbon dioxide | The air",
     "Figure 1: Graph of Oxygen Released vs Sunlight. x-axis: Sunlight (hours); y-axis: Oxygen (units); data: (2,4),(4,8),(6,12)",
     "Figure 2: Diagram of a leaf during photosynthesis. Labels: sunlight, carbon dioxide, water, glucose, oxygen"],
   "human_digestive_system": ["Human Digestive System",
     "The digestive system breaks down food into small nutrients that the body can absorb and use for energy.",
     "1. Food is chewed in the mouth and mixed with saliva.\n2. The food travels down the food pipe to the stomach.\n3. The stomach breaks the food down further using acid.\n4. Nutrients are absorbed in the small intestine.\n5. Water is absorbed and waste is removed by the large intestine.",
     "Organ | Main function\nMouth | Chews food\nStomach | Breaks food down with acid\nSmall intestine | Absorbs nutrients\nLarge intestine | Absorbs water",
     "Figure 1: Diagram of the human digestive system. Labels: mouth, food pipe, stomach, small intestine, large intestine"]},
 "computer_science": {
   "computer_networks": ["Computer Networks",
     "A computer network is a group of computers that are connected together so they can share data and resources.",
     "A LAN is a network that connects computers in a small area such as a single building.",
     "Type | Coverage\nLAN | A small area such as a building\nMAN | A city\nWAN | A large geographical area",
     "Figure 1: Diagram of a simple network. Labels: server, switch, computer, printer"],
   "operating_systems": ["Operating Systems",
     "An operating system is software that manages the hardware of a computer and lets other programs run.",
     "A process is a program that is currently running on the computer.",
     "Task | Handled by the operating system\nMemory | Decides which program uses memory\nStorage | Reads and writes files\nDevices | Controls the keyboard and screen",
     "Figure 1: Diagram of operating system layers. Labels: hardware, operating system, applications"]},
 "mathematics": {
   "probability_basics": ["Probability Basics",
     "Probability is a measure of how likely an event is to happen. It is a number between 0 and 1.",
     "P = f / n",
     "Here f is the number of favourable outcomes and n is the total number of outcomes.",
     "Event | Probability\nGetting heads on a coin | 0.5\nRolling a six on a die | 0.17\nDrawing an ace from cards | 0.08",
     "Example: A fair coin has two sides. The probability of getting heads is 1 divided by 2, which is 0.5.",
     "Figure 1: Graph of Probability vs Number of Favourable Outcomes. x-axis: Favourable outcomes; y-axis: Probability; data: (1,0.17),(2,0.33),(3,0.5)"],
   "matrix_basics": ["Matrix Basics",
     "A matrix is a rectangular arrangement of numbers in rows and columns.",
     "The size of a matrix is written as rows by columns.",
     "Matrix | Size\nRow matrix | 1 by n\nColumn matrix | n by 1\nSquare matrix | n by n",
     "Figure 1: Diagram of a 2 by 2 matrix. Labels: row 1, row 2, column 1, column 2"]},
}

out = Path(__file__).resolve().parent.parent / "data" / "sample_pdfs"
out.mkdir(parents=True, exist_ok=True)


def write_pdf(path, blocks):
    pdf = fitz.open(); page = pdf.new_page(); y = 40
    for b in blocks:
        h = 20 * (b.count("\n") + 1) + 14
        page.insert_textbox(fitz.Rect(40, y, 550, y + h + 30), b, fontsize=12); y += h + 30
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(path)


for name, blocks in DOCS.items():
    write_pdf(out / f"{name}.pdf", blocks)
for subject, docs in SUBJECTS.items():
    for name, blocks in docs.items():
        write_pdf(out / subject / f"{name}.pdf", blocks)
print("Sample PDFs written to", out)

