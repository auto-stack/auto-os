#!/usr/bin/env python3
"""Stand-in client for test_verify_spark_windows: no X, no build, real processes and sockets."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

LEAK = (
    "import os,socket,sys,time\n"
    "if os.fork():\n"            # the intermediate exits at once: the holder never joins the client tree
    "    sys.exit(0)\n"
    "time.sleep(0.6)\n"         # bind after the client is gone and outside any poll
    "os.makedirs(sys.argv[1], exist_ok=True)\n"
    "s=socket.socket(socket.AF_UNIX)\n"
    "s.bind(sys.argv[1] + '/leaked.sock')\n"
    "s.listen(1)\n"
    "time.sleep(30)"
)


def main():
    mode = sys.argv[1]
    Path("fake.pid").write_text(str(os.getpid()))
    runtime = Path(os.environ["XDG_RUNTIME_DIR"]) / "autoos-rq"
    if mode == "leak":
        subprocess.Popen([sys.executable, "-c", LEAK, str(runtime)], start_new_session=True)
    elif mode == "escape":
        # A child in its own session: the group signal misses it, and it is re-parented once the
        # client ends. The runner saw it while it was still a child, so it must be reclaimed.
        Path("escaped.pid").write_text(str(subprocess.Popen(["sleep", "30"], start_new_session=True).pid))
        time.sleep(30)
        return
    print("accepted request id=2 op=run_ui", flush=True)
    if mode == "adopted":
        print("[rqhost] adopt App -> os110-fake-app-1", flush=True)
        print("[rqhost] first frame `App`", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    time.sleep(30)


if __name__ == "__main__":
    main()
