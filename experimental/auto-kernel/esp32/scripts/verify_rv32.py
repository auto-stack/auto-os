"""Verify prepared Tab5 (ESP32-P4 + ESP32-C6) artifacts and ESP32-C3 QEMU RV32 runs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import audit_rv32 as audit
import batches
import blocking_rv32


def qemu_c3(out, logs, name, shift):
    base = name == "base"
    image = out / ("baseline/esp32c3/flash.bin" if base else f"port/esp32c3/{name}.bin")
    elf = out / ("baseline/esp32c3/build/os126_freertos.elf" if base else f"port/esp32c3/{name}.elf")
    uart = logs / f"c3_{name}.uart"
    trace = logs / f"c3_{name}.trace"
    cmd = ["qemu-system-riscv32", "-machine", "esp32c3", "-L", str(audit.rom_c3().parent),
           "-display", "none", "-monitor", "none", "-serial", f"file:{uart}",
           "-drive", f"file={image},if=mtd,format=raw,readonly=on", "-no-reboot",
           "-d", "in_asm" if base else "in_asm,int,exec", "-D", str(trace)]
    if not base:
        if name in batches.ORIGINS:
            shift += 5
        else:
            shift += 2
        cmd += ["-dfilter", "0x40000000+4,0x40380000+0x8000",
                "-icount", f"shift={shift},align=off,sleep=off",
                "-trace", "enable=memory_region_ops_write"]
    with (logs / f"c3_{name}.log").open("wb") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and proc.poll() is None:
                data = uart.read_bytes() if uart.exists() else b""
                if re.search(rb"OS126 (?:BASE|OWN) (?:PASS|FAIL[^\n]*)\r?\n", data):
                    break
                time.sleep(0.01)
            else:
                raise ValueError(f"c3_{name} no terminal marker, exit={proc.poll()}")
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise ValueError(f"c3_{name} QEMU did not terminate cleanly")

    text = uart.read_text()
    audit.require(proc.returncode == 0, f"QEMU exit {proc.returncode}")
    audit.require(text.count("ESP-ROM:esp32c3") == 1 and "POWERON" in text and "SPI_FAST_FLASH_BOOT" in text,
                  "not one cold boot via SPI")
    events = [line for line in text.splitlines() if line.startswith("OS126 ")]
    evidence = {}
    if base:
        expected = [f"OS126 BASE ELF={audit.digest(elf)}",
                    "OS126 BASE events=empty,low_busy,high_timeout,full,low_resume,fifo_11_22,empty",
                    "OS126 BASE PASS"]
        audit.require("Calling app_main()" in text and "Started on CPU0" in text, "missing IDF startup")
        audit.require(events == expected, f"unexpected control UART {events}")
    else:
        expected = [f"OS126 OWN ELF={audit.digest(elf)}",
                    "OS126 OWN ARCH=riscv32 CHIP=esp32c3 CPU=0 SP_ALIGN=16 ABI=6 DISPATCH=2,1,idle"]
        addresses = audit.closure(out / "port/esp32c3", "esp32c3", name)
        audit.require(f'entry 0x{addresses["os126_start"]:x}' in text and "app_main" not in text, "wrong entry")
        audit.require(events[:2] == expected, f"wrong boot UART {events[:2]}")
        evidence = blocking_rv32.check(name, events[2:], trace.read_text(), addresses)
    return {"command": cmd, "flash": audit.digest(image), "exit_after_marker": proc.returncode,
            "events": events, **evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("round", help="new result name (e.g. r01)")
    parser.add_argument("--icount-shift", type=int, choices=(4, 5), default=5)
    args = parser.parse_args()
    out = args.artifacts.resolve()
    if not re.fullmatch(r"r[0-9]+", args.round):
        parser.error("expected rNN")
    start = time.perf_counter_ns()
    try:
        prepared = audit.check(out)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"PREPARATION REQUIRED: {error}") from error
    logs = out / args.round
    logs.mkdir()

    def run_c3(name):
        return qemu_c3(out, logs, name, args.icount_shift)

    static_tests = {
        "B-p4-config": lambda: audit.control(out, "esp32p4"),
        "B-c6-config": lambda: audit.control(out, "esp32c6"),
        "B-c3-config": lambda: audit.control(out, "esp32c3"),
        "L-p4-closure": lambda: audit.closure(out / "port/esp32p4", "esp32p4", "own"),
        "N-p4-archive": lambda: audit.reject(
            lambda: audit.closure(out / "port/esp32p4", "esp32p4", "forbidden"),
            "unexpected symbols ['vTaskStartScheduler']"),
        "N-p4-abi": lambda: audit.reject(
            lambda: audit.soft_ilp32(out / "port/esp32p4/hardfp.o"),
            "not ilp32 soft-float: hardfp.o"),
        "L-c6-closure": lambda: audit.closure(out / "port/esp32c6", "esp32c6", "own"),
        "N-c6-archive": lambda: audit.reject(
            lambda: audit.closure(out / "port/esp32c6", "esp32c6", "forbidden"),
            "unexpected symbols ['vTaskStartScheduler']"),
        "L-c3-closure": lambda: audit.closure(out / "port/esp32c3", "esp32c3", "own"),
        "N-c3-archive": lambda: audit.reject(
            lambda: audit.closure(out / "port/esp32c3", "esp32c3", "forbidden"),
            "unexpected symbols ['vTaskStartScheduler']"),
        "N-c3-abi": lambda: audit.reject(
            lambda: audit.soft_ilp32(out / "port/esp32c3/hardfp.o"),
            "not ilp32 soft-float: hardfp.o"),
    }
    qemu_tests = {
        "Q-batch-c3": lambda: run_c3("batch"),
        "Q-wrap-c3": lambda: run_c3("wrap"),
        "Q-base-c3": lambda: run_c3("base"),
        "Q-own-c3": lambda: run_c3("own"),
        "N-irq-c3": lambda: run_c3("masked"),
        "N-yield-c3": lambda: run_c3("noyield"),
        "N-soft-frame-c3": lambda: run_c3("softbad"),
        "N-frame-c3": lambda: run_c3("lowbad"),
        "N-loss-c3": lambda: run_c3("skip"),
        "N-double-c3": lambda: run_c3("duplicate"),
        "N-stale-c3": lambda: run_c3("stale"),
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

    report["tests"] = {k: measure(t) for k, t in static_tests.items()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {k: pool.submit(measure, t) for k, t in qemu_tests.items()}
        report["tests"].update((k, j.result()) for k, j in jobs.items())
    for k, r in report["tests"].items():
        print(k, r["status"], r["ns"], "ns", r.get("error", ""))
    report["total_ns"] = time.perf_counter_ns() - start
    passed = (all(r["status"] == "PASS" for r in report["tests"].values())
              and report["total_ns"] <= 10_000_000_000)
    report["status"] = "PASS" if passed else "FAIL"
    print("OS126-RV32", report["status"], report["total_ns"], "ns")
    (logs / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return int(not passed)


if __name__ == "__main__":
    sys.exit(main())
