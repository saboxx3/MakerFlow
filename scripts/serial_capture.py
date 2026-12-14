#!/usr/bin/env python3
"""
Bounded, self-cleaning serial capture for AI-assisted Arduino / ESP32 / IoT debugging.

* Always bounded (--duration, --until) and always releases the port on exit.
* Board-aware reset (--reset): ESP auto-reset circuit, AVR DTR pulse, or none
  for native-USB boards (never opens at 1200 baud, which would enter bootloader).
* Waits for ports that re-enumerate after upload/reset (--wait-port).
* Collapses repeated lines and caps console output (--max-print) to save tokens;
  the full log is always written to disk.
* Classifies faults (panic, WDT, brownout, boot loop, download mode, garbled
  baud, silence, ...) and attaches a concrete next-step hint to each.
* Optional automatic backtrace decoding (--decode).

Exit codes: 0 = no faults, 4 = faults detected, 3 = port error, 2 = usage error.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

# ---------------------------------------------------------------------------
# Fault knowledge base:  tag, severity, regex, hint
# ---------------------------------------------------------------------------

FAULTS: list[tuple[str, str, re.Pattern, str]] = [
    ("ESP_PANIC", "error",
     re.compile(r"Guru Meditation Error|panic'ed|LoadProhibited|StoreProhibited|"
                r"InstrFetchProhibited|IllegalInstruction|LoadStoreAlignment", re.I),
     "CPU exception. Decode the backtrace (--decode or decode_backtrace.py). "
     "LoadProhibited/StoreProhibited with EXCVADDR near 0x0 = NULL pointer."),
    ("BACKTRACE", "error", re.compile(r"Backtrace:\s*0x[0-9a-f]+", re.I),
     "Run decode_backtrace.py to map addresses to file:line."),
    ("ESP8266_EXCEPTION", "error",
     re.compile(r"Exception \(\d+\):|>>>stack>>>|Fatal exception", re.I),
     "ESP8266 exception. 28/29 = NULL/invalid pointer, 9 = unaligned access, "
     "0 = illegal instruction (often IRAM_ATTR missing on ISR). Decode the stack."),
    ("BROWNOUT", "error", re.compile(r"Brownout detector was triggered", re.I),
     "Supply voltage dropped (Wi-Fi TX burst, motor/servo/relay, weak USB cable/port). "
     "Ask user about power wiring; add bulk capacitor / separate supply. "
     "Do not just disable the brownout detector."),
    ("WATCHDOG", "error",
     re.compile(r"Task watchdog got triggered|Interrupt wdt timeout|\bwdt reset\b|"
                r"Soft WDT reset|task_wdt:", re.I),
     "A loop/ISR blocked too long: remove long delay()/busy-waits, add yield()/vTaskDelay(), "
     "check for a hung I2C/SPI transaction or a blocking network call."),
    ("STACK_OVERFLOW", "error",
     re.compile(r"Stack canary watchpoint triggered|stack overflow|Stack smashing", re.I),
     "Task stack too small or large local arrays/recursion. Move buffers to static/heap "
     "or raise the task stack size."),
    ("HEAP", "error",
     re.compile(r"CORRUPT HEAP|heap_caps_malloc.*fail|alloc(ation)? failed|out of memory|"
                r"std::bad_alloc|Not enough memory", re.I),
     "Heap exhausted or corrupted: print ESP.getFreeHeap()/getMaxAllocHeap() over time; "
     "look for String concatenation in loops, leaks, buffer overruns."),
    ("ABORT", "error",
     re.compile(r"\babort\(\) was called|assert failed:|assertion .* failed|ESP_ERROR_CHECK failed",
                re.I),
     "Explicit abort/assert. The line above usually names the failing call and esp_err_t."),
    ("DOWNLOAD_MODE", "error",
     re.compile(r"waiting for download|boot:0x[0-9a-f]+ \((DOWNLOAD|UART)|boot mode:\(1,", re.I),
     "Chip booted into the ROM bootloader: GPIO0/BOOT held low or a strapping pin is pulled "
     "wrong. Ask user to release BOOT / check wiring on strapping pins, then reset."),
    ("FLASH_BOOT_ERR", "error",
     re.compile(r"invalid header|flash read err|No bootable app|ota data partition invalid|"
                r"Checksum failure|csum err|image at 0x[0-9a-f]+ has invalid", re.I),
     "Bootloader cannot load the app: wrong flash mode/size/partition table or corrupt flash. "
     "Check board_build.flash_mode/partitions; an erase (pio run -t erase) wipes NVS - ask first."),
    ("I2C_ERR", "warn",
     re.compile(r"i2c.*(timeout|nack|error|fail)|Wire.*(error|timeout)|i2cWrite.*fail", re.I),
     "I2C problem: run an I2C scanner, verify address, SDA/SCL pins, pull-ups (4.7k), 3.3V vs 5V."),
    ("WIFI_ERR", "warn",
     re.compile(r"WiFi.*(fail|disconnect|timeout|lost)|wifi:.*(fail|reason)|"
                r"STA_DISCONNECTED|AUTH_FAIL|NO_AP_FOUND|4WAY_HANDSHAKE_TIMEOUT", re.I),
     "Wi-Fi issue: check SSID/password, 2.4 GHz only, RSSI, and print WiFi.status()/reason code."),
    ("IDF_ERROR", "warn",
     re.compile(r"^E \(\d+\) |\[\s*\d+\]\[E\]\["),
     "ESP-IDF / Arduino-ESP32 error log line - read the tag and message."),
    ("USER_ERROR", "warn", re.compile(r"\[(ERR|ERROR|FATAL|FAIL)\]", re.I),
     "Firmware reported its own error marker."),
]

ESP32_RST = re.compile(r"rst:0x([0-9a-f]+)\s*\(([A-Z0-9_]+)\)", re.I)
ESP32_BOOT = re.compile(r"boot:0x([0-9a-f]+)\s*\(([A-Z0-9_]+)\)", re.I)
ESP8266_RST = re.compile(r"rst cause:(\d+),\s*boot mode:\((\d+),\s*(\d+)\)", re.I)
USER_BOOT = re.compile(r"\[BOOT\]")
MEM_HEAP = re.compile(r"\[MEM\].*?\b(?:heap|free)=(\d+)")


def evaluate_checks(lines: list[str], expects: list[str], checks: list[str]) -> list[tuple[bool, str]]:
    """Acceptance criteria.

    expects: regexes that must match at least one line.
    checks:  "REGEX_WITH_ONE_GROUP in MIN..MAX" - every captured number must be in range,
             and at least one must be captured. e.g. r"temp=([-\\d.]+) in 10..40"
    """
    results: list[tuple[bool, str]] = []
    for exp in expects:
        rx = re.compile(exp)
        n = sum(1 for ln in lines if rx.search(ln))
        results.append((n > 0, f"expect /{exp}/: {n} match(es)"))
    for chk in checks:
        if " in " not in chk or ".." not in chk.rsplit(" in ", 1)[1]:
            raise ValueError(f"--check needs 'REGEX in MIN..MAX', got: {chk}")
        pattern, rng = chk.rsplit(" in ", 1)
        lo_s, hi_s = rng.split("..", 1)
        lo, hi = float(lo_s), float(hi_s)
        rx = re.compile(pattern)
        if rx.groups < 1:
            raise ValueError(f"--check regex needs one capture group: {pattern}")
        vals: list[float] = []
        bad: list[str] = []
        for ln in lines:
            m = rx.search(ln)
            if not m:
                continue
            try:
                v = float(m.group(1))
            except (TypeError, ValueError):
                bad.append(str(m.group(1)))
                continue
            vals.append(v)
        out = [v for v in vals if not (lo <= v <= hi)]
        ok = bool(vals) and not out and not bad
        desc = f"check /{pattern}/ in {lo:g}..{hi:g}: n={len(vals)}"
        if vals:
            desc += f" min={min(vals):g} max={max(vals):g}"
        if out:
            desc += f" out_of_range={out[:5]}"
        if bad:
            desc += f" non_numeric={bad[:3]} (e.g. nan -> sensor read failed)"
        results.append((ok, desc))
    return results
PANIC_START = re.compile(r"Guru Meditation|Exception \(\d+\)|abort\(\) was called|"
                         r"Stack canary|>>>stack>>>|assert failed", re.I)

ESP8266_RST_CAUSES = {"0": "undefined", "1": "power-on", "2": "external reset / deep-sleep wake",
                      "3": "software reset", "4": "hardware watchdog", "5": "deep-sleep wake",
                      "6": "SDIO"}


def explain_reset(name: str) -> str:
    n = name.upper()
    if "BROWN" in n:
        return "brownout reset -> power supply problem"
    if "WDT" in n:
        return "watchdog reset -> something blocked the CPU"
    if "DEEPSLEEP" in n:
        return "wake from deep sleep (normal if deep sleep is used)"
    if "POWERON" in n:
        return "power-on (normal)"
    if "USB" in n:
        return "reset via USB (normal after upload/--reset)"
    if "SW" in n:
        return "software reset: esp_restart()/ESP.restart() or panic-handler reboot"
    if "EXT" in n or "RTC_RESET" in n:
        return "external / EN pin reset"
    return "see references/troubleshooting.md"


@dataclass
class Finding:
    tag: str
    severity: str
    first_line: str
    hint: str
    count: int = 1


@dataclass
class Analysis:
    findings: dict[str, Finding] = field(default_factory=dict)
    resets: list[str] = field(default_factory=list)
    user_boot_lines: int = 0
    garbled_lines: int = 0
    long_lines: int = 0
    total_lines: int = 0
    crash_lines: list[str] = field(default_factory=list)
    heap_samples: list[int] = field(default_factory=list)
    _crash_budget: int = 0

    def add(self, tag: str, severity: str, line: str, hint: str) -> None:
        if tag in self.findings:
            self.findings[tag].count += 1
        else:
            self.findings[tag] = Finding(tag, severity, line.strip()[:200], hint)

    def feed(self, line: str) -> bool:
        """Analyse one line. Returns True if it is 'important' (fault/crash context)."""
        self.total_lines += 1
        important = False

        stripped = line.strip()
        if len(stripped) >= 6:
            self.long_lines += 1
            bad = sum(1 for ch in stripped if ch == "�" or (ord(ch) < 32 and ch != "\t"))
            if bad / len(stripped) > 0.3:
                self.garbled_lines += 1

        m = ESP32_RST.search(line)
        if m:
            entry = f"rst:0x{m.group(1)} ({m.group(2)}) -> {explain_reset(m.group(2))}"
            b = ESP32_BOOT.search(line)
            if b:
                entry += f" | boot:0x{b.group(1)} ({b.group(2)})"
            self.resets.append(entry)
            important = True
        m = ESP8266_RST.search(line)
        if m:
            cause = ESP8266_RST_CAUSES.get(m.group(1), "unknown")
            mode = "UART download mode!" if m.group(2) == "1" else "flash boot"
            self.resets.append(f"rst cause:{m.group(1)} ({cause}) | boot mode:({m.group(2)},{m.group(3)}) {mode}")
            important = True
        if USER_BOOT.search(line):
            self.user_boot_lines += 1
        m = MEM_HEAP.search(line)
        if m:
            self.heap_samples.append(int(m.group(1)))

        for tag, sev, pat, hint in FAULTS:
            if pat.search(line):
                self.add(tag, sev, line, hint)
                important = True

        if PANIC_START.search(line):
            self._crash_budget = 60
        if self._crash_budget > 0:
            self._crash_budget -= 1
            self.crash_lines.append(line)
            important = True
        return important

    def heap_trend(self) -> tuple[float, int, int] | None:
        """(percent change first->last quarter, min, last) or None if < 4 samples."""
        s = self.heap_samples
        if len(s) < 4:
            return None
        q = max(1, len(s) // 4)
        first, last = sum(s[:q]) / q, sum(s[-q:]) / q
        if first <= 0:
            return None
        return (last - first) * 100.0 / first, min(s), s[-1]

    def finalize(self, did_reset: bool, sent_any: bool, soak: bool = False) -> None:
        expected = 1 if did_reset else 0
        # In a soak test every reboot after the first boot is a failure.
        loop_threshold = expected + 1 if soak else expected + 2
        if soak and not self.resets and self.user_boot_lines >= loop_threshold:
            self.add("UNEXPECTED_REBOOT", "error", "[BOOT] printed again during soak",
                     "The firmware restarted during the soak test: find the reason before the reboot.")
        if len(self.resets) >= loop_threshold:
            self.add("BOOT_LOOP", "error", self.resets[-1],
                     f"{len(self.resets)} boots seen in one capture. Look at the reset reasons and "
                     "the last lines before each reboot (panic, WDT, brownout).")
            self.findings["BOOT_LOOP"].count = len(self.resets)
        elif not soak and not self.resets and self.user_boot_lines >= loop_threshold:
            self.add("BOOT_LOOP", "error", "[BOOT] printed repeatedly",
                     "Firmware restarted several times (AVR: brownout, stack/RAM overflow, or "
                     "watchdog; check free RAM and power).")
            self.findings["BOOT_LOOP"].count = self.user_boot_lines

        # One garbled ROM line at boot is normal (ESP8266 ROM prints at 74880).
        if self.garbled_lines >= 3 or (self.garbled_lines >= 2 and
                                       self.garbled_lines * 3 >= max(self.long_lines, 1)):
            self.add("GARBLED", "error", f"{self.garbled_lines} garbled line(s)",
                     "Baud mismatch: compare Serial.begin() with monitor_speed/--baud. Also: wrong "
                     "board/F_CPU (8 MHz Pro Mini built as 16 MHz doubles the baud), noisy GND.")
            self.findings["GARBLED"].count = self.garbled_lines

        if self.total_lines == 0:
            hint = ("No output. Check: correct port; Serial.begin() called; board actually running "
                    "(not in bootloader); ESP32-S3/C3 native USB needs -DARDUINO_USB_CDC_ON_BOOT=1; "
                    "native USB boards need while(!Serial) or the boot output is lost; try --reset.")
            if sent_any:
                hint += " Commands were sent but nothing came back."
            self.add("SILENT", "error", "(no lines received)", hint)

        trend = self.heap_trend()
        if trend and trend[0] <= -5.0:
            self.add("MEM_LEAK", "error" if soak else "warn",
                     f"heap {trend[0]:+.1f}% over {len(self.heap_samples)} [MEM] samples "
                     f"(min={trend[1]}, last={trend[2]})",
                     "Free heap keeps falling: leak (new/malloc without free, growing String/"
                     "containers, unclosed client objects). Run longer to confirm it does not plateau.")
        elif soak and len(self.heap_samples) < 4:
            self.add("NO_MEM_SAMPLES", "warn", f"{len(self.heap_samples)} [MEM] line(s)",
                     "Soak test cannot judge memory: print '[MEM] heap=<free>' periodically "
                     "(see firmware_debug_patterns.md) or run longer.")

    @property
    def has_errors(self) -> bool:
        return any(f.severity == "error" for f in self.findings.values())


class ConsolePrinter:
    """Collapse consecutive duplicates and cap console lines; important lines always shown."""

    def __init__(self, max_print: int, log_fh=None):
        self.max_print = max_print
        self.log_fh = log_fh
        self.printed = 0
        self.omitted = 0
        self.tail: deque[str] = deque(maxlen=15)
        self._last_text: str | None = None
        self._repeat = 0

    def _emit(self, s: str, force: bool) -> None:
        if force or self.max_print <= 0 or self.printed < self.max_print:
            print(s, flush=True)
            self.printed += 1
        else:
            self.omitted += 1
            self.tail.append(s)

    def _flush_repeat(self) -> None:
        if self._repeat:
            self._emit(f"          ... previous line repeated {self._repeat} more time(s)", False)
            self._repeat = 0

    def line(self, ts: float, text: str, important: bool) -> None:
        formatted = f"[{ts:7.2f}s] {text}"
        if self.log_fh:
            self.log_fh.write(formatted + "\n")
        if text == self._last_text and not important:
            self._repeat += 1
            return
        self._flush_repeat()
        self._last_text = text
        self._emit(formatted, important)

    def note(self, text: str) -> None:
        if self.log_fh:
            self.log_fh.write(text + "\n")
        print(text, flush=True)

    def close(self, log_path: str | None) -> None:
        self._flush_repeat()
        if self.omitted:
            where = f" (full log: {log_path})" if log_path else ""
            print(f"[CAPTURE] ... {self.omitted} line(s) omitted from console{where}; last lines:")
            for s in self.tail:
                print(s)


# ---------------------------------------------------------------------------
# Serial plumbing
# ---------------------------------------------------------------------------

def _set_rts(ser, state: bool) -> None:
    ser.rts = state
    ser.dtr = ser.dtr  # Windows usbser.sys: force the control-line update (esptool workaround)


def do_reset(ser, mode: str) -> str:
    if mode == "esp":
        ser.dtr = False
        _set_rts(ser, True)    # EN low
        time.sleep(0.12)
        _set_rts(ser, False)   # EN high, GPIO0 stays high -> normal boot
        return "ESP auto-reset (RTS->EN, DTR kept released so GPIO0 stays high)"
    if mode == "dtr":
        ser.dtr = False
        time.sleep(0.05)
        ser.dtr = True         # falling edge through the 100nF cap -> AVR reset
        time.sleep(0.1)
        ser.dtr = False
        return "DTR pulse (classic Arduino auto-reset)"
    return "no reset"


def resolve_reset_mode(requested: str, port_family: str, project_family: str) -> tuple[str, str]:
    if requested != "auto":
        return requested, ""
    fam = project_family if project_family != "unknown" else port_family
    if fam == "esp":
        return "esp", ""
    if fam == "avr":
        return "dtr", ""
    if fam in ("native", "stm32", "probe"):
        return "none", ("native-USB / VCP board: cannot hard-reset via DTR/RTS. Ask the user to "
                        "press RESET, or capture right after upload (upload already resets).")
    # ambiguous (CH340/FTDI w/o platformio.ini): ESP sequence is harmless on AVR (DTR untouched)
    return "esp", "board family unknown: used ESP reset sequence; if no boot output, retry with --reset-mode dtr."


def open_port(port: str, baud: int, wait_port: float, auto: bool):
    import serial  # lazy

    deadline = time.monotonic() + max(wait_port, 0)
    last_exc: Exception | None = None
    announced = False
    while True:
        target = port
        if auto:
            cands = C.board_candidates(C.scan_ports())
            target = cands[0].device if cands else None
        if target:
            try:
                if "://" in target:
                    ser = serial.serial_for_url(target, do_not_open=True)
                else:
                    ser = serial.Serial()
                    ser.port = target
                ser.baudrate = baud
                ser.timeout = 0.05
                ser.dtr = False   # do not trigger AVR auto-reset / ESP download mode on open
                ser.rts = False
                ser.open()
                return ser, target
            except (serial.SerialException, OSError) as exc:
                last_exc = exc
        if time.monotonic() >= deadline:
            msg = str(last_exc) if last_exc else "no USB board port found"
            low = msg.lower()
            if "access is denied" in low or "permission" in low or "busy" in low or "errno 13" in low:
                msg += (" -> port is held by another program (Arduino IDE Serial Monitor, "
                        "pio device monitor, another capture) or (Linux) user not in dialout group.")
            elif "could not open" in low or "filenotfound" in low or "no such file" in low:
                msg += " -> port vanished: board unplugged, re-enumerating, or wrong COM number."
            raise RuntimeError(f"Could not open {target or port}: {msg}")
        if not announced and wait_port > 0:
            print(f"[CAPTURE] Waiting up to {wait_port:.0f}s for port {target or '(auto)'}...", flush=True)
            announced = True
        time.sleep(0.25)


@dataclass
class CaptureResult:
    port: str
    baud: int
    elapsed: float
    lines: list[str]
    analysis: Analysis
    matched_until: bool
    log_path: str | None
    reset_note: str
    checks: list[tuple[bool, str]] = field(default_factory=list)
    soak: bool = False

    @property
    def failed(self) -> bool:
        return self.analysis.has_errors or any(not ok for ok, _ in self.checks)


def capture(port: str = "auto", baud: int | None = None, duration: float = 10.0,
            reset_mode: str = "none", until: str | None = None, tail_after_match: float = 1.5,
            sends: list[str] | None = None, send_delay: float = 1.5, eol: str = "\n",
            log_path: str | None = None, max_print: int = 300, wait_port: float = 0.0,
            env: str | None = None, expects: list[str] | None = None,
            checks: list[str] | None = None, soak: bool = False) -> CaptureResult:
    sends = sends or []
    expects, checks = expects or [], checks or []
    evaluate_checks([], expects, checks)  # validate syntax before touching the port
    if soak:
        until = None  # a soak test always runs the full duration
    project = C.load_pio_project()
    if env is None and project:
        env = project.resolve_env(None)[0]
    baud = baud or C.monitor_speed(project, env)
    if baud == 1200:
        raise ValueError("Refusing 1200 baud: it is the 'touch' that puts native-USB boards into bootloader.")

    auto = port.lower() == "auto"
    port_family = "unknown"
    if auto:
        cands = C.board_candidates(C.scan_ports())
        if len(cands) > 1:
            print("[CAPTURE] WARNING: several board ports: "
                  + ", ".join(f"{c.device}({c.family})" for c in cands)
                  + f" -> using {cands[0].device}. Pass --port to be explicit.", flush=True)
        if cands:
            port_family = cands[0].family
    else:
        try:
            for p in C.scan_ports():
                if p.device.lower() == port.lower():
                    port_family = p.family
        except Exception:
            pass
    project_family = project.family(env) if (project and env) else "unknown"
    mode, mode_note = resolve_reset_mode(reset_mode, port_family, project_family) \
        if reset_mode != "none" else ("none", "")

    until_re = re.compile(until) if until else None
    log_fh = None
    if log_path:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        log_fh = open(log_path, "w", encoding="utf-8", errors="replace")

    printer = ConsolePrinter(max_print, log_fh)
    analysis = Analysis()
    lines: list[str] = []
    matched = False
    stop_at = None
    ser = None
    start = time.monotonic()
    reset_note = ""
    try:
        ser, port = open_port(port, baud, wait_port, auto)
        printer.note(f"[CAPTURE] {port} @ {baud} baud, max {duration:.1f}s"
                     + (f", until /{until}/" if until else "")
                     + (f", env={env}" if env else ""))
        if mode != "none":
            reset_note = do_reset(ser, mode)
            printer.note(f"[CAPTURE] Reset: {reset_note}")
        if mode_note:
            printer.note(f"[CAPTURE] Note: {mode_note}")

        start = time.monotonic()
        end_time = start + duration
        sent = False
        buf = bytearray()
        last_rx = start

        def handle(text: str) -> None:
            nonlocal matched, stop_at
            ts = time.monotonic() - start
            important = analysis.feed(text)
            printer.line(ts, text, important)
            lines.append(text)
            if until_re and not matched and until_re.search(text):
                matched = True
                stop_at = time.monotonic() + tail_after_match

        while True:
            now = time.monotonic()
            if now >= end_time or (stop_at is not None and now >= stop_at):
                break
            if sends and not sent and (now - start) >= send_delay:
                for cmd in sends:
                    ser.write((cmd + eol).encode("utf-8"))
                    ser.flush()
                    printer.note(f"[{time.monotonic() - start:7.2f}s] >>> TX: {cmd}")
                    time.sleep(0.2)
                sent = True

            chunk = ser.read(ser.in_waiting or 1)
            if chunk:
                last_rx = time.monotonic()
                buf.extend(chunk)
                while b"\n" in buf:
                    raw, _, rest = buf.partition(b"\n")
                    buf = bytearray(rest)
                    handle(raw.decode("utf-8", errors="replace").rstrip("\r"))
            elif buf and time.monotonic() - last_rx > 0.5:
                # Prompt without newline (e.g. "> "): flush it so --until can match.
                handle(buf.decode("utf-8", errors="replace").rstrip("\r"))
                buf = bytearray()

        if buf:
            handle(buf.decode("utf-8", errors="replace").rstrip("\r"))
        analysis.finalize(did_reset=mode != "none", sent_any=bool(sends), soak=soak)
    except KeyboardInterrupt:
        print("\n[CAPTURE] Interrupted.")
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        printer.close(log_path)
        if log_fh is not None:
            log_fh.close()

    return CaptureResult(port, baud, time.monotonic() - start, lines, analysis, matched,
                         log_path, reset_note, evaluate_checks(lines, expects, checks), soak)


def print_summary(res: CaptureResult, until: str | None) -> None:
    a = res.analysis
    print("-" * 64)
    print(f"[SUMMARY] port={res.port} baud={res.baud} elapsed={res.elapsed:.1f}s "
          f"lines={len(res.lines)} boots_seen={len(a.resets)} port_released=yes")
    for r in a.resets[-4:]:
        print(f"[RESET]   {r}")
    if until:
        print(f"[SUMMARY] --until /{until}/: {'MATCHED' if res.matched_until else 'not seen'}")
    order = {"error": 0, "warn": 1, "info": 2}
    for f in sorted(a.findings.values(), key=lambda f: order.get(f.severity, 3)):
        label = "FAULT" if f.severity == "error" else "WARN "
        print(f"[{label}]  {f.tag} x{f.count}: \"{f.first_line}\"")
        print(f"          hint: {f.hint}")
    if not a.findings:
        print("[SUMMARY] No faults detected.")
    trend = a.heap_trend()
    if trend:
        print(f"[MEMORY]  heap trend {trend[0]:+.1f}% over {len(a.heap_samples)} samples, "
              f"min={trend[1]} last={trend[2]}")
    for ok, desc in res.checks:
        print(f"[CHECK]   {'PASS' if ok else 'FAIL'} {desc}")
    if res.soak:
        verdict = "PASS" if not res.failed else "FAIL"
        print(f"[SOAK]    {verdict}: {res.elapsed:.0f}s, boots={len(a.resets) or a.user_boot_lines}")
    if res.log_path:
        print(f"[SUMMARY] log: {Path(res.log_path).resolve()}")


def default_log_path() -> str | None:
    if (Path.cwd() / "platformio.ini").is_file():
        return str(C.skill_log_dir() / "serial_last.log")
    return None


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description="Bounded serial capture with fault analysis.")
    ap.add_argument("--port", default="auto", help="COMx, /dev/ttyUSB0, loop://, or 'auto' (default)")
    ap.add_argument("--baud", type=int, default=None, help="default: monitor_speed of env, else 115200")
    ap.add_argument("--env", default=None, help="PlatformIO env (for baud, reset mode, ELF)")
    ap.add_argument("--duration", type=float, default=10.0, help="max seconds (default 10)")
    ap.add_argument("--reset", action="store_true", help="reset board before capture (mode: --reset-mode)")
    ap.add_argument("--reset-mode", choices=["auto", "esp", "dtr", "none"], default="auto")
    ap.add_argument("--until", default=None, help="regex: stop early when a line matches")
    ap.add_argument("--tail-after-match", type=float, default=1.5)
    ap.add_argument("--send", action="append", default=[], help="command to send (repeatable)")
    ap.add_argument("--send-delay", type=float, default=1.5)
    ap.add_argument("--line-ending", choices=["nl", "crlf", "cr", "none"], default="nl")
    ap.add_argument("--log", default=None,
                    help="log file (default: .pio/skill-logs/serial_last.log inside a PIO project)")
    ap.add_argument("--max-print", type=int, default=300,
                    help="max normal lines echoed to console (faults always shown; 0 = unlimited)")
    ap.add_argument("--wait-port", type=float, default=3.0,
                    help="seconds to wait for the port to (re)appear (default 3)")
    ap.add_argument("--decode", action="store_true", help="auto-decode backtrace if a crash is seen")
    ap.add_argument("--expect", action="append", default=[],
                    help="regex that must appear at least once (repeatable)")
    ap.add_argument("--check", action="append", default=[],
                    help="'REGEX_WITH_GROUP in MIN..MAX' numeric range check (repeatable)")
    ap.add_argument("--soak", action="store_true",
                    help="soak test: full duration, any reboot or heap decline fails")
    args = ap.parse_args()

    eol = {"nl": "\n", "crlf": "\r\n", "cr": "\r", "none": ""}[args.line_ending]
    try:
        res = capture(port=args.port, baud=args.baud, duration=args.duration,
                      reset_mode=args.reset_mode if args.reset else "none",
                      until=args.until, tail_after_match=args.tail_after_match,
                      sends=args.send, send_delay=args.send_delay, eol=eol,
                      log_path=args.log or default_log_path(), max_print=args.max_print,
                      wait_port=args.wait_port, env=args.env, expects=args.expect,
                      checks=args.check, soak=args.soak)
    except re.error as exc:
        print(f"ERROR: bad regex (--until/--expect/--check): {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except ImportError:
        print("ERROR: pyserial missing. Run: python -m pip install pyserial", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3

    print_summary(res, args.until)
    if args.decode and res.analysis.crash_lines:
        import decode_backtrace as D
        print("-" * 64)
        D.decode_and_print("\n".join(res.analysis.crash_lines), env=args.env, elf=None,
                           log_mtime=None)
    return 4 if res.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
