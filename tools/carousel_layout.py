"""Choose a single steady row clear of detected subjects and text."""

import shutil
import warnings
import cv2 as cv
import numpy as np
from vision import ocr


def place(bands, preferred):
    # 205 covers rotating card corners, vertical offset and shadow.
    centers = np.arange(241, 1691)
    space = np.minimum(centers, 1920 - centers)
    for top, bottom in bands:
        space = np.minimum(space, np.maximum(top - centers, centers - bottom))
    for scale in (1, 0.9, 0.8, 0.7, 0.6):
        valid = centers[space >= int(205 * scale) + 20]
        if len(valid):
            return int(valid[np.argmin(abs(valid - preferred))]), scale
    return preferred, 0


class Detector:
    def __init__(self, root):
        path = root / ".runtime/yunet.onnx"
        self.net = None
        if path.exists():
            self.net = cv.FaceDetectorYN.create(str(path), "", (540, 960), 0.7)
        else:
            warnings.warn(
                "Using frontal Haar fallback. Install YuNet for angled faces."
            )
            self.haar = cv.CascadeClassifier(
                cv.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
        self.ocr = bool(shutil.which("tesseract"))
        if not self.ocr:
            warnings.warn(
                "Install Tesseract to protect captions baked into the source."
            )

    def scan(self, b, i):
        small = cv.resize(b, (540, 960), interpolation=cv.INTER_AREA)
        if self.net is not None:
            faces = self.net.detect(small)[1]
            boxes = [] if faces is None else faces[:, :4]
        else:
            boxes = self.haar.detectMultiScale(
                cv.cvtColor(small, cv.COLOR_BGR2GRAY), 1.1, 6, minSize=(28, 28)
            )
        bands = [(int(2 * y - h * 0.4), int(2 * y + 2.4 * h)) for x, y, w, h in boxes]
        words = []
        if self.ocr and i % 6 == 0:
            words = [
                (2 * y, 2 * (y + h))
                for _, x, y, w, h, conf, _ in ocr(small)
                if conf >= 70 and w >= h
            ]
        return bands, words


def analyze(source, cfg, shot, root):
    detector = Detector(root)
    v = cv.VideoCapture(source)
    fps = v.get(cv.CAP_PROP_FPS)
    first = int(cfg["start"] * 24) + 1
    v.set(1, round(first * fps / 24))
    faces = []
    titles = []
    words = []
    prev = round(first * fps / 24) - 1
    for i in range(first, int(np.ceil(cfg["end"] * 24))):
        target = round(i * fps / 24)
        while prev < target:
            if not v.grab():
                raise ValueError("Video ended during placement scan")
            prev += 1
        ok, b = v.retrieve()
        if not ok:
            raise ValueError("Cannot read placement frame")
        b = shot(cv.resize(b, (1080, 1920)), {"i": i, "bounds": titles})
        found, text = detector.scan(b, i - first)
        faces.extend(found)
        words.extend(text)
    v.release()
    y, scale = place(set(faces + titles + words), cfg["center_y"])
    print(
        f"Carousel: {len(faces)} face detections, {len(titles)} caption layers, {len(words)} OCR hits, y={y}, scale={scale}",
        flush=True,
    )
    if not scale:
        warnings.warn(
            "No clear row across the interval. Carousel hidden. Shorten the interval or use manual placement."
        )
    return y, scale
