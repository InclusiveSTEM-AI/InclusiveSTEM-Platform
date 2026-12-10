from PIL import Image, ImageDraw, ImageFont

image = Image.new("RGB", (1000, 250), "white")
draw = ImageDraw.Draw(image)

font = ImageFont.truetype(
    r"C:\Windows\Fonts\arial.ttf", 100
)

draw.text((80, 55), "2x + 3 = 7", fill="black", font=font)

image.save("test_equation.png")
print("Created test_equation.png")
