"""Assemble an offline single file from two published datasets and synthetic fixtures."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from jobhunter.__main__ import snapshot


def render():
    web = ROOT/'web'
    packet = {key:json.loads((ROOT/'data'/name).read_text(encoding='utf-8'))
              for key,name in [('flow','flow.json'),('directory','shanghai.json')]}
    packet['example'] = snapshot(ROOT/'examples')
    page = (web/'index.html').read_text(encoding='utf-8')
    payload = json.dumps(packet,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    assets = {'/* CSS */':(web/'style.css').read_text(encoding='utf-8'),
              '/* JS */':'\n'.join((web/f).read_text(encoding='utf-8') for f in ['flow.js','pages.js']),
              '__PACKET__':payload}
    for marker,value in assets.items():
        if page.count(marker)!=1:
            raise ValueError('Template marker missing or duplicated')
        page=page.replace(marker,value)
    return page


if __name__=='__main__':
    (ROOT/'docs/index.html').write_bytes(render().encode('utf-8'))
