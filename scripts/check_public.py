"""Guard the Git index against accidental private exports. Never print matched text."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ALLOW = re.compile(
    r"(?:README\.md|\.gitignore|\.github/workflows/checks\.yml|"
    r"docs/(?:\.nojekyll|evaluation\.md|observations\.md|method\.md|index\.html|atlas\.png)|"
    r"data/(?:flow|shanghai|observations)\.json|examples/(?:companies|evidence|jobs)\.csv|"
    r"(?:jobhunter|scripts|tests)/[a-z_0-9]+\.py|web/(?:index\.html|flow\.js|pages\.js|style\.css))"
)
CHECKS = {
    'machine path':r'/(?:Users|home)/[^/\s]+/|[A-Za-z]:\\Users\\',
    'credential':r'gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{32,}|sk-[\w-]{24,}|-----BEGIN [A-Z ]*PRIVATE KEY-----',
    'private URL':r'https?://[^\s"<>]*[?&](?:token|email|access_token|signature|auth|password|key)=',
    'phone':r'(?<![0-9A-Z])1[3-9][0-9]{9}(?![0-9A-Z])',
    'contact':r'[\w.\-+]+@(?!(?:example\.(?:net|com|org)|[\w.-]+\.example)\b)[\w.-]+\.[a-z]{2,}',
}


def check():
    def git(*args):
        return subprocess.check_output(['git',*args],cwd=ROOT)
    paths = [item.decode() for item in git('ls-files','-z').split(b'\0') if item]
    if not paths:
        raise ValueError('No staged files')
    denied=[s.casefold() for s in os.getenv('ATLAS_PRIVATE_TERMS','').split('|') if s]
    errors = []
    for name in paths:
        if not ALLOW.fullmatch(name) or (ROOT/name).is_symlink():
            errors.append('Unexpected file or link in the index')
            continue
        raw = git('show',':'+name)
        if name=='docs/atlas.png':
            if not raw.startswith(b'\x89PNG\r\n\x1a\n') or any(k in raw for k in (b'eXIf',b'tEXt',b'iTXt')):
                errors.append('Inspect screenshot and metadata')
            continue
        content=raw.decode('utf-8')
        if name.endswith('.json'):
            json.loads(content)
        for label,pattern in CHECKS.items():
            if re.search(pattern,content,re.I):
                errors.append(name+': '+label)
        if any(s in content.casefold() for s in denied):
            errors.append(name+': private term')
    if errors:
        raise ValueError('\n'.join(errors))
    print('Checked',len(paths),'indexed files. Manual content and screenshot review still required.')


if __name__=='__main__':
    try:
        check()
    except ValueError as exc:
        sys.exit(str(exc))
