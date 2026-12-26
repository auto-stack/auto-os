"""Closed-world link policy for the OS126 boot diagnostic, including resolved code."""
import json
import re

from elftools.elf.elffile import ELFFile
from identity import OBJECTS, TARGET, digest, require


def control(out):
    base = out / "baseline/build"
    cfg = json.loads((base / "config/sdkconfig.json").read_bytes())
    project = json.loads((base / "project_description.json").read_bytes())
    require(project["git_revision"] == TARGET["idf"], "wrong ESP-IDF")
    require(project["target"] == TARGET["target"], "wrong IDF project target")
    for key, expected in {
        "IDF_TARGET": TARGET["target"], "FREERTOS_UNICORE": True,
        "FREERTOS_HZ": TARGET["tick_hz"], "ESP_DEFAULT_CPU_FREQ_MHZ": TARGET["control_cpu_mhz"],
        "ESP_CONSOLE_UART_BAUDRATE": TARGET["uart_baud"],
        "ESPTOOLPY_FLASHMODE": TARGET["flash_mode"],
        "ESPTOOLPY_FLASHFREQ": f'{TARGET["flash_mhz"]}m',
        "ESPTOOLPY_FLASHSIZE": f'{TARGET["flash_mib"]}MB',
    }.items():
        require(cfg[key] == expected, key)
    require(not cfg.get("SPIRAM"), "PSRAM enabled")
    flash = (base.parent / "flash.bin").read_bytes()
    require(len(flash) == TARGET["flash_mib"] << 20, "flash size")
    for off, name in [(0, "bootloader/bootloader.bin"), (0x8000, "partition_table/partition-table.bin"),
                      (0x10000, "os126_freertos.bin")]:
        data = (base / name).read_bytes()
        require(flash[off:off+len(data)] == data, name)
    elf = digest(base / "os126_freertos.elf")
    require(flash[0x100b0:0x100d0].hex() == elf, "wrong control application")
    return {"elf": elf, "flash": digest(base.parent / "flash.bin")}


def call0(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        require(elf["e_machine"] == "EM_XTENSA" and elf.elfclass == 32 and elf.little_endian,
                f"wrong target {path}")
        info = elf.get_section_by_name(".xtensa.info").data()
        require(re.findall(rb"\nABI=(\d+)\n", info) == [b"1"], f"not call0: {path.name}")


def closure(port, name):
    binary = port / f"{name}.elf"
    call0(binary)
    with binary.open("rb") as f:
        elf = ELFFile(f)
        require(elf["e_type"] == "ET_EXEC", "not executable")
        symbols = {s.name: s for s in elf.get_section_by_name(".symtab").iter_symbols()
                   if s.name and s["st_info"].type != "STT_FILE"}
        undefined = [k for k, s in symbols.items() if s["st_shndx"] == "SHN_UNDEF"]
        require(not undefined, f"undefined {undefined}")
        expected = set("""os126_start os126_boot os126_schedule os126_vectors os126_timer_irq
            os126_elf_hash irq_count bss_start bss_end stack_top task1 task2 trace ready
            fn_choose fn_main port_observe observations last_id last_priority checks
            slots port_load port_store port_fault a2x_add a2x_sub a2x_mul
            fn_asleep fn_block fn_cell fn_depth fn_dispatch fn_expire fn_idle fn_priority
            fn_reset fn_result fn_send fn_sleep fn_tail fn_tick fn_wait fn_wake fn_wakes fn_wrap
            put uart timer_probe hex$0""".split())
        require(set(symbols) == expected, f"unexpected symbols {sorted(set(symbols) ^ expected)}")
        addresses = {k: s["st_value"] for k, s in symbols.items()}
        require(elf["e_entry"] == addresses["os126_start"], "wrong reset entry")
        require(addresses["os126_vectors"] == 0x40378000, "wrong vector base")
        require(addresses["os126_elf_hash"] == 0x3fc90000, "wrong ELF identity slot")
        require(all(seg["p_type"] == "PT_LOAD" for seg in elf.iter_segments()), "dynamic segment")

    link_map = (port / f"{name}.map").read_text()
    loads = re.findall(r"^LOAD (.+)$", link_map, re.M)
    allowed = ["masked.o" if name == "masked" and o == "boot.o" else o for o in OBJECTS]
    require(loads == allowed and ".a(" not in link_map, f"unexpected link inputs {loads}")
    for obj in loads:
        call0(port / obj)
    dis = (port / f"{name}.dis").read_text()
    require(not re.search(r"\b(?:entry|retw|callx?4|callx?8|callx?12)\b", dis), "windowed instruction")
    for caller, callee in [("os126_start", "os126_boot"), ("os126_boot", "os126_schedule"),
                           ("os126_schedule", "fn_choose"), ("fn_choose", "port_observe")]:
        body = dis.split(f"<{caller}>:\n")[1].split("\n\n")[0]
        require(re.search(rf"\bcall0\s+\w+ <{callee}>", body), f"missing {caller} -> {callee}")
    flash = (port / f"{name}.bin").read_bytes()
    require(len(flash) == TARGET["flash_mib"] << 20 and flash[0] == 0xe9, "bad ROM image")
    require(int.from_bytes(flash[4:8], "little") == addresses["os126_start"], "ROM entry")
    require(flash[32:64].hex() == digest(binary), "image / ELF mismatch")
    return addresses


def reject(check, message):
    try:
        check()
    except ValueError as e:
        require(str(e) == message, f"unexpected rejection: {e}")
        return message
    raise ValueError("negative control accepted")
