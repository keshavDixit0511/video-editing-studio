"""Loopback-only editor. The browser may edit the open timeline, never file paths."""

import json
import math
import re
import secrets
import subprocess
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cv2 as cv
from v3.scan import ROOT, save
from vision import FONTS

from .director import memory, validate
from .render import Compositor, render
from .review import refine

PAGE = ROOT / "templates/v4/editor.html"
FIELDS = {
    "shots": ("start", "end", "source", "inFrame", "length", "transition", "overlap"),
    "titles": ("start", "end", "text", "y", "size", "color", "font"),
    "settings": ("grade", "motion", "depth", "behind", "type", "light"),
}


def public(p):
    return {
        "frames": p["frames"],
        "mode": p["settings"]["mode"],
        "fonts": sorted(
            {f.stem for f in FONTS.glob("*.ttf")} | {t["font"] for t in p["titles"]}
        ),
        "assets": [
            {"name": Path(a["path"]).name, "frames": a["frames"]} for a in p["assets"]
        ],
        "shots": p["shots"],
        "titles": p["titles"],
        "settings": p["settings"],
        "music": p["music"],
    }


def edited(p, body):
    q = deepcopy(p)
    for section, keys in FIELDS.items():
        before, after = q[section], body[section]
        if section == "settings":
            before, after = [before], [after]
        if len(before) != len(after):
            raise ValueError("Reopen the timeline")
        for src, row in zip(before, after):
            for key in keys:
                value = row[key]
                if (
                    key in ("start", "end", "source", "inFrame", "length", "overlap")
                    and type(value) != int
                ):
                    raise ValueError("Use whole frames")
                if (
                    key == "font"
                    and value != src[key]
                    and value not in {f.stem for f in FONTS.glob("*.ttf")}
                ):
                    raise ValueError("Unknown font")
                if key == "color" and not re.fullmatch("#[0-9a-fA-F]{6}", value):
                    raise ValueError("Invalid colour")
                if key == "behind" and type(value) != bool:
                    raise ValueError("Invalid layer")
                if key in ("text", "type", "transition") and not isinstance(value, str):
                    raise ValueError("Invalid string")
                if key in (
                    "grade",
                    "motion",
                    "depth",
                    "light",
                    "size",
                    "y",
                ) and not math.isfinite(value):
                    raise ValueError("Invalid number")
                if key == "y" and value != src[key]:
                    src["keys"] = []
                src[key] = value
    return validate(q)


def serve(file, port):
    path = Path(file).resolve()
    p = validate(json.loads(path.read_text()))
    if not p["titles"]:
        p["titles"] = [
            {
                "start": 0,
                "end": p["frames"],
                "text": "",
                "x": 0.5,
                "y": 0.72,
                "size": 0.10,
                "color": "#fff9ec",
                "font": "InstrumentSerif-Regular",
                "keys": [],
            }
        ]
    token = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, kind="application/json", code=200):
            if kind == "application/json":
                data = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == token:
                return self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == token + "data":
                return self.reply(public(p))
            if self.path == token + "preview.mp4" and self.server.preview:
                return self.reply(self.server.preview.read_bytes(), "video/mp4")
            self.send_error(404)

        def do_POST(self):
            nonlocal p
            if (
                not self.path.startswith(token)
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.send_error(403)
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 1 <= n <= 2_000_000:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(n))
                q = edited(p, data["project"])
                action = self.path[len(token) :]
                if action == "frame":
                    comp = Compositor(q, 360)
                    try:
                        im = comp.frame(int(data["frame"]))
                        return self.reply(
                            cv.imencode(".jpg", im, [cv.IMWRITE_JPEG_QUALITY, 90])[
                                1
                            ].tobytes(),
                            "image/jpeg",
                        )
                    finally:
                        comp.close()
                if action == "save":
                    save(path, q)
                    p = q
                    return self.reply({"message": "Saved"})
                if action == "vote":
                    memory((q["settings"], data["rating"]))
                    return self.reply({"message": "Preference recorded locally"})
                if action == "review":
                    best, report = refine(q)
                    return self.reply(
                        {
                            "message": "Layout improved"
                            if report["accepted"]
                            else "Original retained",
                            "project": public(best),
                            "report": report,
                        }
                    )
                if action in ("preview", "export"):
                    target = path.with_name(
                        path.stem + "-" + action + "-" + secrets.token_hex(4) + ".mp4"
                    )
                    render(q, target, 288 if action == "preview" else None)
                    if action == "preview":
                        self.server.preview = target
                    return self.reply({"message": target.name})
                self.send_error(404)
            except (ConnectionResetError, BrokenPipeError):
                pass
            except (
                KeyError,
                IndexError,
                TypeError,
                ValueError,
                OSError,
                RuntimeError,
                cv.error,
                subprocess.CalledProcessError,
            ) as e:
                self.reply({"error": str(e)}, code=400)

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.preview = None
        print(f"http://127.0.0.1:{server.server_port}{token}", flush=True)
        server.serve_forever()
