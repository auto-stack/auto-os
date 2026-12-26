"""Check a prepared Linux host / QEMU run. The log directory must be new."""
import argparse
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

import audit
import replay
from identity import check, digest, require, rom


def host(port, negative=False):
    run = subprocess.run([port / ("wrong_return" if negative else "host")], timeout=3, capture_output=True, text=True)
    expected = (1, "") if negative else (0, "OS126 HOST ABI=6 DISPATCH=2,1,idle")
    require((run.returncode, run.stdout.strip()) == expected,
            f"host {run.returncode} {run.stdout} {run.stderr}")
    return {"system": platform.platform(), "events": run.stdout.strip(), "exit": run.returncode}


def return_targets(blocks, addresses):
    # Locate the translated block ending in RFI, then read the actual next
    # CPU0 block on each execution. RFI exits the TB even with chaining.
    rfi = blocks.index(f'0x{addresses["os126_rfi"]:x}:')
    last = blocks.rindex("\nIN:", 0, rfi)
    begin = int(re.search(r"\n0x([0-9a-f]+):", blocks[last:rfi+12])[1], 16)
    require(addresses["os126_restore"] <= begin <= addresses["os126_rfi"], "bad RFI block")
    targets = []
    for index, section in enumerate(blocks.split("xtensa_cpu_do_interrupt(EXC_IRQ)")):
        pcs = [int(pc, 16) for pc in re.findall(r"^Trace 0: .*?\[[0-9a-f]+/([0-9a-f]+)/", section, re.M)]
        if index:
            require(pcs and pcs[0] == addresses["level2"], f"IRQ {index} vector")
        require(pcs.count(begin) == 1 and pcs[-1] != begin, f"IRQ {index} RFI execution")
        targets.append(pcs[pcs.index(begin) + 1])
    return targets


def check_switch(events, blocks, addresses, masked):
    # Translation order only proves reachability. Count actual QEMU IRQs
    # independently and match each one to the saved EPC reported by the guest.
    sequence = ["os126_start", "os126_boot", "os126_schedule", "fn_choose", "port_observe",
                "task2", "task1", "os126_run", "os126_launch", "os126_restore", "os126_rfi",
                "low_task", "low_spin", "low_spin_begin"]
    addresses["level2"] = addresses["os126_vectors"] + 0x180
    pos = blocks.index("0x40000400:")
    own = blocks[blocks.index(f'0x{addresses["os126_start"]:x}:', pos):]
    irq_lines = [line for line in own.splitlines()
                 if line.startswith("xtensa_cpu_do_interrupt(EXC_IRQ)")]
    if masked:
        require(not irq_lines and f'0x{addresses["os126_timer_irq"]:x}:' not in blocks,
                "masked IRQ delivered")
    else:
        sequence += ["level2", "os126_timer_irq", "os126_on_timer", "fn_tick", "high_task",
                     "high_spin", "high_spin_begin", "low_spin_resume", "print_sample"]
    for symbol in sequence:
        token = f"0x{addresses[symbol]:x}:"
        require(token in blocks[pos:], f"missing or out of order {symbol}")
        pos = blocks.index(token, pos)
    targets = return_targets(own, addresses)
    if masked:
        require(targets == [addresses["low_task"]], "unexpected masked RFI")
        return [], targets
    require(len(irq_lines) == 2 and len(events) >= 4, f"IRQ count {len(irq_lines)}")
    for task, role in enumerate(("low", "high"), 1):
        irq = re.fullmatch(r"xtensa_cpu_do_interrupt\(EXC_IRQ\) level = 2, cintlevel = 0, "
                           r"pc = ([0-9a-f]{8}), a0 = [0-9a-f]{8}, ps = 00000000, "
                           r"intset = 00080000, intenable = 00080000, ccount = [0-9a-f]{8}",
                           irq_lines[task-1])
        frame = re.fullmatch(r"OS126 OWN FRAME" + "".join(
            rf" {key}=([0-9a-f]{{8}})" for key in ("pc", "sp", "isr", "spins", "from", "to")),
            events[task+1])
        require(irq and frame and irq[1] == frame[1], f"{role} IRQ / EPC2 mismatch")
        pc, sp, isr, spins, src, dst = (int(field, 16) for field in frame.groups())
        bottom = addresses["stacks"] + 4096 * (task - 1)
        require(addresses[role+"_spin_begin"] <= pc < addresses[role+"_spin_end"] and spins > 1,
                f"{role} outside busy loop")
        require(bottom + 144 <= sp <= bottom + 4096 and (sp | isr) % 16 == 0 and
                addresses["irq_stack_bottom"] < isr <= addresses["irq_stack_top"], f"{role} stack")
        require((src, dst) == (task, 3 - task), f"{role} dispatch")
        if task == 1:
            require(targets == [addresses["low_task"], addresses["high_task"], pc],
                    f"expected return to low EPC2 {pc:08x}, got {targets}")
    return events[2:4], targets


