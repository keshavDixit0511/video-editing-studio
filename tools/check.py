"""Check the installed skill inventory, music streams and test exports."""
import json
from pathlib import Path
import subprocess
from PIL import Image
import yaml

root = Path(__file__).resolve().parents[1]
skills = root / 'skills'
files = list(skills.glob('*/SKILL.md'))
assert len(files) == 27, 'Run setup.sh to install all 27 skills'
for path in files:
    metadata = yaml.safe_load(path.read_text().split('---',2)[1])
    assert metadata['name'] and metadata['description'], path
assets = skills/'short-editing/assets'
tracks = json.loads((assets/'music/tracks.json').read_text())
assert len({t['id'] for t in tracks}) == 16
for track in tracks:
    path = assets/'music'/(track['id']+'.mp3')
    seconds = subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',path])
    assert abs(float(seconds)-track['dur']) < .25, path
icons = list((assets/'icons').glob('*.png'))
assert len(icons)==337
for icon in icons:
    assert icon.read_bytes()==(assets/'icons/glyph'/icon.name).read_bytes()
    Image.open(icon).verify()
for path in (root/'examples').glob('*.*'):
    if path.suffix in ('.mp4','.webm'):
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',path,'-f','null','-'],check=True)
print('27 skills, 16 tracks, 337 icon pairs and example decodes passed')
