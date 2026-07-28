"""Generate Prologic Tunisia logo PNG for PDF and frontend branding."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIRS = (
    ROOT / "assets" / "branding",
    ROOT.parent / "frontend" / "public",
)

W, H = 520, 150
img = Image.new("RGBA", (W, H), (255, 255, 255, 0))
draw = ImageDraw.Draw(img)

draw.rounded_rectangle((8, 18, 118, 132), radius=16, fill=(15, 76, 129, 255))
draw.rounded_rectangle((28, 38, 98, 112), radius=10, outline=(255, 255, 255, 220), width=3)
draw.polygon([(43, 95), (63, 55), (83, 95)], fill=(255, 255, 255, 240))

try:
    title_font = ImageFont.truetype("arialbd.ttf", 46)
    sub_font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    title_font = ImageFont.load_default()
    sub_font = ImageFont.load_default()

draw.text((138, 34), "PROLOGIC", fill=(11, 31, 51, 255), font=title_font)
draw.text((142, 92), "TUNISIA", fill=(15, 76, 129, 255), font=sub_font)
draw.line((138, 86, 500, 86), fill=(203, 213, 225, 255), width=2)

for directory in OUT_DIRS:
    directory.mkdir(parents=True, exist_ok=True)
    img.save(directory / "prologic-logo.png", "PNG")
    print(f"Wrote {directory / 'prologic-logo.png'}")
