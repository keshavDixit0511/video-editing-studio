"""Reference evidence, acoustic events and optional user-supplied subtitles."""

import json
import os
import re
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.signal import find_peaks
from studio3 import load, template
from v3.scan import ROOT, digest, probe, save


def norm(x):
    return np.clip(x / max(np.percentile(x, 95), 1e-6), 0, 1)


def rhythm(x):
    # 50 Hz spectral flux with a separate low-end envelope for downbeat changes.
    if len(x) < 1600 or np.max(abs(x)) < 0.0001:
        return {"bpm": 0, "beats": [], "peaks": [], "drops": [], "energy": []}
    windows = np.lib.stride_tricks.sliding_window_view(x, 640)[::160]
    spectrum = abs(np.fft.rfft(windows * np.hanning(640), axis=1))
    flux = np.maximum(0, np.diff(np.log1p(spectrum), axis=0, prepend=spectrum[:1])).sum(
        axis=1
    )
    flux = norm(np.maximum(0, flux - median_filter(flux, 11)))
    onset = find_peaks(flux, prominence=0.19, distance=6)[0]
    beats = []
    bpm = 0
    if len(onset) >= 3:
        lag = max(
            range(15, 45),
            key=lambda i: np.dot(flux[:-i], flux[i:]) * (1 - 0.09 * abs(i - 26) / 26),
        )
        bpm = round(3000 / lag, 1)
        phase = max(range(lag), key=lambda i: flux[i::lag].sum())
        for i in range(phase, len(flux), lag):
            j = min(onset, key=lambda a: abs(a - i))
            beats.append(round((j if abs(j - i) < lag * 0.23 else i) / 50 + 0.04, 3))
    bass = norm(gaussian_filter1d(spectrum[:, 2:13].sum(1), 4))
    energy = norm(gaussian_filter1d(np.sqrt((spectrum**2).mean(1)), 9))
    rise = 0.6 * bass + 0.4 * energy
    change = rise - np.pad(rise, (30, 0), mode="edge")[: len(rise)]
    drops = find_peaks(change, prominence=0.23, height=0.16, distance=70)[0]
    peaks = find_peaks(energy, distance=55, prominence=0.09)[0]
    return {
        "bpm": bpm,
        "beats": beats,
        "peaks": (peaks / 50 + 0.04).round(3).tolist(),
        "drops": (drops / 50 + 0.04).round(3).tolist(),
        "energy": energy[::5].round(3).tolist(),
    }


def music(path):
    if not path or not any(s["codec_type"] == "audio" for s in probe(path)):
        return rhythm(np.zeros(1))
    pcm = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ]
    )
    return rhythm(np.frombuffer(pcm, "f"))


def lyrics(path):
    def seconds(s):
        h, m, t = s.replace(",", ".").split(":")
        return 3600 * int(h) + 60 * int(m) + float(t)

    cues = []
    for block in re.split(
        r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip()
    ):
        lines = block.splitlines()
        if lines[0].isdigit():
            lines = lines[1:]
        a, b = map(seconds, lines[0].split(" --> "))
        text = " ".join(lines[1:]).strip()
        if a < 0 or not a < b or not text:
            raise ValueError("Invalid SRT cue")
        cues.append([a, b, text])
    return cues


def transcribe(path):
    model = os.environ.get("WHISPER_MODEL")
    if not model or not Path(model).is_file():
        raise ValueError("Set WHISPER_MODEL to a local whisper.cpp model")
    with TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vn",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(wav),
            ],
            check=True,
        )
        sp.run(
            [
                "whisper-cli",
                "-m",
                model,
                "-l",
                "auto",
                "-f",
                str(wav),
                "-osrt",
                "-of",
                str(wav),
            ],
            check=True,
        )
        return lyrics(str(wav) + ".srt")


def palette(b):
    return np.percentile(
        cv.cvtColor(b, cv.COLOR_BGR2LAB).reshape(-1, 3), [5, 25, 50, 75, 95], axis=0
    ).round(2)


def extract(path):
    if not Path(path).exists() and str(path) in (
        "street-letter",
        "silver-echo",
        "street-type",
        "amber-burn",
        "lunar-pair",
        "velvet-close",
    ):
        path = ROOT / "templates/v4/styles" / (str(path) + ".json")
    if Path(path).suffix == ".json":
        style = json.loads(Path(path).read_text())
        if style.get("schema") != "studio-style/4":
            raise ValueError("Expected a Studio 4 style")
        return style
    cache = ROOT / "work/v4/styles" / (digest(path) + "-2.json")
    if cache.exists():
        return json.loads(cache.read_text())
    d = load(path)
    style = template(d)
    style["schema"] = "studio-style/4"
    style["music"] = music(path)
    v = cv.VideoCapture(d["path"])
    measures = []
    colors = []
    prev = None
    try:
        for i in range(d["frames"]):
            ok, b = v.read()
            if not ok:
                raise ValueError("Reference frame missing")
            small = cv.resize(b, (96, 96), interpolation=cv.INTER_AREA)
            gray = cv.cvtColor(small, cv.COLOR_BGR2GRAY).astype("f")
            dx, dy = [abs(np.diff(gray, axis=ax)).mean() for ax in (1, 0)]
            measures.append(
                [0 if prev is None else abs(gray - prev).mean(), dx, dy, gray.mean()]
            )
            colors.append(palette(small))
            prev = gray
    finally:
        v.release()
    delta, gx, gy, light = np.array(measures).T
    # Directional blur is a drop in edge response relative to local detail.
    loss = np.stack(
        [
            np.clip(1 - g / np.maximum(1, median_filter(g, 25)), 0, 0.92)
            for g in (gx, gy)
        ],
        axis=1,
    )
    strength = loss.max(1)
    strength[strength < 0.22] = 0
    pulse = np.clip((light - median_filter(light, 15)) / 115, 0, 0.7)
    pulse[pulse < 0.25] = 0
    camera = np.array(d["camera"])
    vel = np.linalg.norm(camera[:, :2], axis=1) + abs(1 - camera[:, 2])
    motion = 0.55 * norm(delta) + 0.45 * norm(vel * (camera[:, 4] > 0.45))
    speed = np.clip(
        (0.18 + gaussian_filter1d(motion, 2)) / (0.18 + median_filter(motion, 41)),
        0.32,
        2.4,
    )
    # Preserve every frame, including rapid push-ins and direction changes between OCR samples.
    state = np.zeros(4)
    evidence = []
    cuts = {e["frame"] for e in d["events"]}
    for i, (x, y, z, r, c) in enumerate(camera):
        if i in cuts:
            state[:] = 0
        elif c > 0.4 and 0.84 < z < 1.18:
            state = np.clip(
                state * 0.955 + [x, y, z - 1, r],
                [-0.11, -0.11, -0.1, -8],
                [0.11, 0.11, 0.2, 8],
            )
        evidence.append(
            [
                *state,
                speed[i],
                strength[i],
                int(loss[i, 1] > loss[i, 0]),
                pulse[i],
                motion[i],
                c,
            ]
        )
    style["evidence"] = np.round(evidence, 5).tolist()
    style["colors"] = np.round(
        gaussian_filter1d(np.array(colors), 1.25, axis=0), 2
    ).tolist()
    style.pop("camera")
    save(cache, style)
    return style
