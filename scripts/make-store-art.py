#!/usr/bin/env python3
"""App icons and Play Store art: python3 scripts/make-store-art.py (needs Pillow, plus the Lora and
DejaVu Sans Mono fonts for the feature graphic; paths below are Debian/Ubuntu's).
Writes app/assets/{icon,adaptive-icon,monochrome-icon,splash-icon}.png and deploy/store/*.png."""
# The check-in seal from the Home screen: an ember ring, drained at the top, around an ember dot.
import pathlib
from PIL import Image, ImageDraw, ImageFont
ROOT = str(pathlib.Path(__file__).resolve().parent.parent) + "/"
pathlib.Path(ROOT, "deploy/store").mkdir(parents=True, exist_ok=True)   # gitignored: absent on a fresh clone
BG, EMBER, TRACK, FG = (14, 16, 20, 255), (255, 124, 72, 255), (38, 42, 51, 255), (236, 233, 227, 255)
SS = 4  # supersample

def seal(size, radius, width, dot, bg=None, ring=EMBER, track=TRACK, center=None):
    S = size * SS
    im = Image.new("RGBA", (S, S), bg or (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = (center or (size / 2, size / 2)); cx, cy = cx * SS, cy * SS
    r, w = radius * SS, width * SS
    box = [cx - r, cy - r, cx + r, cy + r]
    if track: d.ellipse(box, outline=track, width=w)
    start, sweep = -90 + 62, 360 - 62          # the drained part sits at the top, like time running out
    d.arc(box, start, start + sweep, fill=ring, width=w)
    import math
    for a in (start, start + sweep):            # round caps
        x, y = cx + (r - w / 2) * math.cos(math.radians(a)), cy + (r - w / 2) * math.sin(math.radians(a))
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=ring)
    d.ellipse([cx - dot * SS, cy - dot * SS, cx + dot * SS, cy + dot * SS], fill=ring)
    return im.resize((size, size), Image.LANCZOS)

out = ROOT + "app/assets/"
seal(1024, 330, 70, 58, bg=BG).convert("RGB").save(out + "icon.png")                       # iOS: opaque, no alpha
seal(1024, 236, 52, 42).save(out + "adaptive-icon.png")                                     # Android foreground, inside the 66% safe zone
seal(1024, 236, 52, 42, ring=(255, 255, 255, 255), track=None).save(out + "monochrome-icon.png")  # Android 13+ themed icons
seal(1024, 300, 60, 50).save(out + "splash-icon.png")
seal(512, 165, 35, 29, bg=BG).save(ROOT + "deploy/store/play-icon-512.png")              # Play listing hi-res icon

# Play feature graphic 1024x500: seal left, wordmark right
W, H = 1024, 500
fg = Image.new("RGBA", (W * SS, H * SS), BG)
ring = seal(360, 128, 26, 21)
fg.paste(ring.resize((360 * SS, 360 * SS), Image.LANCZOS), (70 * SS, 70 * SS), ring.resize((360 * SS, 360 * SS), Image.LANCZOS))
d = ImageDraw.Draw(fg)
size = 92
while True:   # largest size where "Ante Mortem." fits between x=470 and a 60px right margin
    serif = ImageFont.truetype("/usr/share/fonts/truetype/google-fonts/Lora-Variable.ttf", size * SS)
    if ImageDraw.Draw(fg).textlength("Ante Mortem.", font=serif) <= (W - 470 - 60) * SS: break
    size -= 2
mono = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 21 * SS)
d.text((470 * SS, 176 * SS), "Ante Mortem", font=serif, fill=FG)
tw = d.textlength("Ante Mortem", font=serif)
d.text((470 * SS + tw, 176 * SS), ".", font=serif, fill=EMBER)
d.text((474 * SS, 300 * SS), "HAVE THE FINAL WORD", font=mono, fill=(154, 160, 171, 255))
fg.resize((W, H), Image.LANCZOS).convert("RGB").save(ROOT + "deploy/store/feature-graphic.png")

for f in ["app/assets/icon.png", "app/assets/adaptive-icon.png", "app/assets/monochrome-icon.png", "app/assets/splash-icon.png", "deploy/store/play-icon-512.png", "deploy/store/feature-graphic.png"]:
    im = Image.open(ROOT + f); print(f"{f:32} {im.size} {im.mode}")
