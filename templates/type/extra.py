"""Additional title treatments. Coordinates use the studio 1080x480 title area."""
import math
from PIL import Image, ImageDraw, ImageOps

def animate(style, args, t, label, center):
    text, kicker, font, small, fg, accent, ink = args
    im = Image.new("RGBA", (1080,480))
    d = ImageDraw.Draw(im)
    p = 1 - (1-min(1,t*3))**3
    dx = round(240*(1-p))
    title = label(text,font,158,790,fg)
    sub = label(kicker,small,46,610,accent)
    if style == "terminal":
        d.rounded_rectangle((100,75,980,405),23,ink,accent,4)
        for x in (145,177,209):
            d.ellipse((x,106,x+15,121),accent)
        im.alpha_composite(sub,(142,155))
        width = round(title.width*min(1,t*2.8))
        im.alpha_composite(title.crop((0,0,width,title.height)),(142,232))
        if t < .55 or t > .73:
            d.rectangle((148+width,236,159+width,357),accent)
    elif style == "split":
        h = title.height//2
        center(im,title.crop((0,0,title.width,h)),540-dx,218-h/2)
        center(im,title.crop((0,h,title.width,title.height)),540+dx,223+h/2)
        d.line((120,220,960,220),accent,3)
        center(im,sub,540,375)
    elif style == "vinyl":
        for r in range(158,50,-11):
            d.circle((249,239),r,outline=accent,width=2)
        d.circle((249,239),61,accent)
        d.circle((249,239),11,ink)
        a = math.tau*t
        d.circle((249+39*math.cos(a),239+39*math.sin(a)),8,fg)
        center(im,ImageOps.contain(title,(520,140)),700,212+dx//3)
        center(im,ImageOps.contain(sub,(500,45)),700,321)
    elif style == "stamp":
        for inset in (0,17):
            d.rounded_rectangle((110+inset,89+inset,970-inset,391-inset),20,outline=fg,width=7)
        center(im,title,540,197)
        center(im,sub,540,316)
        im = im.rotate(7-16*(1-p),Image.Resampling.BICUBIC)
    elif style == "wave":
        for x in range(0,title.width,4):
            y = 200+31*math.sin(6.28*x/title.width-6.28*t)
            center(im,title.crop((x,0,x+4,title.height)),542-title.width//2+x,y)
        center(im,sub,540,354)
    elif style == "prism":
        for side in (-1,1):
            ghost = Image.new("RGBA",title.size,accent if side<0 else '#ff397d')
            ghost.putalpha(title.getchannel('A'))
            center(im,ghost,540+side*(12+dx),209+side*7)
        center(im,title,540,209)
        center(im,sub,540,355)
    elif style == "marquee":
        d.rounded_rectangle((81,74,999,406),46,ink,accent,6)
        for i in range(19):
            for y in (106,374):
                d.circle((144+i*44,y),9,fg if (i+int(t*12))%4==0 else accent)
        center(im,title,540,211+dx//4)
        center(im,sub,540,318)
    elif style == "locator":
        x = 111+dx
        d.line((x,92,x,380),accent,12)
        im.alpha_composite(sub,(x+36,113))
        im.alpha_composite(title,(x+29,205))
        d.line((x+34,369,x+34+round(760*p),369),fg,3)
    elif style == "sunset":
        for y in range(-155,156,18):
            r = int(math.sqrt(156**2-y*y))
            d.line((540-r,213+y+dx//3,540+r,213+y+dx//3),accent,14)
        center(im,label(text,font,190,835,fg,ink,5),540,240)
        center(im,sub,540,405)
    elif style == "focus":
        for x,s in [(91+dx//2,1),(989-dx//2,-1)]:
            for y,v in [(76,1),(404,-1)]:
                d.line([(x+s*70,y),(x,y),(x,y+v*70)],fg,7)
        center(im,title,540,214)
        center(im,sub,540,345)
        d.circle((540-sub.width/2-29,345),12,accent)
    elif style == "subway":
        d.rounded_rectangle((85,94,995,385),24,ink,fg,4)
        d.line((90,303,990,303),accent,10)
        for x in range(155,940,128):
            d.circle((x,303),14,fg)
        d.circle((155+768*t,303),20,ink,fg,6)
        center(im,ImageOps.contain(title,(785,134)),540,197)
        center(im,sub,540,349)
    elif style == "flip":
        h = max(1,round(title.height*p))
        center(im,title.resize((title.width,h)),540,215)
        d.line((100,215,980,215),ink,6)
        for x in (106,965):
            d.rounded_rectangle((x,192,x+12,238),5,accent)
        center(im,sub,540,348)
    elif style == "marker":
        for y in (182,237,292):
            d.line((110,y,110+int(855*p),y-27),accent,66)
        center(im,title,540,226)
        center(im,label(kicker,small,54,690,fg),540,372)
        im = im.rotate(3,Image.Resampling.BICUBIC)
    elif style == "pulse":
        for x in range(130,960,16):
            h = int(10+36*abs(math.sin(x*.03+t*10)*math.cos(x*.013-t*5)))
            d.line((x,102-h,x,102+h),accent,8)
        center(im,title,540,245+dx//4)
        center(im,sub,540,377)
    elif style == "chat":
        d.rounded_rectangle((93,73,987,352),76,accent)
        d.polygon([(152,330),(120,406),(269,330)],accent)
        center(im,title,540,214)
        center(im,label(kicker,small,45,610,accent),615,397)
        im = im.rotate(-dx/25,Image.Resampling.BICUBIC)
    else:
        raise ValueError(style)
    im.putalpha(im.getchannel('A').point(lambda v:v*min(1,t*6,(1-t)*7)))
    return im
