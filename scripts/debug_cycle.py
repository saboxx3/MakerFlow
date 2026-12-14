#!/usr/bin/env python3
"""
One-shot closed-loop iteration:  build -> upload -> capture serial -> analyse -> decode.

Replaces 3-5 separate tool calls per iteration and prints a compact digest instead of
the full compiler/uploader output (full logs are kept in .pio/skill-logs/).

Exit codes:
  0  clean run (built, uploaded, no runtime faults; --until matched if given)
  2  usage / environment problem (no platformio.ini, ambiguous env/port, pio missing)
  3  serial port could not be opened after upload
  4  runtime faults detected on the serial console (or --until not seen)
 10  compile failed
 11  upload failed
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

# (regex, hint) - checked against the whole build/upload output
BUILD_HINTS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"fatal error: ([\w/.\-]+\.h): No such file", re.I),
     "Missing header '{0}': add the library to lib_deps (pin a version, e.g. "
     "`lib_deps = adafruit/DHT sensor library@^1.4.6`); search with `pio pkg search \"{0}\"`."),
    (re.compile(r"'ledc(Setup|AttachPin)' was not declared", re.I),
     "Arduino-ESP32 core 3.x removed ledcSetup/ledcAttachPin: use ledcAttach(pin, freq, bits) "
     "and ledcWrite(pin, duty) - or pin the 2.x core."),
    (re.compile(r"'ledcAttach' was not declared|'ledcAttachChannel' was not declared", re.I),
     "You are on Arduino-ESP32 core 2.x (official espressif32 platform): use ledcSetup + "
     "ledcAttachPin, or switch platform to pioarduino for core 3.x."),
    (re.compile(r"timerAlarmWrite|timerAttachInterrupt.*too many arguments|"
                r"too many arguments to function 'hw_timer_t\* timerBegin", re.I),
     "Arduino-ESP32 3.x timer API changed: timerBegin(freqHz); timerAttachInterrupt(t, isr); "
     "timerAlarm(t, ticks, autoreload, 0)."),
    (re.compile(r"region `?(dram0_0_seg|iram0_0_seg|data|text|FLASH|RAM)'? overflowed|"
                r"will not fit in region|Sketch too big|section .* is not within region", re.I),
     "Out of RAM/flash: move constants to PROGMEM/F(), shrink buffers, drop unused libraries, "
     "or choose a bigger partition scheme (board_build.partitions = huge_app.csv on ESP32)."),
    (re.compile(r"multiple definition of", re.I),
     "Symbol defined twice: a variable/function defined in a header included by several .cpp "
     "files - use `extern` in the header + one definition in a .cpp, or `inline`."),
    (re.compile(r"undefined reference to [`']([^'`]+)", re.I),
     "Linker cannot find '{0}': missing library in lib_deps, function declared but not "
     "implemented, or .ino code that needs a prototype in .cpp."),
    (re.compile(r"was not declared in this scope", re.I),
     "Undeclared identifier: missing #include, typo, or (in .cpp converted from .ino) a function "
     "used before its declaration - add a prototype."),
    (re.compile(r"UnknownPackageError|Could not find the package|UnknownBoard", re.I),
     "PlatformIO cannot resolve platform/board/library name: check spelling with "
     "`pio boards <filter>` / `pio pkg search`."),
    # ---- upload ----
    (re.compile(r"Failed to connect to ESP|Wrong boot mode detected|No serial data received|"
                r"Timed out waiting for packet header", re.I),
     "ESP not entering download mode: ask the user to hold BOOT, tap EN/RST, release BOOT when "
     "'Connecting...' appears; check data cable; lower upload_speed = 115200; nothing pulling GPIO0/2/12 wrong."),
    (re.compile(r"could not open port|Access is denied|PermissionError|Resource busy|"
                r"Device or resource busy|Permission denied: '/dev", re.I),
     "Upload port is held by another program (Arduino IDE Serial Monitor, pio device monitor, "
     "another capture) or (Linux) user lacks dialout permission."),
    (re.compile(r"stk500_(recv|getsync)|programmer is not responding|not in sync", re.I),
     "AVR bootloader not answering: wrong board (Nano: try board = nanoatmega328 for the old "
     "bootloader), wrong port, something connected to D0/D1, or a clone without auto-reset."),
    (re.compile(r"The chip stopped responding|MD5 of file does not match|Invalid head of packet|"
                r"Packet content transfer stopped", re.I),
     "Upload link unstable: bad/long USB cable, insufficient power, or too high upload_speed "
     "(try 460800 -> 115200)."),
    (re.compile(r"No DFU capable USB device|No ST-?LINK detected|Error: open failed|"
                r"unable to find a matching CMSIS-DAP|libusb", re.I),
     "Debug probe / DFU device not found: check upload_protocol, probe wiring (SWDIO/SWCLK/GND/3V3), "
     "drivers (Zadig/WinUSB on Windows)."),
    (re.compile(r"No drive to deploy|Resetting .* failed|picotool", re.I),
     "RP2040 not in BOOTSEL mode: ask user to hold BOOTSEL while plugging in, then upload again."),
    (re.compile(r"Please specify `upload_port`|Looking for upload port\.\.\.\s*Error", re.I),
     "PlatformIO could not find the board port: pass --port explicitly."),
]

ERROR_RE = re.compile(r"\berror:|fatal error|undefined reference|multiple definition|collect2:|"
                      r"\*\*\* \[|^Error:|A fatal error occurred|overflowed|will not fit|"
                      r"\[FAILED\]|avrdude: .*(error|not responding|not in sync)|"
                      r"UnknownPackageError|Could not find", re.I)
WARN_RE = re.compile(r"\bwarning:", re.I)
# Package-manager download retries ("Tool Manager: Error: ... ioerror") are noise when the
# build itself succeeds; report them as warnings, the exit code decides success.
PKG_MGR_RE = re.compile(r"^\s*(Tool|Platform|Library|Package) Manager:", re.I)
MEM_RE = re.compile(r"^(RAM|Flash):\s+\[.*?\]\s+([\d.]+)%.*$", re.M)


def _is_library_path(line: str) -> bool:
    low = line.replace("\\", "/").lower()
    return ".pio/libdeps" in low or ".platformio/" in low or "/framework-" in low


def digest_output(text: str, family: str = "unknown", max_errors: int = 20,
                  max_warnings: int = 12) -> tuple[list[str], list[str]]:
    """Return (digest_lines, hints) for a PlatformIO build/upload output."""
    lines = text.splitlines()
    out: list[str] = []
    errors = proj_warn = lib_warn = 0
    shown_err = shown_warn = 0
    seen: set[str] = set()
    for i, ln in enumerate(lines):
        s = ln.rstrip()
        if PKG_MGR_RE.search(s) and ERROR_RE.search(s):
            if s not in seen:
                seen.add(s)
                out.append("W| " + s)
            continue
        if ERROR_RE.search(s):
            errors += 1
            if s in seen or shown_err >= max_errors:
                continue
            seen.add(s)
            shown_err += 1
            out.append("E| " + s)
            # compiler shows the source line + caret right after
            for nxt in lines[i + 1:i + 3]:
                if nxt.strip() and not ERROR_RE.search(nxt) and not WARN_RE.search(nxt) \
                        and ("|" in nxt or "^" in nxt):
                    out.append("  | " + nxt.rstrip())
        elif WARN_RE.search(s):
            if _is_library_path(s):
                lib_warn += 1
                continue
            proj_warn += 1
            if s not in seen and shown_warn < max_warnings:
                seen.add(s)
                shown_warn += 1
                out.append("W| " + s)
    for m in MEM_RE.finditer(text):
        out.append(f"M| {m.group(0).strip()}")
        pct = float(m.group(2))
        if m.group(1) == "RAM" and family == "avr" and pct >= 75:
            out.append(f"W| RAM {pct:.0f}% on AVR: little stack left -> random resets/corruption likely. "
                       "Use F(\"...\"), PROGMEM, smaller buffers, avoid String.")
    if errors > shown_err:
        out.append(f"E| ... {errors - shown_err} more error line(s) in the full log")
    if lib_warn:
        out.append(f"W| ({lib_warn} warning(s) inside libraries/framework hidden)")

    hints: list[str] = []
    for pat, hint in BUILD_HINTS:
        m = pat.search(text)
        if m:
            arg = m.group(1) if m.groups() else ""
            h = hint.format(arg)
            if h not in hints:
                hints.append(h)
    return out, hints


PROGRESS_HINT = re.compile(r"Installing|Downloading|Unpacking|Tool Manager|Platform Manager|"
                           r"Library Manager|Compiling|Linking|Building|Uploading|Writing at|"
                           r"Connecting|Archiving", re.I)


def run_pio(pio: list[str], args: list[str], log_path: Path, timeout: int,
            heartbeat: float = 30.0) -> tuple[int, str, float]:
    """Run PlatformIO, streaming output to the log file. Prints a short heartbeat every
    `heartbeat` seconds (elapsed time + latest meaningful line) so long first-time
    toolchain downloads don't look like a hang; the full output is never echoed."""
    import threading

    t0 = time.monotonic()
    lines: list[str] = []
    last_progress = [""]
    proc = subprocess.Popen(pio + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)

    def reader() -> None:
        with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
            for ln in proc.stdout:  # type: ignore[union-attr]
                ln = ln.rstrip("\r\n")
                lines.append(ln)
                fh.write(ln + "\n")
                fh.flush()
                s = ln.strip()
                if s and PROGRESS_HINT.search(s):
                    last_progress[0] = s[:110]

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    code = None
    next_beat = t0 + heartbeat
    while code is None:
        try:
            code = proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            now = time.monotonic()
            if now - t0 > timeout:
                proc.kill()
                proc.wait()
                lines.append(f"TIMEOUT after {timeout}s")
                code = 124
                break
            if heartbeat > 0 and now >= next_beat:
                next_beat = now + heartbeat
                what = last_progress[0] or (lines[-1].strip()[:110] if lines else "starting")
                print(f"  ... still running {now - t0:4.0f}s | {what}", flush=True)
    th.join(timeout=5)
    return code, "\n".join(lines), time.monotonic() - t0


