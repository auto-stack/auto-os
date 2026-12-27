#!/usr/bin/env python3
"""Exercise the ash supervisors with private stand-ins. No VM, DRM or HTTP."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
SW = 'run/current-system/sw/libexec/autoos'
TOOL = SW + '/tools-checked-av/bin/auto-ui-tool'


def invoke(root, script, prelude=''):
    # Only relocate guest paths and replace hardware/HTTP endpoints. Use the
    # runner's uid/gid in the guards to keep this an unprivileged Linux test.
    body = (HERE / script).read_text()
    for prefix in ('/home/auto', '/run/', '/opt/'):
        body = body.replace(prefix, str(root) + prefix)
    if script == 'guest-init.sh':
        # Never execute provisioning on the host, even on regression.
        head, boundary, _ = body.partition('\nfinish()')
        assert boundary
        body = head + '\nexit 95\n'
    else:
        body = body.replace('1000:1000:700', f'{os.getuid()}:{os.getgid()}:700')
        body = body.replace('"$(id -u)" = 1000', f'"$(id -u)" = {os.getuid()}')
        body = body.replace('"$(id -g)" = 1000', f'"$(id -g)" = {os.getgid()}')
        # Use the same retry counts on a faster polling clock. Keep real
        # process signals, child statuses and socket lifetime.
        prelude += """wget() { echo '{"ok":true}'; }
sleep() { /bin/sleep 0.2; }
"""
    p = subprocess.Popen(['busybox', 'ash', '-c', prelude + body], cwd=root,
                         start_new_session=True, text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    try:
        out, _ = p.communicate(timeout=7)
        return p.returncode, '\n'.join(s for s in out.splitlines() if s.startswith('K03B_'))
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()


def duplicate(root):
    (root / 'run/k03b').mkdir(parents=True)
    rc, log = invoke(root, 'guest-init.sh', 'id() { echo 0; }\n')
    assert rc == 1 and log == 'K03B_REFUSED_ALREADY_STARTED', (rc, log)


def unsafe_runtime(root):
    run = root / 'run/user/1000'
    run.mkdir(parents=True)
    run.chmod(0o755)
    (root / 'home/auto').mkdir(parents=True)
    with socket.socket(socket.AF_UNIX) as sock:
        (root / 'run/k03b').mkdir()
        sock.bind(str(root / 'run/k03b/wayland-0'))
        rc, log = invoke(root, 'user-session.sh')
    assert rc == 1 and not log and not list(run.iterdir()), (rc, log)


def executable(path, code):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('#!/usr/bin/python3\n' + code)
    path.chmod(0o700)


def session(root, mode='normal'):
    run = root / 'run/user/1000'
    run.mkdir(parents=True, mode=0o700)
    home = root / 'home/auto'
    home.mkdir(parents=True)
    saved = home / '.config/autoos/apps/desktop/config.at'
    saved.parent.mkdir(parents=True)
    saved.write_text('preserve')
    (root / 'opt/autoos-gnu').mkdir(parents=True)
    (root / 'opt/autoos-gnu/env.sh').write_text('export TEST_GNU=1\n')
    executable(root / SW / 'bin/auto-os-config-back-server', 'import time; time.sleep(20)')
    executable(root / TOOL, f'mode = {mode!r}\n' + """
from pathlib import Path
import os, socket, sys, time
assert sys.argv[1:] == ['rqhost']
if mode == 'rq_exit':
    raise SystemExit(23)
ipc = Path(os.environ['XDG_RUNTIME_DIR']) / 'autoos-rq'
ipc.mkdir(mode=0o700)
s = socket.socket(socket.AF_UNIX)
print('[rqhost] serving on autodesk-rqhost', flush=True)
if mode != 'idle':
    print('[rqhost] adopt launcher -> autodesk-rqhost-app-1', flush=True)
    print('[rqhost] first frame `launcher`', flush=True)
s.bind(str(ipc / 'autodesk-rqhost.sock'))
if mode != 'normal':
    time.sleep(20)
while not (ipc.parent / 'closed').exists():
    time.sleep(0.01)
""")
    executable(root / 'opt/k03b/k03b-desktop', f'mode = {mode!r}\n' + """
from pathlib import Path
import os, sys, time
assert len(sys.argv) == 1 and os.environ['TEST_GNU'] == '1'
assert Path.cwd() == Path(os.environ['HOME'])
assert os.environ['AUTOOS_CONFIG_ROOT'] == str(Path.cwd() / '.config/autoos')
run = Path(os.environ['XDG_RUNTIME_DIR'])
(run / 'closed').touch()
pid = int((run / 'rq.pid').read_text())
while mode == 'normal' and Path(f'/proc/{pid}').exists():
    time.sleep(0.01)
""")
    with socket.socket(socket.AF_UNIX) as sock:
        (root / 'run/k03b').mkdir()
        sock.bind(str(root / 'run/k03b/wayland-0'))
        rc, log = invoke(root, 'user-session.sh')
    assert saved.read_text() == 'preserve'
    expected = {'config': 143, 'rq': 143, 'desktop': 0}
    if mode == 'rq_exit':
        assert rc != 0 and 'K03B_USER_FAIL stage=rq' in log, (rc, log)
        assert not (run / 'desktop.pid').exists()
        expected = {'config': 143, 'rq': 23}
    elif mode == 'stuck':
        assert rc != 0 and 'K03B_RQ_UNEXPECTED_TERM' in log, (rc, log)
    else:
        assert rc == 0 and 'K03B_DESKTOP_MODE=installed' in log, (rc, log)
        assert not (run / 'autoos-rq').exists()
        assert ('K03B_RQ_IDLE_STOP' in log) == (mode == 'idle'), log
        if mode == 'normal':
            expected['rq'] = 0
    for role, code in expected.items():
        pid = int((run / f'{role}.pid').read_text())
        assert not Path(f'/proc/{pid}').exists(), log
        assert int((run / f'{role}.rc').read_text()) == code, log


if __name__ == '__main__':
    start = time.monotonic()
    if not os.getuid() or not __debug__:
        raise SystemExit('Run as an ordinary user with assertions enabled')
    for case, fn in [('duplicate', duplicate), ('unsafe_runtime', unsafe_runtime),
                     ('session', session), ('rq_exit', lambda p: session(p, 'rq_exit')),
                     ('idle', lambda p: session(p, 'idle')),
                     ('stuck', lambda p: session(p, 'stuck'))]:
        t = time.monotonic()
        ok = False
        try:
            with tempfile.TemporaryDirectory(prefix='g-') as tmp:
                root = Path(tmp).resolve()
                if not all(c.isalnum() or c in '/_-.' for c in str(root)):
                    raise ValueError('use a simple absolute TMPDIR')
                fn(root)
            ok = True
        finally:
            elapsed = time.monotonic() - t
            print(f'{case} ok={ok} seconds={elapsed:.6f}', flush=True)
            assert elapsed <= 10
    print(f'total seconds={time.monotonic()-start:.6f}')
    assert time.monotonic() - start <= 10
