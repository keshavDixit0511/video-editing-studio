"""Generate the public catalog only from procedural scenery."""

import subprocess as sp

from creative import CAT, DIR, cv, np
from PIL import Image, ImageDraw, ImageFont
from render import FONTS
from test_creative import fixture, sample


def build():
    frames = fixture(None)
    # A simple foreground figure gives the person presets a target.
    for i, f in enumerate(frames):
        x = 80 + int(13 * np.sin(i / 12))
        cv.circle(f, (x, 119), 14, (29, 23, 25), -1)
        cv.ellipse(f, (x, 162), (23, 34), 0, 0, 360, (38, 34, 38), -1)
        for sign in [-1, 1]:
            cv.line(f, (x + sign * 17, 145), (x + sign * 32, 191), (32, 31, 30), 10)
            cv.line(f, (x + sign * 8, 186), (x + sign * 13, 244), (25, 26, 23), 15)
    font = ImageFont.truetype(str(FONTS / "Poppins-SemiBold.ttf"), 20)
    label = ImageFont.truetype(str(FONTS / "GeistMono.ttf"), 15)
    path = DIR / "preview.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1200x810",
        "-r",
        "8",
        "-i",
        "-",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as p:
        start = 0
        index = []
        for cat, rows in CAT.items():
            print(cat, flush=True)
            index.append(
                f"| {cat} | {len(rows)} | {start // 60}:{start % 60:02d} | "
                + ", ".join(rows)
                + " |"
            )
            for off in range(0, len(rows), 12):
                start += 2
                base = Image.new("RGB", (1200, 810), "#10161c")
                d = ImageDraw.Draw(base)
                d.text(
                    (16, 12),
                    "STUDIO   /   02      +      " + cat.upper(),
                    font=font,
                    fill="#b5f369",
                )
                d.text(
                    (1010, 15),
                    f"{off + 1:02} – {min(off + 12, len(rows)):02}    /    {len(rows)}",
                    font=label,
                    fill="white",
                )
                for i, k in enumerate(list(rows)[off : off + 12]):
                    d.text(
                        (14 + 198 * (i % 6), 376 + 378 * (i // 6)),
                        k,
                        font=label,
                        fill="#f8f4ec",
                    )
                for n in range(16):
                    page = base.copy()
                    for i, k in enumerate(list(rows)[off : off + 12]):
                        f = sample(frames, cat, k, (n + 0.25) / 16)
                        page.paste(
                            Image.fromarray(f[:, :, ::-1]),
                            (14 + 198 * (i % 6), 48 + 378 * (i // 6)),
                        )
                    if n == (4 if cat == "edit" else 7) and off == 0:
                        page.save(DIR / (cat + ".jpg"), quality=91)
                    p.stdin.write(page.tobytes())
    if p.returncode:
        raise RuntimeError("encoding failed")
    (DIR / "INDEX.md").write_text(
        "# Preset directory\n\n[Motion preview](preview.mp4)\n\n| Category | Count | Start | Identifiers |\n|---|---|---|---|\n"
        + "\n".join(index)
        + "\n"
    )


if __name__ == "__main__":
    build()
