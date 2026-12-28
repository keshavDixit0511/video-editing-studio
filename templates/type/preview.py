"""Write a silent animation of the nine presets to stdout as raw RGB."""
import sys
from PIL import Image, ImageDraw
from render import frame, STYLES

sheet = Image.open("gallery.png").convert("RGB")
for n in range(72):
    for i, (name, values) in enumerate(STYLES.items()):
        x, y = 4 + 450*(i%3), 50 + 270*(i//3)
        color = values[4] if name != "cutout" else "#152b34"
        ImageDraw.Draw(sheet).rectangle((x,y,x+441,y+195),fill=color)
        art = frame({"style":name}, n/72).resize((442,196),Image.Resampling.LANCZOS)
        sheet.paste(art,(x,y),art)
    sys.stdout.buffer.write(sheet.tobytes())
