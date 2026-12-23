"""contact_sheet.py FRAMES_DIR OUT_PREFIX ORDER_FILE — one row per video (its hook frames), 8 rows per sheet."""
import os, sys
from PIL import Image, ImageDraw, ImageFont
fdir, out, order = sys.argv[1:4]
names = [l.strip() for l in open(order) if l.strip()]
MONO = ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/System/Library/Fonts/Menlo.ttc")  # Linux, macOS
font = ImageFont.truetype(next((f for f in MONO if os.path.exists(f)), MONO[0]), 18)
for s in range(0, len(names), 8):
    rows = names[s:s + 8]
    sheet = Image.new("RGB", (3 * 240 + 10, len(rows) * 330), "white")
    d = ImageDraw.Draw(sheet)
    for r, n in enumerate(rows):
        d.text((4, r * 330 + 4), n, fill="black", font=font)
        for c, t in enumerate(("0.5", "2.5", "5")):
            p = os.path.join(fdir, f"{n}-{t}.jpg")
            if os.path.exists(p):
                im = Image.open(p); im.thumbnail((240, 300))
                sheet.paste(im, (c * 245, r * 330 + 28))
    sheet.save(f"{out}-{s // 8 + 1}.jpg", quality=80)
    print(f"{out}-{s // 8 + 1}.jpg")
