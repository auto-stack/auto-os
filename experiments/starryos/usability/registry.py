#!/usr/bin/env python3
"""Export the frozen UI's registry inputs. No execution or recompilation of apps."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FREEZE = '9bc0fa22193648f87f1c5117815795b5092bd807114ddc352898bea338f55c16'
ICONS = '8def036742265107c0b010d09aae0a5d9f35ef0b'
SOURCES = {
    'launcher': ('auto-launcher', '', 'launcher'),
    'notes': ('auto-ui', 'examples/ui/015-notes/', 'notes'),
    'counter': ('auto-ui', 'examples/ui/002-counter/', 'calculator'),
    'config': ('auto-os-config', 'auto/', 'config'),
    'term': ('auto-term', 'app/', 'auto-term'),
    'explorer': ('auto-explorer', '', 'file-manager'),
}
SHELL = {'desktop-switch', 'launcher', 'layout-grid', 'layout-stack',
         'notification', 'shutdown', 'widgets-gallery', 'config'}


def source(name, base):
    override = os.getenv(name.upper().replace('-', '_') + '_ROOT')
    if override:
        return Path(override).resolve(strict=True)
    for path in [ROOT.parent / name, base / name]:
        if (path / '.git').exists():
            return path
    raise FileNotFoundError(name)


def read_git(repo, commit, files):
    # Resolve unambiguous Git blobs. Never copy working-tree edits.
    specs = ''.join(f'{commit}:{p}\n' for p in files).encode()
    data = subprocess.check_output(['git', '-C', repo, 'cat-file', '--batch'], input=specs)
    for name in files:
        header, data = data.split(b'\n', 1)
        if b' blob ' not in header:
            raise ValueError(f'{repo}@{commit}: {name} absent')
        size = int(header.split()[-1])
        yield data[:size]
        data = data[size + 1:]
    if data:
        raise ValueError('unexpected Git output')


def export(base, out):
    if out.exists() or out.is_symlink():
        raise ValueError(f'existing output: {out}')
    raw = (ROOT / 'docs/reports/plan-109-freeze.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != FREEZE:
        raise ValueError('D06 r05 index changed')
    index = json.loads(raw)
    files = {}
    for app, (repo, prefix, _) in SOURCES.items():
        names = ['pac.at', 'src/front/app.at']
        for name, data in zip(names, read_git(source(repo, base), index['sources'][repo],
                                              [prefix + n for n in names])):
            files[f'os/apps/{app}/{name}'] = data
    stems = SHELL | {r[2] for r in SOURCES.values()}
    icons = [f'icons/{variant}/{stem}.png' for variant in ('light', 'dark') for stem in sorted(stems)]
    files.update(zip(icons, read_git(ROOT, ICONS, ['assets/' + n for n in icons])))
    mapping = {k: v[2] for k, v in SOURCES.items()}
    files['icons/mapping.json'] = (json.dumps(mapping, sort_keys=True) + '\n').encode()
    theme = ['themes/' + f for f in ['pac.at', 'themes.at', 'theme-package.json']]
    files.update(zip(theme, read_git(source('auto-ui', base), index['sources']['auto-ui'],
                                     ['packages/' + n for n in theme])))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tree = Path(tmp) / 'registry'
        hashes = []
        for name, data in sorted(files.items()):
            target = tree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            hashes.append(f'{hashlib.sha256(data).hexdigest()}  {name}\n')
        receipt = ''.join(hashes).encode()
        (tree / 'SHA256SUMS').write_bytes(receipt)
        tree.rename(out)
    print(f'{len(files)} resources, 6 app entries, SHA256SUMS={hashlib.sha256(receipt).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--repos', type=Path, default=Path('D:/autostack'))
    args = parser.parse_args()
    export(args.repos, args.out)