def print_digest(title: str, code: int, text: str, secs: float, family: str, log: Path,
                 tail_on_fail: int = 12) -> None:
    status = "OK" if code == 0 else f"FAILED (exit {code})"
    print(f"[{title}] {status} in {secs:.1f}s  (full log: {log})")
    digest, hints = digest_output(text, family)
    for d in digest:
        print("  " + d)
    if code != 0 and not any(d.startswith("E|") for d in digest):
        print("  last lines:")
        for ln in [l for l in text.splitlines() if l.strip()][-tail_on_fail:]:
            print("  > " + ln)
    for h in hints:
        print(f"  hint: {h}")


def pick_port(explicit: str | None, project: C.PioProject, env: str) -> tuple[str | None, str | None]:
    if explicit and explicit.lower() != "auto":
        return explicit, None
    cfg_port = project.get(env, "upload_port")
    if cfg_port and "*" not in cfg_port:
        return cfg_port, None
    try:
        boards = C.board_candidates(C.scan_ports())
    except ImportError:
        return None, "pyserial missing: python -m pip install pyserial"
    if not boards:
        return None, "no USB board detected (cable must carry data; check driver)."
    if len(boards) > 1:
        return None, ("several board ports (" + ", ".join(b.device for b in boards)
                      + "): pass --port to avoid flashing the wrong board.")
    return boards[0].device, None


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description="build -> upload -> capture -> analyse, in one call")
    ap.add_argument("--env", help="PlatformIO env (required if several and no single default_envs)")
    ap.add_argument("--port", default="auto")
    ap.add_argument("--build-only", action="store_true", help="compile only (no hardware needed)")
    ap.add_argument("--no-upload", action="store_true", help="skip build+upload, only capture")
    ap.add_argument("--clean", action="store_true", help="clean the env before building")
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--until", default=None, help="regex that means 'success reached'")
    ap.add_argument("--send", action="append", default=[])
    ap.add_argument("--send-delay", type=float, default=1.5)
    ap.add_argument("--line-ending", choices=["nl", "crlf", "cr", "none"], default="nl")
    ap.add_argument("--no-reset", action="store_true", help="do not reset before capture")
    ap.add_argument("--reset-mode", choices=["auto", "esp", "dtr", "none"], default="auto")
    ap.add_argument("--max-print", type=int, default=200)
    ap.add_argument("--wait-port", type=float, default=8.0)
    ap.add_argument("--no-decode", action="store_true")
    ap.add_argument("--build-timeout", type=int, default=900)
    ap.add_argument("--expect", action="append", default=[],
                    help="acceptance: regex that must appear (repeatable)")
    ap.add_argument("--check", action="append", default=[],
                    help="acceptance: 'REGEX_WITH_GROUP in MIN..MAX' (repeatable)")
    ap.add_argument("--soak", type=float, default=0,
                    help="soak test for N seconds: any reboot or falling heap = failure")
    args = ap.parse_args()
    if args.soak:
        args.duration, args.until = args.soak, None
        args.max_print = min(args.max_print, 60)
    import serial_capture as S
    try:  # fail fast on bad acceptance syntax, before a long build/upload
        S.evaluate_checks([], args.expect, args.check)
        if args.until:
            re.compile(args.until)
    except (re.error, ValueError) as exc:
        print(f"ERROR: bad --until/--expect/--check: {exc}", file=sys.stderr)
        return 2

    project = C.load_pio_project()
    if not project:
        print("ERROR: no platformio.ini in the current directory. cd into the project or create one "
              "(see references/platformio_templates.md).", file=sys.stderr)
        return 2
    env, err = project.resolve_env(args.env)
    if err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    family = project.family(env)
    logs = C.skill_log_dir()

    if not args.no_upload:
        pio = C.find_pio()
        if not pio:
            print("ERROR: PlatformIO not found. Install: python -m pip install -U platformio",
                  file=sys.stderr)
            return 2
        if args.clean:
            run_pio(pio, ["run", "-e", env, "-t", "clean"], logs / "clean.log", 120)
        timeout = args.build_timeout
        spec = project.get(env, "platform")
        if spec and not C.platform_installed(spec):
            timeout = max(timeout, 3600)
            print(f"[BUILD] platform '{C.platform_name(spec)}' is not installed yet: this first build "
                  f"downloads toolchain+framework (ESP32: GBs, 5-20 min). Timeout raised to {timeout}s. "
                  "A TIMEOUT here is a download problem, not a code error.", flush=True)
        code, text, secs = run_pio(pio, ["run", "-e", env], logs / "build.log", timeout)
        print_digest(f"BUILD {env}", code, text, secs, family, logs / "build.log")
        if code != 0:
            print("[RESULT] COMPILE FAILED -> fix the first E| line first; later errors are often consequences.")
            return 10
        if args.build_only:
            print("[RESULT] BUILD OK (no upload requested).")
            return 0

        port, perr = pick_port(args.port, project, env)
        if perr:
            print(f"ERROR: {perr}", file=sys.stderr)
            return 2
        code, text, secs = run_pio(pio, ["run", "-e", env, "-t", "upload", "--upload-port", port],
                                   logs / "upload.log", args.build_timeout)
        print_digest(f"UPLOAD {port}", code, text, secs, family, logs / "upload.log")
        if code != 0:
            print("[RESULT] UPLOAD FAILED -> see hint(s); do not change firmware code for an upload problem.")
            return 11
        cap_port = "auto" if (args.port.lower() == "auto" and family == "native") else port
    else:
        cap_port = args.port

    print("-" * 64)
    eol = {"nl": "\n", "crlf": "\r\n", "cr": "\r", "none": ""}[args.line_ending]
    try:
        res = S.capture(port=cap_port, duration=args.duration,
                        reset_mode="none" if args.no_reset else args.reset_mode,
                        until=args.until, sends=args.send, send_delay=args.send_delay, eol=eol,
                        log_path=str(logs / "serial_last.log"), max_print=args.max_print,
                        wait_port=args.wait_port, env=env, expects=args.expect,
                        checks=args.check, soak=bool(args.soak))
    except ImportError:
        print("ERROR: pyserial missing. Run: python -m pip install pyserial", file=sys.stderr)
        return 2
    except (re.error, ValueError) as exc:
        print(f"ERROR: bad --until/--expect/--check: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3
    S.print_summary(res, args.until)

    if res.analysis.crash_lines and not args.no_decode and family == "esp":
        import decode_backtrace as D
        print("-" * 64)
        D.decode_and_print("\n".join(res.analysis.crash_lines), env=env, elf=None, log_mtime=None)

    if res.analysis.has_errors:
        print("[RESULT] RUNTIME FAULTS -> form ONE hypothesis from the first fault, change one thing, rerun.")
        return 4
    if any(not ok for ok, _ in res.checks):
        print("[RESULT] ACCEPTANCE FAILED -> see [CHECK] FAIL lines (missing output or value out of range).")
        return 4
    if args.until and not res.matched_until:
        print(f"[RESULT] NO FAULTS, but success pattern /{args.until}/ was not seen within "
              f"{args.duration:.0f}s -> firmware hangs or takes longer; add checkpoints or raise --duration.")
        return 4
    print("[RESULT] CLEAN RUN" + (" - success pattern seen." if args.until else
                                  ". Verify the actual behaviour in the output above, not just absence of faults."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
