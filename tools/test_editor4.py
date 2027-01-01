"""Optional Chromium smoke test. Give it a short Studio 4 project."""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def check(project, browser_path):
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        target = Path(tmp) / "edit.json"
        shutil.copyfile(project, target)
        cmd = [
            sys.executable,
            str(Path(__file__).with_name("studio4.py")),
            "edit",
            str(target),
        ]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
            try:
                url = proc.stdout.readline().strip()
                if not url.startswith("http://127.0.0.1:"):
                    raise RuntimeError("Editor did not start")
                browser = playwright.chromium.launch(
                    executable_path=browser_path, headless=True
                )
                page = browser.new_page(viewport={"width": 1340, "height": 870})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                page.wait_for_function(
                    'document.getElementById("still").naturalWidth>0'
                )
                page.locator("#text").fill("Slow down")
                page.locator("#font").select_option("Poppins-SemiBold")
                page.locator("#type").select_option("orbit3d")
                page.locator("#next").click()
                page.locator("#grade").press("ArrowLeft")
                page.locator("#transition").select_option("blur")
                page.locator("#save").click()
                page.wait_for_function(
                    "document.getElementById('status').textContent==='Saved'"
                )
                saved = json.loads(target.read_text())
                assert saved["titles"][0]["text"] == "Slow down"
                assert saved["titles"][0]["font"] == "Poppins-SemiBold"
                assert saved["shots"][0]["transition"] == "blur"
                page.locator("#seek").press("ArrowRight")
                page.locator("#shots button").last.click()
                page.locator("#preview").click()
                page.wait_for_function(
                    'document.querySelector("video").currentTime>0', timeout=180000
                )
                page.locator("#review").click()
                page.wait_for_function(
                    "document.getElementById('meter').textContent.includes('Review score')",
                    timeout=180000,
                )
                assert not errors, errors
                print("Edit, save, seek, playback and review passed")
                browser.close()
            finally:
                proc.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--browser", default=shutil.which("chromium"))
    args = parser.parse_args()
    check(args.project, args.browser)