def qemu(out, logs, name):
    base = name == "base"
    masked = name == "masked"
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
        cmd += ["-dfilter", "0x40000400+1,0x40378000+0x8000"]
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
    else:
        expected = [f"OS126 OWN ELF={digest(elf)}", "OS126 OWN CPU=0 SP_ALIGN=16 ABI=6 DISPATCH=2,1,idle"]
        addresses = audit.closure(out / "port", name)
        require(f'entry 0x{addresses["os126_start"]:x}' in text and "app_main" not in text, "wrong entry")
        frames, targets = check_switch(events, trace.read_text(), addresses, masked)
        expected += frames
        evidence["rfi2_targets"] = [f"{pc:08x}" for pc in targets]
        if masked:
            expected += ["OS126 OWN PENDING=1 COUNT=0", "OS126 OWN FAIL IRQ"]
        elif name == "corrupt":
            expected += ["OS126 OWN FAIL CONTEXT"]
        else:
            expected += ["OS126 OWN TG0_T0=2 ACK=2 DISPATCH=1,2,1 CONTEXT=OK FIFO=11,22,empty",
                         "OS126 OWN PASS"]
    require(events == expected, f"unexpected UART {events}")
    return {"command": cmd, "flash": digest(image), "exit_after_marker": proc.returncode, "events": events, **evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("round", help="new result name (e.g. r01)")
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
    tests = {
        "B-config": lambda: audit.control(out),
        "H-i32": lambda: host(port),
        "N-return": lambda: host(port, negative=True),
        **replay.tests(port),
        "L-closure": lambda: audit.closure(port, "own"),
        "N-archive": lambda: audit.reject(lambda: audit.closure(port, "forbidden"),
                                         "unexpected symbols ['vTaskStartScheduler']"),
        "N-abi": lambda: audit.reject(lambda: audit.call0(port / "windowed.o"), "not call0: windowed.o"),
        "Q-base": lambda: qemu(out, logs, "base"),
        "Q-own": lambda: qemu(out, logs, "own"),
        "N-irq": lambda: qemu(out, logs, "masked"),
        "N-frame": lambda: qemu(out, logs, "corrupt"),
    }
    report = {"prepared": prepared, "generator": json.loads((out / "generator/receipt.json").read_bytes()),
              "discovery_ns": time.perf_counter_ns() - start, "tests": {}}
    for key, test in tests.items():
        now = time.perf_counter_ns()
        try:
            result = {"status": "PASS", "observed": test()}
        except Exception as exc:
            result = {"status": "FAIL", "error": repr(exc)}
        result["ns"] = time.perf_counter_ns() - now
        if result["ns"] > 10_000_000_000:
            result["status"] = "FAIL"
        report["tests"][key] = result
        print(key, result["status"], result["ns"], "ns", result.get("error", ""))
    report["total_ns"] = time.perf_counter_ns() - start
    (logs / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return int(any(r["status"] != "PASS" for r in report["tests"].values()) or report["total_ns"] > 10_000_000_000)


if __name__ == "__main__":
    sys.exit(main())
