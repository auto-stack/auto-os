"""Check deterministic virtual-clock traces from prepared host binaries."""
import subprocess

TRACE = (
    b"OS126 REPLAY priority dispatch=2,1,1,2\n"
    b"OS126 REPLAY fifo full=-1 pop=11,22,2147483647 empty=-1\n"
    b"OS126 REPLAY event_first tick=0 result=0 wakes=1 depth=0\n"
    b"OS126 REPLAY timeout_first tick=0 result=-3 wakes=1 depth=1 pop=0\n"
    b"OS126 REPLAY receivers high=41 low=42 wakes=1,1\n"
    b"OS126 REPLAY timer asleep=1,1,0 dispatch=2 pop=17\n"
    b"OS126 REPLAY cancel asleep=0,1,0 result=71,72 wakes=2\n"
    b"OS126 REPLAY invalid rejected=7 valid=88 wakes=1\n"
    b"OS126 REPLAY advance comparisons=42 slots=32\n"
    b"OS126 REPLAY advance_send at=64,65,66 result=41,-3,-3 wakes=1\n"
    b"OS126 REPLAY advance_invalid rejected=4 tick=0 wakes=1\n"
    b"OS126 REPLAY clock54 divmod=4128 reached=30\n"
)
BAD_DISPATCH = b"OS126 REPLAY FAIL priority fn_dispatch() expected=2 got=1 trap=0\n"


def _check(binary, attempt, expected):
    try:
        run = subprocess.run([binary], stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{binary} run {attempt} timed out: "
                         f"stdout={exc.stdout!r} stderr={exc.stderr!r}") from exc
    if (run.returncode, run.stdout, run.stderr) != expected:
        raise ValueError(f"{binary} run {attempt} exit={run.returncode} "
                         f"stdout={run.stdout!r} stderr={run.stderr!r}")
    return run


def _replay(port):
    first = _check(port / "replay", 1, (0, TRACE, b""))
    second = _check(port / "replay", 2, (0, first.stdout, b""))
    return {"exits": [first.returncode, second.returncode],
            "events": first.stdout.decode("ascii").splitlines(), "identical_bytes": True}


def _negative(port):
    run = _check(port / "bad_dispatch", 1, (1, b"", BAD_DISPATCH))
    return {"exit": run.returncode, "stderr": run.stderr.decode("ascii")}


def tests(port):
    return {"H-replay": lambda: _replay(port), "N-dispatch": lambda: _negative(port)}
