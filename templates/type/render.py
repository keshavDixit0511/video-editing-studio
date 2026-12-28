"""Render studio title presets. See README.md for cue format."""
import argparse
import json
import math
import subprocess
from pathlib import Path
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

HERE = Path(__file__).resolve().parent
FONTS = HERE.parents[1] / "skills/short-editing/engine/fonts"
STYLES = json.loads((HERE / "styles.json").read_text())
SIZE = (1080, 480)


def blank():
    return Image.new("RGBA", SIZE)


def label(text, name, size, width, color, edge=None, stroke=0):
    font = ImageFont.truetype(str(FONTS / (name + ".ttf")), size)
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    im = Image.new("RGBA", (right-left+8, bottom-top+8))
    ImageDraw.Draw(im).text((4-left, 4-top), text, font=font, fill=color,
                            stroke_width=stroke, stroke_fill=edge)
    return ImageOps.contain(im, (width, im.height), Image.Resampling.LANCZOS)


def center(dst, im, x, y):
    dst.alpha_composite(im, (round(x-im.width/2), round(y-im.height/2)))


@lru_cache(maxsize=16)
def layers(style, text, kicker, font, small, fg, accent, ink):
    base, front = blank(), blank()
    draw = ImageDraw.Draw(base)
    outline = 12 if style == "bubble" else 0
    title = label(text, font, 185, 825, fg, ink, outline)
    sub = label(kicker, small, 49, 680, accent)
    w, h = title.size
    if style == "ticket":
        draw.rounded_rectangle((107,70,973,410),20,accent)
        for i in range(130,940,30):
            draw.line((i,197,i+15,197),ink,4)
        sub = label(kicker, small, 50, 700, ink)
        title = label(text, font, 126, 780, fg)
    elif style == "cutout":
        draw.polygon([(85,188),(962,149),(987,349),(113,385)],ink)
        draw.polygon([(90,160),(975,180),(964,357),(106,333)],accent)
        title = label(text, font, 145, 820, fg)
    elif style == "neon":
        glow = label(text, font, 185, 825, accent, accent, 6)
        center(base, glow, 540, 276)
        base = base.filter(ImageFilter.GaussianBlur(21))
    elif style == "echo":
        for y in (204, 263):
            center(base, label(text, font, 185, 825, (0,0,0,0), accent, 4), 540, y)
    elif style == "race":
        for y in range(350,396,16):
            draw.polygon([(140,y),(935-(y-350)*9,y),(120,y+10)],accent)
    elif style == "film":
        for x in (122,785):
            draw.line((x,104,x+173,104),accent,3)
    elif style == "editorial":
        draw.line((186,365,894,365),accent,3)
    elif style == "orbit":
        draw.ellipse((93,143,987,409),outline=accent,width=4)
        base = base.rotate(11, Image.Resampling.BICUBIC)
    y = {"ticket":300, "echo":322}.get(style,267)
    if style == "bubble":
        center(front, label(text,font,185,825,ink,ink,outline),550,y+17)
    center(front,title,540,y)
    center(front,sub,540,128 if style=="ticket" else 89)
    if style in ("race","bubble","cutout"):
        base, front = [im.rotate(5, Image.Resampling.BICUBIC) for im in (base,front)]
    if style != "ticket":
        shadow = blank()
        shadow.putalpha(front.getchannel("A").filter(ImageFilter.GaussianBlur(9)))
        shadow.alpha_composite(front,(0,0))
        front = shadow
    return base, front


def frame(cue, t):
    style = cue["style"]
    font, small, fg, accent, ink, text, kicker = STYLES[style]
    if style not in ("editorial","race","bubble","neon","ticket","echo","film","orbit","cutout"):
        from extra import animate
        args = (cue.get("text",text), cue.get("kicker",kicker), cue.get("font",font),
                cue.get("small",small), *cue.get("colors",[fg,accent,ink]))
        return animate(style,args,t,label,center)
    base, front = layers(style, cue.get("text",text), cue.get("kicker",kicker),
                         cue.get("font",font), cue.get("small",small),
                         *cue.get("colors",[fg,accent,ink]))
    out = blank()
    enter = min(1,t*4)
    ease = (1-enter)**3
    if style == "orbit":
        angle = math.tau*t
        x, y = 447*math.cos(angle),133*math.sin(angle)
        x,y = 540+.982*x+.191*y,276-.191*x+.982*y
        base = base.copy()
        ImageDraw.Draw(base).polygon([(x,y-32),(x+9,y-8),(x+29,y),(x+9,y+8),
                                      (x,y+32),(x-9,y+8),(x-29,y),(x-9,y-8)],accent)
    center(out,base,540,240+round(42*ease))
    if style in ("ticket","film","editorial"):
        front = front.crop((0,0,round(1080*(1-ease)),480))
        out.alpha_composite(front)
    elif style in ("bubble","cutout"):
        scale = 1-.48*ease+.065*math.sin(math.pi*enter)
        if scale != 1:
            front = front.resize((round(1080*scale),round(480*scale)),Image.Resampling.BICUBIC)
        center(out,front,540,240)
    else:
        center(out,front,540-360*ease if style=="race" else 540,240+100*ease)
    opacity = min(1,t*12,(1-t)*7)
    out.putalpha(out.getchannel("A").point(lambda v:v*opacity))
    return out


def gallery(path):
    sheet = Image.new("RGB",(1350,270*math.ceil(len(STYLES)/3)),"#101117")
    for i,(name,values) in enumerate(STYLES.items()):
        tile = Image.new("RGB",(442,262),values[4] if name!="cutout" else "#152b34")
        tile.paste(name_img := label("%02d   %s"%(i+1,name.upper()),"GeistMono",16,400,values[2] if name=="marker" else "white"),(18,15),name_img)
        art = frame({"style":name},.42).resize((442,196),Image.Resampling.LANCZOS)
        tile.paste(art,(0,46),art)
        sheet.paste(tile,(4+450*(i%3),4+270*(i//3)))
    sheet.save(path)


def render(video, timeline, output):
    cues = json.loads(Path(timeline).read_text())
    end = 0
    for cue in cues:
        if not end <= cue["start"] < cue["end"] or not .125 <= cue.get("y",.5) <= .875:
            raise ValueError("Use sorted, non-overlapping cues and y between .125 and .875")
        end = cue["end"]
        frame(cue,.5)
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=width,height","-of","json",video]))["streams"][0]
    if info["width"]*16 != info["height"]*9:
        raise ValueError("Use a portrait 9:16 MP4 with upright pixels")
    cmd = ["ffmpeg","-v","error","-n","-i",video,"-f","rawvideo","-pix_fmt","rgba",
           "-s","1080x1920","-r","30","-i","-","-filter_complex",
           "[0:v]scale=1080:1920[bg];[bg][1:v]overlay=eof_action=pass:repeatlast=0[v]",
           "-map","[v]","-map","0:a?","-c:a","copy","-c:v","libx264","-crf","16",
           "-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",output]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for n in range(math.ceil(end*30)):
            t = n/30
            canvas = Image.new("RGBA",(1080,1920))
            for cue in cues:
                if cue["start"] <= t < cue["end"]:
                    art = frame(cue,(t-cue["start"])/(cue["end"]-cue["start"]))
                    center(canvas,art,540,1920*cue.get("y",.5))
                    break
            proc.stdin.write(canvas.tobytes())
    if proc.returncode:
        raise SystemExit(proc.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--gallery")
    group.add_argument("--render", nargs=3, metavar=("INPUT","CUES","OUTPUT"))
    args = parser.parse_args()
    if args.gallery:
        gallery(args.gallery)
    else:
        render(*args.render)
