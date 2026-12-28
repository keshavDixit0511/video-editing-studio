"""Extract the embedded skill at the tested revision without executing its installer."""
import re
import sys
from pathlib import Path
from urllib.request import urlopen

url = "https://raw.githubusercontent.com/vizance/codex-talking-head-video-editor/02b52d2db5ab7235d4460b0e5844bcf397e75328/GUIDE.md"
body = Path(sys.argv[1]).read_text() if len(sys.argv)>1 else urlopen(url,timeout=60).read().decode()
files = re.findall(r'^## `\.agents/skills/talking-head-short-video/([^`\n]+)`\n\n```\w*\n(.*?)^```$',body,re.M|re.S)
if len(files)!=8:
    raise ValueError('Unexpected guide format')
root = Path(__file__).resolve().parents[1]/'skills/talking-head-short-video'
for name,content in files:
    dest = (root/name).resolve()
    if not dest.is_relative_to(root):
        raise ValueError(name)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.read_text()!=content:
        raise FileExistsError(dest)
    dest.write_text(content)
