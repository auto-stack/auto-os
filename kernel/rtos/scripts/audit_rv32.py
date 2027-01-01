"""Identity sealing and closed-world RV32 link audit for Tab5 (ESP32-P4/C6) and QEMU (ESP32-C3)."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[1]
TAB5 = json.loads((ROOT / "baseline/tab5.json").read_bytes())
RV32_OBJECTS = ["entry.o", "spin.o", "boot.o", "context.o", "blocking.o",
                "schedule.o", "observe.o", "generated.o"]
C3_VARIANTS = ("masked", "batch", "wrap", "noyield", "softbad", "lowbad", "skip", "duplicate", "stale")

CHIPS = {
    "esp32p4": {
        "cfg": TAB5["main_soc"],
        "vectors": 0x4ff10000,
        "hash_slot": 0x4ff00000,
        "boot_off": 0x2000,
        "padded": False,
        "hardfp": True,
    },
    "esp32c6": {
        "cfg": TAB5["wireless_soc"],
        "vectors": 0x40810000,
        "hash_slot": 0x40800000,
        "boot_off": 0x0,
        "padded": False,
        "hardfp": False,
    },
    "esp32c3": {
        "cfg": TAB5["qemu_rv32"],
        "vectors": 0x40380000,
        "hash_slot": 0x3fc90000,
        "boot_off": 0x0,
        "padded": True,
        "hardfp": True,
    },
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError(what)


def rom_c3():
    return Path(shutil.which("qemu-system-riscv32")).resolve().parents[1] / "share/qemu/esp32c3-rom.bin"


def inputs():
    src = {str(f.relative_to(ROOT)): digest(f)
           for folder in ("baseline", "port", "scripts", "host", "../core")
           for f in (ROOT / folder).rglob("*") if f.is_file() and "__pycache__" not in f.parts}
    tools = {}
    for exe in ("riscv32-esp-elf-gcc", "qemu-system-riscv32", "esptool.py"):
        path = Path(shutil.which(exe) or exe)
        version = subprocess.check_output([exe, "version" if exe == "esptool.py" else "--version"],
                                          text=True).splitlines()[0]
        tools[exe] = {"sha256": digest(path), "version": version}
    require(TAB5["riscv32"] in tools["riscv32-esp-elf-gcc"]["version"], "wrong RISC-V GCC")
    require(TAB5["qemu"] in tools["qemu-system-riscv32"]["version"], "wrong Espressif QEMU RV32")
    require(tools["esptool.py"]["version"].endswith("v" + TAB5["esptool"]), "wrong esptool")
    return {"source": src, "tools": tools, "rom_c3": digest(rom_c3())}


def artifacts(out):
    gen = out / "generator"
    receipt = json.loads((gen / "receipt.json").read_bytes())
    for rel, expected in receipt["inputs_sha256"].items():
        require(digest(ROOT / "port/generator" / rel) == expected, f"stale generator input {rel}")
    for rel, expected in receipt["outputs_sha256"].items():
        require(digest(gen / rel) == expected, f"changed a2c output {rel}")
    require(digest(gen / "manifest.json") == receipt["manifest_sha256"], "changed a2c manifest")
    require(digest(gen / "combined.at") == receipt["combined_sha256"], "wrong Auto source")
    require(digest(gen / "Cargo.lock") == receipt["lock_sha256"], "wrong generator dependencies")

    paths = [gen / "receipt.json"]
    for chip, meta in CHIPS.items():
        base = out / "baseline" / chip
        paths += [base / "flash.bin", base / "sdkconfig"]
        paths += [base / "build" / f for f in (
            "config/sdkconfig.json", "project_description.json", "flash_args",
            "os126_freertos.elf", "os126_freertos.bin", "os126_freertos.map",
            "bootloader/bootloader.bin", "partition_table/partition-table.bin")]
        pdir = out / "port" / chip
        paths += [pdir / f for f in RV32_OBJECTS + ["injected.a", "injected.o", "own.bin"]]
        if meta["hardfp"]:
            paths.append(pdir / "hardfp.o")
        names = ["own", "forbidden"]
        if chip == "esp32c3":
            paths.append(pdir / "masked_boot.o")
            paths += [pdir / f"{v}.o" for v in C3_VARIANTS]
            paths += [pdir / f"{v}.bin" for v in C3_VARIANTS]
            names += list(C3_VARIANTS)
        paths += [pdir / f"{n}.{ext}" for n in names for ext in ("elf", "map", "dis", "readelf")]
    return {str(p.relative_to(out)): digest(p) for p in paths}


def check(out):
    manifest = json.loads((out / "prepared.json").read_bytes())
    require(inputs() == manifest["inputs"], "stale source or tools, rerun prepare_rv32.sh")
    require(artifacts(out) == manifest["artifacts"], "changed artifact, rerun prepare_rv32.sh")
    return manifest


def control(out, chip):
    meta = CHIPS[chip]
    tcfg = meta["cfg"]
    base = out / "baseline" / chip / "build"
    cfg = json.loads((base / "config/sdkconfig.json").read_bytes())
    project = json.loads((base / "project_description.json").read_bytes())
    require(project["git_revision"] == TAB5["idf"], f"{chip}: wrong ESP-IDF")
    require(project["target"] == chip, f"{chip}: wrong IDF project target")
    for key, expected in {
        "IDF_TARGET": chip, "FREERTOS_UNICORE": True,
        "FREERTOS_HZ": tcfg["tick_hz"],
        "ESP_DEFAULT_CPU_FREQ_MHZ": tcfg["control_cpu_mhz"],
        "ESP_CONSOLE_UART_BAUDRATE": tcfg["uart_baud"],
        "ESPTOOLPY_FLASHMODE": tcfg["flash_mode"],
        "ESPTOOLPY_FLASHFREQ": f'{tcfg["flash_mhz"]}m',
        "ESPTOOLPY_FLASHSIZE": f'{tcfg["flash_mib"]}MB',
    }.items():
        require(cfg[key] == expected, f"{chip}: {key}={cfg.get(key)} != {expected}")
    require(not cfg.get("SPIRAM"), f"{chip}: PSRAM enabled in control")
    flash = (base.parent / "flash.bin").read_bytes()
    require(len(flash) == tcfg["flash_mib"] << 20, f"{chip}: flash size")
    for off, name in [(meta["boot_off"], "bootloader/bootloader.bin"),
                      (0x8000, "partition_table/partition-table.bin"),
                      (0x10000, "os126_freertos.bin")]:
        data = (base / name).read_bytes()
        require(flash[off:off+len(data)] == data, f"{chip}: {name} mismatch at 0x{off:x}")
    elf = digest(base / "os126_freertos.elf")
    require(flash[0x100b0:0x100d0].hex() == elf, f"{chip}: wrong control application digest")
    return {"chip": chip, "elf": elf, "flash": digest(base.parent / "flash.bin"),
            "bootloader_offset": hex(meta["boot_off"]), "flash_mib": tcfg["flash_mib"]}


def soft_ilp32(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        require(elf["e_machine"] == "EM_RISCV" and elf.elfclass == 32 and elf.little_endian,
                f"wrong target {path}")
        # EF_RISCV_FLOAT_ABI = bits [2:1]; 0 = soft-float (ilp32).
        require((elf["e_flags"] & 0x6) == 0, f"not ilp32 soft-float: {path.name}")


def closure(port_dir, chip, name="own"):
    meta = CHIPS[chip]
    binary = port_dir / f"{name}.elf"
    soft_ilp32(binary)
    with binary.open("rb") as f:
        elf = ELFFile(f)
        require(elf["e_type"] == "ET_EXEC", "not executable")
        symbols = {s.name: s for s in elf.get_section_by_name(".symtab").iter_symbols()
                   if s.name and s["st_info"].type != "STT_FILE" and not s.name.startswith("$")}
        undefined = [k for k, s in symbols.items() if s["st_shndx"] == "SHN_UNDEF"]
        require(not undefined, f"undefined {undefined}")
        expected = set("""os126_start os126_boot os126_schedule os126_vectors os126_timer_irq
            os126_elf_hash irq_count bss_start bss_end stack_top task1 task2 trace ready
            fn_choose fn_main port_observe observations last_id last_priority checks
            slots port_load port_store port_fault a2x_add a2x_sub a2x_mul
            fn_asleep fn_block fn_cell fn_depth fn_dispatch fn_expire fn_idle fn_priority
            fn_wake_tick fn_due_offset fn_expire_batch fn_advance fn_reset fn_result fn_send
            fn_sleep fn_tail fn_tick fn_wait fn_wake fn_wakes fn_wrap
            put uart uart_hex fail interrupts_off timer_start hex.0 irq_stack_bottom irq_stack_top
            os126_launch os126_restore os126_mret os126_run os126_on_timer
            low_task low_spin low_spin_begin low_spin_end low_spin_resume
            high_task high_spin high_spin_begin high_spin_end high_spin_resume
            guards checked dispatch_frame lock_depth ack_count check_stack
            unlock_irq unlock_begin unlock_end enter leave lock_irq soft_count os126_yield yield_resume
            os126_on_yield observe_yield reject_run report progress running frames stacks
            capture settle periods hold_until boundary ticks used clock_on events expect
            long_section rearm record spin_done spin_to_alarm switch_locked
            task_send task_wait task_exit request""".split())
        expected.update({"arm_sample", "between_batches"} if name in {"batch", "wrap"}
                        else {"send_returned"})
        actual_syms = {k for k in symbols if not re.fullmatch(r"__global_pointer\$", k)}
        require(actual_syms == expected, f"unexpected symbols {sorted(actual_syms ^ expected)}")
        addresses = {k: s["st_value"] for k, s in symbols.items()}
        require(elf["e_entry"] == addresses["os126_start"], "wrong reset entry")
        require(addresses["os126_vectors"] == meta["vectors"], "wrong vector base")
        require(addresses["os126_elf_hash"] == meta["hash_slot"], "wrong ELF identity slot")
        require(all(seg["p_type"] in {"PT_LOAD", "PT_RISCV_ATTRIBUTES", "PT_GNU_STACK"}
                    for seg in elf.iter_segments()), "unexpected segment")

    link_map = (port_dir / f"{name}.map").read_text()
    loads = re.findall(r"^LOAD (.+)$", link_map, re.M)
    variants = {"own": "blocking.o", "forbidden": "blocking.o"}
    subst = {"blocking.o": variants.get(name, name + ".o")}
    if name == "masked":
        subst["boot.o"] = "masked_boot.o"
    allowed = [subst.get(o, o) for o in RV32_OBJECTS]
    require(loads == allowed and ".a(" not in link_map, f"unexpected link inputs {loads}")
    for obj in loads:
        soft_ilp32(port_dir / obj)

    dis = (port_dir / f"{name}.dis").read_text()
    # Forbid hardware FP instructions in Phase 1 kernel tasks.
    require(not re.search(r"\b(?:flw|fsw|fadd\.s|fsub\.s|fmul\.s|fdiv\.s)\b", dis), "FP instruction in kernel")
    calls = [("os126_start", "os126_boot"), ("os126_boot", "os126_schedule"),
             ("os126_boot", "os126_run"), ("os126_run", "os126_launch"),
             ("os126_yield", "os126_on_yield"), ("os126_on_yield", "dispatch_frame"),
             ("os126_on_yield", "observe_yield"), ("os126_timer_irq", "os126_on_timer"),
             ("os126_on_timer", "dispatch_frame"), ("dispatch_frame", "fn_dispatch"),
             ("fn_dispatch", "fn_choose"), ("leave", "unlock_irq"),
             ("os126_schedule", "fn_choose"), ("fn_choose", "port_observe"),
             ("low_task", "timer_start"), ("task_wait", "fn_wait"), ("task_wait", "fn_sleep"),
             ("task_wait", "switch_locked"), ("switch_locked", "os126_yield"),
             ("os126_on_timer", "settle"), ("settle", "fn_tick"), ("settle", "fn_advance"),
             ("fn_advance", "fn_due_offset"), ("fn_advance", "fn_expire_batch"),
             ("fn_expire_batch", "fn_expire"), ("task_send", "fn_send"),
             ("task_send", "settle"), ("task_exit", "switch_locked"), ("spin_to_alarm", "low_spin")]
    for caller, callee in calls:
        body = dis.split(f"<{caller}>:\n")[1].split("\n\n")[0]
        require(re.search(rf"\b(?:jal|j|tail|call)\s+.*<{callee}>", body), f"missing {caller} -> {callee}")
    for role in ("low", "high"):
        loop = dis.split(f"<{role}_spin_begin>:\n")[1].split(f"<{role}_spin_end>:\n")[0]
        require(re.search(r"\bbltu\s+.*<" + role + r"_spin_begin\+", loop)
                and not re.search(r"\b(?:jal|jalr|wfi|ecall|ebreak)\b", loop), "not a busy loop")
    restore = dis.split("<os126_restore>:\n")[1].split("<os126_mret>:\n")[0]
    require("csrw\tmepc" in restore and "csrw\tmstatus" in restore and
            re.search(r"<os126_mret>:\n\s*\w+:\s*\w+\s+mret\b", dis), "bad interrupt return")
    require(addresses["stacks"] + 2 * 4096 <= addresses["irq_stack_bottom"] and
            addresses["irq_stack_top"] - addresses["irq_stack_bottom"] == 8192, "stack layout")

    flash = (port_dir / f"{name}.bin").read_bytes()
    if meta["padded"]:
        require(len(flash) == meta["cfg"]["flash_mib"] << 20, "bad padded ROM image size")
    else:
        require(len(flash) > 64, "empty ROM image")
    require(flash[0] == 0xe9, "bad ESP ROM magic")
    require(int.from_bytes(flash[4:8], "little") == addresses["os126_start"], "ROM entry mismatch")
    require(flash[32:64].hex() == digest(binary), "ROM image / ELF digest mismatch")
    return addresses


def reject(fn, message):
    try:
        fn()
    except ValueError as e:
        require(str(e) == message, f"unexpected rejection: {e}")
        return message
    raise ValueError("negative control accepted")


if __name__ == "__main__":
    action, directory = sys.argv[1:]
    dest = Path(directory)
    pending = dest / "inputs.json"
    if action == "begin":
        pending.write_text(json.dumps(inputs(), indent=2))
    elif action == "seal":
        baseline = json.loads(pending.read_bytes())
        require(inputs() == baseline, "inputs changed during preparation")
        (dest / "prepared.json").write_text(json.dumps({
            "inputs": baseline, "artifacts": artifacts(dest),
            "commit": subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip(),
        }, indent=2, sort_keys=True) + "\n")
    else:
        raise SystemExit("expected begin or seal")
