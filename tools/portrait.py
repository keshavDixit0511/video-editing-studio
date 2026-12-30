"""Shared portrait decoding, subject tracking and output naming."""

import subprocess as sp
import warnings

import cv2 as c
import numpy as np
from scipy.ndimage import gaussian_filter1d


def decode(path, start, fps=24, samples=123, max_side=1280):
    # FFmpeg applies phone rotation and samples variable-rate input on a fixed grid.
    capture = c.VideoCapture(str(path))
    ok, im = capture.read()
    capture.release()
    if not ok:
        raise ValueError("Cannot read input video")
    h, w = im.shape[:2]
    scale = min(1, max_side / max(w, h))
    w, h = round(w * scale), round(h * scale)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-ss",
        str(start),
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-vf",
        f"fps={fps},scale={w}:{h}",
        "-frames:v",
        str(samples),
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    frames = []
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        while block := proc.stdout.read(h * w * 3):
            frames.append(np.frombuffer(block, np.uint8).reshape(h, w, 3))
        if proc.wait():
            raise ValueError("Video decode failed")
    if len(frames) < 2:
        raise ValueError("Choose a start time with at least two frames remaining")
    return frames


def landmarks(frames, model):
    h, w = frames[0].shape[:2]
    scale = min(1, 848 / max(w, h))
    sw, sh = round(w * scale), round(h * scale)
    pw, ph = (-sw) % 32, (-sh) % 32
    points = np.full((len(frames), 3), np.nan)
    if not model.is_file():
        warnings.warn(
            "Install YuNet with bash tools/setup-vision.sh for face tracking."
        )
        return points
    net = c.FaceDetectorYN.create(str(model), "", (sw + pw, sh + ph), 0.55)
    previous = None
    for i, im in enumerate(frames):
        small = c.resize(im, (sw, sh), interpolation=c.INTER_AREA)
        boxes = net.detect(c.copyMakeBorder(small, 0, ph, 0, pw, c.BORDER_REPLICATE))[1]
        if boxes is None or not len(boxes):
            continue
        # Prefer the largest portrait, then favour continuity through a second face.
        centers = boxes[:, :2] + boxes[:, 2:4] / 2
        score = boxes[:, 2] * boxes[:, 3]
        if previous is not None:
            score = score / (
                1
                + (
                    np.linalg.norm(centers - previous, axis=1)
                    / max(1, boxes[:, 3].max())
                )
                ** 2
            )
        choice = score.argmax()
        previous = centers[choice]
        box = boxes[choice]
        fh = box[3]
        eyes = (box[4:6] + box[6:8]) / 2
        mouth = (box[10:12] + box[12:14]) / 2
        pos = 0.7 * eyes + 0.3 * (mouth - [0, 0.367 * fh])
        points[i] = [*pos, fh]
    return points / scale


def track(points, w, h):
    valid = np.flatnonzero(np.isfinite(points).all(axis=1))
    if not len(valid):
        warnings.warn("No face detected. Using centered framing.")
        return np.tile([w / 2, h / 2], (len(points), 1)), None
    xy = np.column_stack(
        [
            np.interp(np.arange(len(points)), valid, col[valid])
            for col in points[:, :2].T
        ]
    )
    base = gaussian_filter1d(xy, 0.88, axis=0)
    return 0.79 * base + 0.21 * gaussian_filter1d(base, 4.1, axis=0), float(
        np.median(points[valid, 2])
    ) / 191


def has_audio(path):
    return bool(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(path),
            ]
        ).strip()
    )


def destinations(out, aspect, preview, profiles):
    suffixes = {".jpg", ".png"} if preview is not None else {".mp4"}
    if out.suffix.lower() not in suffixes:
        raise ValueError("Expected " + "/".join(sorted(suffixes)) + " output")
    if aspect == "both":
        return {
            key: out.with_name(out.stem + "-" + key.replace(":", "x") + out.suffix)
            for key in profiles
        }
    return {aspect: out}
