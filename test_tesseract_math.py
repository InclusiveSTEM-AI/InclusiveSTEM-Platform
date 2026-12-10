from PIL import Image, ImageEnhance, ImageFilter
import pytesseract

img = Image.open("test_equation.png").convert("L")

# Original image
print("ORIGINAL:")
print(pytesseract.image_to_string(img, config="--psm 7"))

# Upscaled image
large = img.resize((2000, 500))
print("\nUPSCALED:")
print(pytesseract.image_to_string(large, config="--psm 7"))

# Upscaled and thresholded image
processed = large.point(lambda p: 255 if p > 160 else 0)
print("\nTHRESHOLDED:")
print(pytesseract.image_to_string(processed, config="--psm 7"))