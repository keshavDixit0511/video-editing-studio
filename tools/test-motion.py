"""Offline checks for MotionSites and OpenMotion using the studio sample."""
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

root = Path(__file__).resolve().parents[1]
skills = root / "skills"

def run(*args):
    return subprocess.check_output([sys.executable, *args], text=True)

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    data = json.loads(run(skills/"openmotion-recreate/scripts/observe_marks.py",
        root/"examples/short-editing-test.mp4", "--times", "0.5,2,4", "--matte", "white", "--out", path/"analysis"))
    assert len(data["samples"]) == 3 and all(x["status"] == "observed" for x in data["samples"])
    print("OpenMotion measured three frames")
    for name in ("examples/INDEX.md","media/MEDIA.md"):
        assert (skills/"motionsites-web-builder"/name).is_file()
    shutil.copy(skills/"cinematic-scroll-websites/assets/scrub.js", path)
    shutil.copy(skills/"3d-website-builder/assets/stage.js", path)
    for name in ("star","rocket"):
        shutil.copy(skills/f"short-editing/assets/icons/{name}.png", path)
    (path/"index.html").write_text("""<!doctype html><meta name="viewport" content="width=device-width">
<link rel="icon" href="data:,"><title>Studio</title><h1>Launch</h1><canvas></canvas>
<script type="module">
import {createFilm} from './scrub.js';
import {keys} from './stage.js';
const canvas=document.querySelector('canvas');
delete window.VideoDecoder;
const film=createFilm(canvas,{clips:['test.mp4'],stills:['star.png','rocket.png']});
function check(){
 if(!film.draw(0)) return requestAnimationFrame(check);
 const first=canvas.toDataURL();
 if(!film.draw(1)) return requestAnimationFrame(check);
 if(first===canvas.toDataURL() || keys(.5,[[0,0],[1,10]])!==5) throw Error('frame test failed');
 document.title='Passed';
}
check();
</script>""")
    # Exercise the documented still-frame fallback without contacting a CDN.
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,directory=tmp,**kwargs)
        def log_message(self,*args):
            pass
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        raw=run(skills/"motionsites-web-builder/scripts/shoot.py",f"http://127.0.0.1:{server.server_port}/",path/"shots","--wait","0.4")
        server.shutdown()
    report=json.JSONDecoder().raw_decode(raw)[0]
    for screen in ("desktop","mobile"):
        qa=report[screen]
        assert qa["title"]=="Passed" and not any(qa[k] for k in ("consoleErrors","horizontalOverflow","failedRequests","brokenImages")),qa
        print("MotionSites passed",screen,qa["viewport"])
