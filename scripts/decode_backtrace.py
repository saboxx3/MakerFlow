#!/usr/bin/env python3
"""
Decode ESP32 (Xtensa + RISC-V) / ESP8266 crash dumps to file:line using
PlatformIO's addr2line and .pio/build/<env>/firmware.elf.

Accuracy features:
* Only the LAST crash in the log is decoded (older crashes are from other builds/boots).
* Picks the right register/stack source per chip: Xtensa "PC"+"Backtrace:",
  RISC-V "MEPC"/"RA"+stack dump, ESP8266 "epc1"+">>>stack>>>" block.
* Chooses addr2line by the ELF's machine type (Xtensa vs RISC-V), cross-platform.
* Verifies the ELF matches the crashing firmware ("ELF file SHA256:" in the panic
  output) and warns if the ELF was rebuilt after the log was captured.
* Hides unresolved "??" frames and marks frames that are in the user's project.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

CODE_ADDR = r"0x4[0-2][0-9a-fA-F]{6}"
CRASH_START = re.compile(r"Guru Meditation|Exception \(\d+\)|abort\(\) was called|Stack canary|"
                         r"assert failed|>>>stack>>>|Fatal exception|panic'ed", re.I)
BT_LINE = re.compile(r"Backtrace:(.*)", re.I)
BT_PAIR = re.compile(rf"({CODE_ADDR}):0x[0-9a-fA-F]{{8}}")
XT_PC = re.compile(rf"\bPC\s*:\s*({CODE_ADDR})")
EXCVADDR = re.compile(r"EXCVADDR\s*:\s*(0x[0-9a-fA-F]{8})")
RV_MEPC = re.compile(rf"\bMEPC\s*:\s*({CODE_ADDR})")
RV_RA = re.compile(rf"\bRA\s*:\s*({CODE_ADDR})")
RV_MTVAL = re.compile(r"\bMTVAL\s*:\s*(0x[0-9a-fA-F]{8})")
ESP8266_EPC = re.compile(rf"epc1=({CODE_ADDR})")
ESP8266_EXC = re.compile(r"Exception \((\d+)\)")
ELF_SHA = re.compile(r"ELF file SHA256:\s*([0-9a-fA-F]{8,64})")
ANY_ADDR = re.compile(CODE_ADDR)
ESP8266_STACK_WORD = re.compile(r"(?<![0-9a-fA-Fx])(4[0-2][0-9a-fA-F]{6})(?![0-9a-fA-F:])")

ESP8266_EXCEPTIONS = {
    "0": "IllegalInstruction (often: ISR without IRAM_ATTR, or corrupted function pointer)",
    "2": "InstructionFetchError", "3": "LoadStoreError (bad pointer / wrong memory region)",
    "6": "IntegerDivideByZero", "9": "LoadStoreAlignment (unaligned access, e.g. packed struct cast)",
    "28": "LoadProhibited (read through NULL/invalid pointer)",
    "29": "StoreProhibited (write through NULL/invalid pointer)",
}


def last_crash_block(text: str) -> str:
    lines = text.splitlines()
    idx = None
    for i, ln in enumerate(lines):
        if CRASH_START.search(ln):
            # keep the first start of the *last* crash cluster
            if idx is None or i - idx > 80:
                idx = i
    if idx is None:
        return text
    return "\n".join(lines[idx: idx + 120])


def _dedupe(seq: list[str]) -> list[str]:
    seen, out = set(), []
    for a in seq:
        a = a.lower()
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out


def extract_addresses(text: str) -> tuple[list[str], list[str]]:
    """Return (addresses, notes) for the last crash in text."""
    block = last_crash_block(text)
    notes: list[str] = []
    addrs: list[str] = []

    m = EXCVADDR.search(block) or RV_MTVAL.search(block)
    if m and int(m.group(1), 16) < 0x1000:
        notes.append(f"fault address {m.group(1)} is near 0 -> NULL pointer dereference "
                     "(uninitialised pointer/object, failed begin(), missing new).")
    m = ESP8266_EXC.search(block)
    if m:
        notes.append(f"ESP8266 Exception ({m.group(1)}): "
                     f"{ESP8266_EXCEPTIONS.get(m.group(1), 'see Xtensa exception cause table')}")

    pc = XT_PC.search(block)
    bt_lines = BT_LINE.findall(block)
    if bt_lines:
        if pc:
            addrs.append(pc.group(1))
        for bt in bt_lines:
            pairs = BT_PAIR.findall(bt)
            addrs.extend(pairs if pairs else ANY_ADDR.findall(bt))
        if "CORRUPTED" in block.upper():
            notes.append("backtrace marked CORRUPTED: stack was smashed; later frames are unreliable.")
        return _dedupe(addrs)[:40], notes

    mepc, ra = RV_MEPC.search(block), RV_RA.search(block)
    if mepc or ra:
        if mepc:
            addrs.append(mepc.group(1))
        if ra:
            addrs.append(ra.group(1))
        if "Stack memory" in block:
            stack = block.split("Stack memory", 1)[1]
            addrs.extend(ANY_ADDR.findall(stack))
            notes.append("RISC-V: frames after MEPC/RA are heuristic (scanned from stack memory).")
        return _dedupe(addrs)[:40], notes

    if ">>>stack>>>" in block:
        epc = ESP8266_EPC.search(block)
        if epc:
            addrs.append(epc.group(1))
        stack = block.split(">>>stack>>>", 1)[1].split("<<<stack<<<", 1)[0]
        # ESP8266 dumps bare hex words ("3ffffe00:  3fffdad0 40205678 ..."), no 0x prefix
        addrs.extend("0x" + w for w in ESP8266_STACK_WORD.findall(stack))
        notes.append("ESP8266: frames are heuristic (scanned from stack dump); unresolved ones hidden.")
        return _dedupe(addrs)[:60], notes

    return _dedupe(ANY_ADDR.findall(block))[:40], notes


def find_addr2line(elf: Path, env: str | None) -> str | None:
    packages = Path.home() / ".platformio" / "packages"
    if not packages.is_dir():
        return None
    machine = C.elf_machine(elf)
    if machine == C.EM_RISCV:
        prefs = ["toolchain-riscv32-esp*/bin/*addr2line*"]
    elif machine == C.EM_XTENSA:
        project = C.load_pio_project()
        hint = ""
        if project and env:
            hint = ((project.get(env, "board") or "") + " " + (project.get(env, "platform") or "")).lower()
        hint += " " + (env or elf.parent.name).lower()
        if "8266" in hint:
            prefs = ["toolchain-xtensa/bin/*lx106*addr2line*", "toolchain-xtensa*/bin/*addr2line*"]
        elif "s3" in hint:
            prefs = ["toolchain-xtensa*/bin/*esp32s3*addr2line*", "toolchain-xtensa*/bin/*addr2line*"]
        elif "s2" in hint:
            prefs = ["toolchain-xtensa*/bin/*esp32s2*addr2line*", "toolchain-xtensa*/bin/*addr2line*"]
        else:
            prefs = ["toolchain-xtensa*/bin/*esp32-elf-addr2line*", "toolchain-xtensa*/bin/*addr2line*"]
    elif machine == C.EM_ARM:
        prefs = ["toolchain-gccarmnoneeabi*/bin/*addr2line*"]
    elif machine == C.EM_AVR:
        prefs = ["toolchain-atmelavr*/bin/*addr2line*"]
    else:
        prefs = ["toolchain-*/bin/*addr2line*"]
    for pat in prefs:
        hits = sorted(h for h in glob.glob(str(packages / pat)) if Path(h).is_file())
        if hits:
            return hits[0]
    return None


def check_elf_identity(text: str, elf: Path, log_mtime: float | None) -> list[str]:
    warnings: list[str] = []
    m = ELF_SHA.findall(text)
    if m:
        printed = m[-1].lower()
        actual = hashlib.sha256(elf.read_bytes()).hexdigest()
        if actual.startswith(printed):
            warnings.append(f"OK: ELF SHA256 matches the crashing firmware ({printed[:12]}...).")
        else:
            warnings.append(f"MISMATCH: device ran ELF {printed[:12]}..., local ELF is {actual[:12]}... "
                            "Decoded lines are NOT trustworthy: rebuild/flash, reproduce, decode again.")
    if log_mtime is not None and elf.stat().st_mtime > log_mtime + 1:
        warnings.append("WARNING: firmware.elf was rebuilt after this log was captured; "
                        "if the code changed, the decoded lines may be wrong.")
    return warnings


def _is_project_frame(line: str, root: Path) -> bool:
    low = line.replace("\\", "/").lower()
    if ".platformio" in low or "/packages/" in low or "/framework-" in low:
        return False
    r = str(root).replace("\\", "/").lower()
    return r in low or "/src/" in low or "/lib/" in low or "/include/" in low


def _shorten(line: str, root: Path) -> str:
    r = str(root).replace("\\", "/")
    out = line.replace("\\", "/")
    for variant in (r + "/", r.lower() + "/"):
        out = out.replace(variant, "")
    return out


def decode_and_print(text: str, env: str | None, elf: Path | None, log_mtime: float | None) -> int:
    addrs, notes = extract_addresses(text)
    if not addrs:
        print("[DECODE] No code addresses (0x40xxxxxx-0x42xxxxxx) found in the crash text.")
        for n in notes:
            print(f"[DECODE] {n}")
        return 0
    if elf is None:
        project = C.load_pio_project()
        if project and env is None:
            env = project.resolve_env(None)[0]
        elf = C.find_elf(env)
    if not elf or not elf.is_file():
        print("ERROR: firmware.elf not found. Build first (pio run -e <env>) or pass --elf.",
              file=sys.stderr)
        return 2
    tool = find_addr2line(elf, env)
    if not tool:
        print("ERROR: addr2line not found under ~/.platformio/packages (build the env once so "
              "PlatformIO installs its toolchain).", file=sys.stderr)
        return 2

    built = datetime.fromtimestamp(elf.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[DECODE] ELF: {elf} (built {built})")
    for w in check_elf_identity(text, elf, log_mtime):
        print(f"[DECODE] {w}")
    for n in notes:
        print(f"[DECODE] {n}")

    res = subprocess.run([tool, "-pfiaC", "-e", str(elf), *addrs], capture_output=True, text=True)
    root = Path.cwd().resolve()
    frames, unresolved, first_user = [], 0, None
    for raw in res.stdout.splitlines():
        line = raw.strip()
        if not line:
            continue
        if "?? ??:0" in line or line.endswith(": ?? ??:0") or re.search(r":\s*\?\?\s", line + " "):
            unresolved += 1
            continue
        mine = _is_project_frame(line, root)
        short = _shorten(line, root)
        if mine and first_user is None:
            first_user = short
        frames.append(("  " + short) + ("   <-- YOUR CODE" if mine else ""))
    print("-" * 64)
    for i, f in enumerate(frames):
        print(f"#{i:<2}{f}")
    if unresolved:
        print(f"[DECODE] {unresolved} address(es) unresolved (ROM/garbage stack words) - hidden.")
    if first_user:
        print(f"[DECODE] Start investigating at: {first_user.split(': ', 1)[-1]}")
    elif frames:
        print("[DECODE] No frame in project code: crash is inside a library/core - look at the "
              "arguments you pass into the top library frame.")
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    return res.returncode


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description="Decode ESP32/ESP8266 crash backtraces.")
    ap.add_argument("--backtrace", help="Backtrace line / addresses")
    ap.add_argument("--log", help="log file (default: .pio/skill-logs/serial_last.log if present)")
    ap.add_argument("--elf", help="explicit firmware.elf")
    ap.add_argument("--env", help="PlatformIO env name")
    args = ap.parse_args()

    text, log_mtime = "", None
    if args.backtrace:
        text += args.backtrace + "\n"
    log = args.log
    if not log and not args.backtrace:
        cand = Path.cwd() / ".pio" / "skill-logs" / "serial_last.log"
        if cand.is_file():
            log = str(cand)
    if log:
        p = Path(log)
        if not p.is_file():
            print(f"ERROR: log not found: {log}", file=sys.stderr)
            return 2
        text += p.read_text(encoding="utf-8", errors="ignore")
        log_mtime = p.stat().st_mtime
    if not text.strip():
        print("ERROR: provide --backtrace or --log", file=sys.stderr)
        return 2
    return decode_and_print(text, args.env, Path(args.elf) if args.elf else None, log_mtime)


if __name__ == "__main__":
    raise SystemExit(main())
