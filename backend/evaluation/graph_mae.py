from pathlib import Path
import fitz
import numpy as np
from PIL import Image


PDF_PATH = r"..\data\classifier\pdfs\motion_phy.pdf"
IMAGE_PATH = r"..\data\classifier\pdfs\motion_page2.png"

# Ground-truth function stated in the textbook
def ground_truth(t):
    return 0.08 * (t ** 3)


# ---------------------------------------------------------
# Load rendered page
# ---------------------------------------------------------

img = np.array(Image.open(IMAGE_PATH).convert("RGB"))

# Graph region on rendered page 2.
# These bounds are deliberately restricted to Fig. 2.1.
graph = img[180:430, 760:1120]

# ---------------------------------------------------------
# Detect textbook blue
# ---------------------------------------------------------

r = graph[:, :, 0].astype(int)
g = graph[:, :, 1].astype(int)
b = graph[:, :, 2].astype(int)

blue = (
    (b > 200)
    & (g > 150)
    & (r < 180)
    & ((b - r) > 50)
)

ys, xs = np.where(blue)

print("Detected blue pixels:", len(xs))

if len(xs) == 0:
    raise RuntimeError("No graph-colored pixels detected.")

print(
    "Detected region:",
    (
        int(xs.min() + 760),
        int(ys.min() + 180),
        int(xs.max() + 760),
        int(ys.max() + 180),
    ),
)

# ---------------------------------------------------------
# Save detected pixels for inspection
# ---------------------------------------------------------

debug = np.zeros_like(graph)
debug[blue] = [0, 173, 239]

Image.fromarray(debug).save(
    r"..\data\classifier\pdfs\graph_blue_debug.png"
)

print("Saved debug image:")
print(r"..\data\classifier\pdfs\graph_blue_debug.png")

# ---------------------------------------------------------
# Pixel -> graph coordinate calibration
# ---------------------------------------------------------

X_ORIGIN = 774.0       # t = 2.0 s
X_PIXELS_PER_SECOND = 72.0

Y_ORIGIN = 418.0       # x = 0 m
Y_PIXELS_PER_METER = 12.25

# ---------------------------------------------------------
# Extract one curve position for each detected x-pixel
# ---------------------------------------------------------

curve_points = []

for px in sorted(set(xs)):
    py_values = ys[xs == px]

    if len(py_values) == 0:
        continue

    py = float(np.median(py_values))

    # Convert rendered pixel coordinates to graph coordinates
    t = 2.0 + ((px + 760.0) - X_ORIGIN) / X_PIXELS_PER_SECOND
    position = (Y_ORIGIN - (py + 180.0)) / Y_PIXELS_PER_METER

    # Only evaluate the actual plotted domain
    if 2.0 <= t <= 6.0 and position >= 0:
        curve_points.append((t, position))

# ---------------------------------------------------------
# Compare extracted curve with textbook equation
# ---------------------------------------------------------

errors = []

for t, predicted_position in curve_points:
    true_position = ground_truth(t)
    errors.append(abs(predicted_position - true_position))

if not errors:
    raise RuntimeError("No valid curve points remained after calibration.")

mae = float(np.mean(errors))

print()
print("Valid extracted curve points:", len(curve_points))
print("Graph MAE:", round(mae, 6), "m")

print()
print("First 10 extracted points:")
for t, position in curve_points[:10]:
    print(
        "t =", round(t, 4),
        "predicted =", round(position, 4),
        "true =", round(ground_truth(t), 4),
        "error =", round(abs(position - ground_truth(t)), 4)
    )

import json
out = Path(r"..\data\eval\graphs.json")
item = {"pdf": "motion_phy.pdf", "page": 2, "truth": [[round(t,6), round(ground_truth(t),6)] for t,_ in curve_points], "predicted": [[round(t,6), round(y,6)] for t,y in curve_points], "description_correct": None}
out.write_text(json.dumps([item], indent=2), encoding="utf-8")
print("Saved evaluation dataset:", out)
