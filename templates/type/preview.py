"""Write six titles per page as 1350x540 RGB frames at 24 fps."""
import sys
from PIL import Image, ImageDraw
from render import frame, STYLES

sheet = Image.open("gallery.png").convert("RGB")
items = list(STYLES.items())
for start in range(0, len(items), 6):
    top = (start // 3) * 270
    page = sheet.crop((0, top, 1350, top + 540))
    for n in range(72):
        for i, (name, values) in enumerate(items[start:start+6]):
            x, y = 4 + 450*(i%3), 50 + 270*(i//3)
            color = values[4] if name != "cutout" else "#152b34"
            ImageDraw.Draw(page).rectangle((x,y,x+441,y+195),fill=color)
            art = frame({"style":name}, n/72).resize((442,196),Image.Resampling.LANCZOS)
            page.paste(art,(x,y),art)
        sys.stdout.buffer.write(page.tobytes())
