"""Check a prepared Linux host / QEMU run. The log directory must be new."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

import audit
import batches
import blocking
import periodic
import replay
from identity import check, digest, require, rom


def host(port, negative=False):
    run = subprocess.run([port / ("wrong_return" if negative else "host")], timeout=3, capture_output=True, text=True)
    expected = (1, "") if negative else (0, "OS126 HOST ABI=6 DISPATCH=2,1,idle")
    require((run.returncode, run.stdout.strip()) == expected,
            f"host {run.returncode} {run.stdout} {run.stderr}")
    return {"system": platform.platform(), "events": run.stdout.strip(), "exit": run.returncode}


def qemu(out, logs, name, shift):
    base = name == "base"
    image = out / ("baseline/flash.bin" if base else f"port/{name}.bin")
    elf = out / ("baseline/build/os126_freertos.elf" if base else f"port/{name}.elf")
    uart = logs / f"{name}.uart"
    trace = logs / f"{name}.trace"
    cmd = ["qemu-system-xtensa", "-machine", "esp32s3", "-L", str(rom().parent),
           "-display", "none", "-monitor", "none", "-serial", f"file:{uart}",
           "-drive", f"file={image},if=mtd,format=raw,readonly=on", "-no-reboot",
           "-d", "in_asm" if base else "in_asm,int,exec", "-D", str(trace)]
    if not base:
        # Keep the reset block and own IRAM, excluding the parked CPU1 ROM loop.
        if name in batches.ORIGINS:
            shift += 5
        elif name not in audit.PERIODIC:
            # The long-mask workload uses a larger hardware period.
            shift += 2
        cmd += ["-dfilter", "0x40000400+1,0x40378000+0x8000",
                "-icount", f"shift={shift},align=off,sleep=off", "-trace", "enable=memory_region_ops_write"]
    with (logs / f"{name}.log").open("wb") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and proc.poll() is None:
                data = uart.read_bytes() if uart.exists() else b""
                if re.search(rb"OS126 (?:BASE|OWN) (?:PASS|FAIL[^\n]*)\r?\n", data):
                    break
                time.sleep(0.01)
            else:
                raise ValueError(f"{name} no terminal marker, exit={proc.poll()}")
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise ValueError(f"{name} QEMU did not terminate cleanly")

    text = uart.read_text()
    require(proc.returncode == 0, f"QEMU exit {proc.returncode}")
    require(text.count("ESP-ROM:esp32s3") == 1 and "POWERON" in text and "SPI_FLASH_BOOT" in text,
            "not one cold boot via SPI")
    events = [line for line in text.splitlines() if line.startswith("OS126 ")]
    evidence = {}
    if base:
        expected = [f"OS126 BASE ELF={digest(elf)}",
                    "OS126 BASE events=empty,low_busy,high_timeout,full,low_resume,fifo_11_22,empty",
                    "OS126 BASE PASS"]
        require("Calling app_main()" in text and "Started on CPU0" in text, "missing IDF startup")
        require(events == expected, f"unexpected control UART {events}")
    else:
        expected = [f"OS126 OWN ELF={digest(elf)}", "OS126 OWN CPU=0 SP_ALIGN=16 ABI=6 DISPATCH=2,1,idle"]
        addresses = audit.closure(out / "port", name)
        require(f'entry 0x{addresses["os126_start"]:x}' in text and "app_main" not in text, "wrong entry")
        require(events[:2] == expected, f"wrong boot UART {events[:2]}")
        oracle = periodic if name in audit.PERIODIC else blocking
        evidence = oracle.check(name, events[2:], trace.read_text(), addresses)
    return {"command": cmd, "flash": digest(image), "exit_after_marker": proc.returncode, "events": events, **evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("round", help="new result name (e.g. r01)")
    parser.add_argument("--icount-shift", type=int, choices=(4, 5), default=5,
                        help="QEMU icount shift, periodic images use this value, blocking images add 2, batch images add 5")
    args = parser.parse_args()
    out = args.artifacts.resolve()
    if not re.fullmatch(r"r[0-9]+", args.round):
        parser.error("expected rNN")
    start = time.perf_counter_ns()
    try:
        prepared = check(out)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"PREPARATION REQUIRED: {error}") from error
    logs = out / args.round
    logs.mkdir()
    port = out / "port"

    def run_image(name):
        return qemu(out, logs, name, args.icount_shift)

    tests = {
        "B-config": lambda: audit.control(out),
        "H-i32": lambda: host(port),
        "N-return": lambda: host(port, negative=True),
        **replay.tests(port),
        "L-closure": lambda: audit.closure(port, "own"),
        "N-archive": lambda: audit.reject(lambda: audit.closure(port, "forbidden"),
                                         "unexpected symbols ['vTaskStartScheduler']"),
        "N-abi": lambda: audit.reject(lambda: audit.call0(port / "windowed.o"), "not call0: windowed.o"),
    }
    images = {
        "Q-batch": lambda: run_image("batch"),
        "Q-wrap": lambda: run_image("wrap"),
        "Q-base": lambda: run_image("base"),
        "Q-own": lambda: run_image("own"),
        "N-yield": lambda: run_image("noyield"),
        "N-soft-frame": lambda: run_image("softbad"),
        "N-loss": lambda: run_image("skip"),
        "N-double": lambda: run_image("duplicate"),
        "N-stale": lambda: run_image("stale"),
        "Q-periodic": lambda: run_image("periodic"),
        "N-irq": lambda: run_image("masked"),
        "N-period": lambda: run_image("lost"),
        "N-critical": lambda: run_image("early"),
        "N-race": lambda: run_image("late"),
        "N-frame": lambda: run_image("lowbad"),
        "N-frame-high": lambda: run_image("corrupt"),
    }
    report = {"prepared": prepared, "generator": json.loads((out / "generator/receipt.json").read_bytes()),
              "discovery_ns": time.perf_counter_ns() - start, "qemu_workers": 3}

    def measure(test):
        now = time.perf_counter_ns()
        try:
            result = {"status": "PASS", "observed": test()}
        except Exception as exc:
            result = {"status": "FAIL", "error": repr(exc)}
        result["ns"] = time.perf_counter_ns() - now
        if result["ns"] > 10_000_000_000:
            result["status"] = "FAIL"
        return result

    # Keep host and closure checks first. Every simulator owns its UART,
    # trace and process log and opens its own flash image read-only.
    report["tests"] = {key: measure(test) for key, test in tests.items()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {key: pool.submit(measure, test) for key, test in images.items()}
        report["tests"].update((key, job.result()) for key, job in jobs.items())
    for key, result in report["tests"].items():
        print(key, result["status"], result["ns"], "ns", result.get("error", ""))
    report["total_ns"] = time.perf_counter_ns() - start
    passed = (all(r["status"] == "PASS" for r in report["tests"].values())
              and report["total_ns"] <= 10_000_000_000)
    report["status"] = "PASS" if passed else "FAIL"
    print("OS126", report["status"], report["total_ns"], "ns")
    (logs / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return int(not passed)


if __name__ == "__main__":
    sys.exit(main())
