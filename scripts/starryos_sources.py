"""Collect the clean K-01 runtime, frozen D06 r05 and installed K-03B session."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
import sys


EXPERIMENTS = Path(__file__).resolve().parents[1] / 'experiments/starryos'
FONTS = {
    'fc-match': '2bc71a24046654e787d52b42878782f1472ebbef69ea29eaae250c2a748033a3',
    'title-fonts.conf': '907f7b84266b87cdb294bf4a077d516140766fe0ee1c1255bf1e02c4455f2835',
}


def _load(area, name):
    # Both experiments have an image.py. Never register a top-level "image".
    path = EXPERIMENTS / area / (name + '.py')
    spec = spec_from_file_location(f'_starryos_{area}_{name}', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_prepare():
    # The standalone prepare script prepends its scripts directory to sys.path.
    original = sys.path[:]
    previous = sys.modules.pop('check_d06_candidate', None)
    try:
        return _load('session', 'prepare')
    finally:
        sys.path[:] = original
        sys.modules.pop('check_d06_candidate', None)
        if previous is not None:
            sys.modules['check_d06_candidate'] = previous


session = _load('session', 'image')
usability = _load('usability', 'image')
FREEZE = _load('usability', 'registry').FREEZE
prepare = _load_prepare()


def _regular(path):
    if not usability.plain(path).is_file() or path.stat().st_nlink != 1:
        raise ValueError(f'expected a regular file with one link: {path}')


def _check_tree(root, count):
    # Only inspect dedicated source directories. The K-01 workspace also holds
    # unrelated experiments outside the runtime and offline package trees.
    seen = 0
    for path in usability.plain(root).rglob('*'):
        if path.is_symlink():
            raise ValueError(f'linked input: {path}')
        if not path.is_dir():
            if not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError(f'expected a regular file with one link: {path}')
            seen += 1
    if seen != count:
        raise ValueError(f'expected {count} files under {root}, got {seen}')


def _add(files, name, path, expected=None):
    rel = Path(name)
    if (not re.fullmatch(r'[A-Za-z0-9_./+-]+', name) or rel.is_absolute()
            or '..' in rel.parts or not rel.name or str(rel) != name):
        raise ValueError(f'invalid guest path: {name}')
    if name in files:
        raise ValueError(f'duplicate guest path: {name}')
    _regular(path)
    if expected is not None and session.digest(path) != expected:
        raise ValueError(f'changed input: {path}')
    executable = ('bin' in rel.parts or name.endswith(('.sh', '.so'))
                  or name in ('lib64/ld-linux-x86-64.so.2', 'opt/autoos-tests/fc-match',
                              'opt/k03b/k03b-desktop'))
    files[name] = (path, '0555' if executable else '0444')


def _runtime(files, k01, tgoskits):
    manifest = tgoskits / 'target/os125/a8.deps.sha256'
    _regular(manifest)
    entries = session.manifest(manifest, session.DEPS)
    if len(entries) != 459:
        raise ValueError('incomplete K-01 runtime')
    _check_tree(k01 / 'gnu-replay', 337)
    _check_tree(k01 / 'overlay/usr/local/wayland-apks', 122)
    for digest, name in entries:
        source = k01 / ('overlay' if name.startswith('usr/') else 'gnu-replay')
        _add(files, name, source / name, digest)


def _payload(files, pack, stage):
    # Check hard links before prepare copies the frozen tree to private storage.
    # prepare also rejects symlinks, unlisted payloads and changed D06 identities.
    _regular(prepare.FREEZE)
    freeze = prepare.d06.read_json(prepare.FREEZE, FREEZE)
    _regular(pack / freeze['pack']['file'])
    _check_tree(pack / 'stage', 36)  # d06.json and the 35 payload files
    prepare.prepare(pack, stage)
    sums = stage / 'SHA256SUMS'
    entries = session.manifest(sums, session.APPS)
    if len(entries) != 47:
        raise ValueError('expected 35 D06 files and 12 installed menus')
    _add(files, 'opt/k03/SHA256SUMS', sums)
    for digest, name in entries:
        _add(files, 'opt/k03/sw/' + name, stage / 'payload' / name, digest)


def _desktop(files, registry, desktop, stage, work):
    _check_tree(registry, 41)  # SHA256SUMS and the 40 exported resources
    session_files = usability.files_for(registry, desktop, session.digest(desktop))
    if len(session_files) != 43:
        raise ValueError('expected 40 registry resources and three session entries')
    menus = {}
    usability.add_menus(stage, work, menus)
    if len(menus) != 6:
        raise ValueError('expected six derived menus')
    receipt = []
    for name, src in [*session_files.items(), *menus.items()]:
        _add(files, name, src)
        receipt.append((name, session.digest(src)))
    for filename, digest in FONTS.items():
        name = 'opt/autoos-tests/' + filename
        _add(files, name, EXPERIMENTS / 'autoos-counter' / filename, digest)
        receipt.append((name, digest))
    # D06 has its own guest receipt. K-01 is verified by the installer.
    sums = work / 'overlay.sha256'
    with sums.open('x', encoding='ascii', newline='\n') as out:
        for name, digest in sorted(receipt):
            out.write(f'{digest}  {name}\n')
    _add(files, 'opt/k03b/overlay.sha256', sums)


def collect(k01: Path, tgoskits: Path, pack: Path, registry: Path, desktop: Path,
            work: Path) -> dict[str, tuple[Path, str]]:
    """Return guest paths and (source, mode) pairs valid while work exists.

    The caller pins the desktop build and owns the private, empty work directory.
    No previous session image or K-03A guest helper is used.
    """
    for root in (k01, tgoskits, pack, registry, work):
        if not usability.plain(root).is_dir():
            raise ValueError(f'missing directory: {root}')
    if any(work.iterdir()) or any(work.is_relative_to(p) for p in (k01, tgoskits, pack, registry)):
        raise ValueError('expected an empty work directory outside the input trees')
    _regular(desktop)
    files = {}
    stage = work / 'stage'
    _runtime(files, k01, tgoskits)
    _payload(files, pack, stage)
    _desktop(files, registry, desktop, stage, work)
    return files
