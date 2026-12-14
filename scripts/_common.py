#!/usr/bin/env python3
"""
Shared helpers for the arduino-iot-debug skill scripts.

Pure-Python logic (no pyserial needed) lives here so it can be unit-tested
offline: board/port ranking, platformio.ini parsing, PlatformIO CLI discovery,
ELF architecture detection.
"""

from __future__ import annotations

import configparser
import os
import re
import shutil
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# USB vendor knowledge
# ---------------------------------------------------------------------------

# vid -> (human hint, family). family drives reset strategy and port ranking.
USB_VENDORS: dict[int, tuple[str, str]] = {
    0x303A: ("Espressif native USB (ESP32-S2/S3/C3/C6/H2)", "esp"),
    0x10C4: ("Silicon Labs CP210x (ESP32/ESP8266 dev boards)", "esp"),
    0x1A86: ("WCH CH340/CH341/CH9102 (Arduino clones / ESP32 boards)", "ambiguous"),
    0x0403: ("FTDI FT232 (Arduino / USB-UART adapters)", "ambiguous"),
    0x2341: ("Arduino official", "avr"),
    0x2A03: ("Arduino.org", "avr"),
    0x1B4F: ("SparkFun", "ambiguous"),
    0x2E8A: ("Raspberry Pi RP2040/RP2350 (native USB)", "native"),
    0x0483: ("STMicroelectronics (STM32 / ST-Link VCP)", "stm32"),
    0x16C0: ("Teensy / V-USB", "native"),
    0x239A: ("Adafruit", "native"),
    0x1366: ("SEGGER J-Link VCP", "probe"),
    0x067B: ("Prolific PL2303 (USB-UART adapters)", "ambiguous"),
    0x0D28: ("ARM DAPLink / mbed VCP", "probe"),
}

# Arduino boards whose USB is native (ATmega32U4 / SAMD / RA4M1): the CDC port
# disappears on reset, and opening at 1200 baud enters the bootloader.
NATIVE_USB_PIDS = {
    (0x2341, 0x8036), (0x2341, 0x0036),  # Leonardo
    (0x2341, 0x8037), (0x2341, 0x0037),  # Micro
    (0x2341, 0x804D), (0x2341, 0x004D),  # Zero
    (0x2341, 0x8057), (0x2341, 0x0057),  # Nano 33 IoT
}

# ESP32-S3/C3/C6 USB-Serial-JTAG peripheral (hardware CDC, resets via RTS ok).
ESP_USB_JTAG = (0x303A, 0x1001)


@dataclass
class PortInfo:
    device: str
    description: str = ""
    hwid: str = ""
    vid: int | None = None
    pid: int | None = None
    serial_number: str | None = None
    kind: str = "OTHER"         # MCU/USB, USB-SERIAL, BLUETOOTH, OTHER
    family: str = "unknown"     # esp, avr, native, stm32, probe, ambiguous, unknown
    hint: str = ""
    score: int = 0

    @property
    def vid_pid(self) -> str:
        if self.vid is None or self.pid is None:
            return "----:----"
        return f"{self.vid:04X}:{self.pid:04X}"

    def to_dict(self) -> dict:
        return {
            "device": self.device, "kind": self.kind, "family": self.family,
            "vid_pid": self.vid_pid, "serial_number": self.serial_number,
            "hint": self.hint, "description": self.description,
        }


def is_bluetooth(description: str, hwid: str) -> bool:
    d, h = (description or "").lower(), (hwid or "").lower()
    return "bluetooth" in d or "bthenum" in h or "rfcomm" in h


def classify_port(device: str, description: str, hwid: str,
                  vid: int | None, pid: int | None,
                  serial_number: str | None = None) -> PortInfo:
    info = PortInfo(device=device, description=description or "", hwid=hwid or "",
                    vid=vid, pid=pid, serial_number=serial_number)
    if is_bluetooth(info.description, info.hwid):
        info.kind, info.hint, info.score = "BLUETOOTH", f"[IGNORE] {info.description}", -100
        return info
    if vid is None:
        info.kind, info.hint, info.score = "OTHER", info.description or "Unknown", -50
        return info
    if vid in USB_VENDORS:
        hint, family = USB_VENDORS[vid]
        if (vid, pid) in NATIVE_USB_PIDS:
            family = "native"
        info.kind, info.family, info.score = "MCU/USB", family, 100
        info.hint = f"{hint} | {info.description}"
        if family == "probe":
            info.score = 40  # debug probe VCP: usable but rarely the target console
    else:
        info.kind, info.family, info.score = "USB-SERIAL", "unknown", 50
        info.hint = info.description or "Unknown USB serial"
    return info


def natural_port_key(device: str):
    """Sort COM3 before COM10 and ttyUSB2 before ttyUSB10."""
    head = device.rstrip("0123456789")
    tail = device[len(head):]
    return (head, int(tail) if tail else -1)


def scan_ports() -> list[PortInfo]:
    import serial.tools.list_ports  # lazy: keeps this module importable w/o pyserial
    out = []
    for p in serial.tools.list_ports.comports():
        out.append(classify_port(p.device, p.description, p.hwid, p.vid, p.pid,
                                 getattr(p, "serial_number", None)))
    out.sort(key=lambda i: (-i.score, natural_port_key(i.device)))
    return out


def board_candidates(ports: list[PortInfo]) -> list[PortInfo]:
    return [p for p in ports if p.score > 0]


# ---------------------------------------------------------------------------
# platformio.ini
# ---------------------------------------------------------------------------

@dataclass
class PioProject:
    path: Path
    cfg: configparser.ConfigParser
    envs: list[str] = field(default_factory=list)
    default_envs: list[str] = field(default_factory=list)

    def get(self, env: str, key: str, default: str | None = None) -> str | None:
        seen = set()
        section = f"env:{env}"
        while section and section not in seen:
            seen.add(section)
            if self.cfg.has_section(section) and self.cfg.has_option(section, key):
                return self.cfg.get(section, key).strip()
            ext = None
            if self.cfg.has_section(section) and self.cfg.has_option(section, "extends"):
                ext = self.cfg.get(section, "extends").split(",")[0].strip()
            section = ext
        if self.cfg.has_section("env") and self.cfg.has_option("env", key):
            return self.cfg.get("env", key).strip()
        return default

    def resolve_env(self, env: str | None) -> tuple[str | None, str | None]:
        """Return (env, error). Refuses to guess when several envs are possible."""
        if env:
            if env not in self.envs:
                return None, f"env '{env}' not in platformio.ini (have: {', '.join(self.envs) or 'none'})"
            return env, None
        if len(self.default_envs) == 1:
            return self.default_envs[0], None
        if len(self.envs) == 1:
            return self.envs[0], None
        if not self.envs:
            return None, "platformio.ini has no [env:...] sections"
        return None, ("several environments and no single default_envs; pass --env "
                      f"(one of: {', '.join(self.envs)})")

    def family(self, env: str) -> str:
        plat = (self.get(env, "platform") or "").lower()
        if "espressif" in plat or "pioarduino" in plat:
            return "esp"
        if "atmelavr" in plat:
            return "avr"
        if "megaavr" in plat:
            return "native"  # Nano Every / UNO WiFi R2: no DTR auto-reset, 1200-baud touch
        if "raspberrypi" in plat or "rp2040" in plat or "teensy" in plat or "atmelsam" in plat:
            return "native"
        if "ststm32" in plat:
            return "stm32"
        return "unknown"


def load_pio_project(start: Path | None = None) -> PioProject | None:
    root = (start or Path.cwd()).resolve()
    ini = root / "platformio.ini"
    if not ini.is_file():
        return None
    cfg = configparser.ConfigParser(interpolation=None, strict=False,
                                    inline_comment_prefixes=(";",))
    cfg.optionxform = str  # keep key case
    try:
        cfg.read(ini, encoding="utf-8")
    except configparser.Error:
        return None
    envs = [s[4:] for s in cfg.sections() if s.startswith("env:")]
    defaults: list[str] = []
    if cfg.has_option("platformio", "default_envs"):
        raw = cfg.get("platformio", "default_envs")
        defaults = [e.strip() for e in raw.replace("\n", ",").split(",") if e.strip()]
    return PioProject(path=ini, cfg=cfg, envs=envs, default_envs=defaults)


SERIAL_BEGIN_RE = re.compile(r"\bSerial(?:USB)?\s*\.\s*begin\s*\(\s*(\d{3,7})")
SOURCE_EXTS = {".c", ".cpp", ".cc", ".h", ".hpp", ".ino"}


def detect_serial_begin(root: Path | None = None) -> set[int]:
    """Baud rates passed to Serial.begin() in src/ (and *.ino at the root)."""
    base = root or Path.cwd()
    found: set[int] = set()
    files = list((base / "src").rglob("*")) if (base / "src").is_dir() else []
    files += list(base.glob("*.ino"))
    for f in files[:400]:
        if f.suffix.lower() in SOURCE_EXTS and f.is_file():
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            found.update(int(b) for b in SERIAL_BEGIN_RE.findall(text))
    return found


def monitor_speed(project: PioProject | None, env: str | None) -> int:
    """monitor_speed of the env; else the single Serial.begin() baud in src; else 115200."""
    if project:
        env = env or project.resolve_env(None)[0]
        if env:
            val = project.get(env, "monitor_speed")
            if val and val.isdigit():
                return int(val)
        bauds = detect_serial_begin(project.path.parent)
        if len(bauds) == 1:
            return next(iter(bauds))
    return 115200


# ---------------------------------------------------------------------------
# PlatformIO CLI discovery
# ---------------------------------------------------------------------------

def find_pio() -> list[str] | None:
    """Return the argv prefix to run PlatformIO, or None if not installed."""
    for name in ("pio", "platformio"):
        exe = shutil.which(name)
        if exe:
            return [exe]
    penv = pio_core_dir() / "penv"
    for cand in (penv / "Scripts" / "pio.exe", penv / "bin" / "pio"):
        if cand.is_file():
            return [str(cand)]
    try:
        import importlib.util
        if importlib.util.find_spec("platformio") is not None:
            return [sys.executable, "-m", "platformio"]
    except Exception:
        pass
    return None


def pio_core_dir() -> Path:
    """PlatformIO core dir (toolchains, platforms, penv); honours PLATFORMIO_CORE_DIR."""
    env = os.environ.get("PLATFORMIO_CORE_DIR")
    return Path(env) if env else Path.home() / ".platformio"


def platform_name(spec: str | None) -> str:
    """'espressif32@^6.9.0' -> 'espressif32'; '.../platform-raspberrypi.git' -> 'raspberrypi'."""
    if not spec:
        return ""
    s = spec.strip()
    if "://" in s:
        base = s.rstrip("/").rsplit("/", 1)[-1]
        for suffix in (".git", ".zip", ".tar.gz"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
        return base[len("platform-"):] if base.startswith("platform-") else base
    return s.split("@")[0].split("/")[-1]   # "platformio/espressif32@^6" -> "espressif32"


def platform_installed(spec: str | None, core: Path | None = None) -> bool:
    name = platform_name(spec)
    plat_dir = (core or pio_core_dir()) / "platforms"
    if not name or not plat_dir.is_dir():
        return False
    return any(p.name == name or p.name.startswith(name + "@") for p in plat_dir.iterdir())


# ---------------------------------------------------------------------------
# Host environment checks (read-only; never changes system settings)
# ---------------------------------------------------------------------------

# Windows Device Manager error codes most seen with USB-serial adapters
PNP_CODES = {
    1: "device not configured (driver missing)",
    10: "device cannot start (wrong/counterfeit-chip driver, e.g. old PL2303/CH340 driver)",
    22: "device disabled in Device Manager",
    28: "driver not installed",
    31: "driver failed to load",
    43: "device reported a problem (bad/charge-only cable, board crashing USB, power)",
    45: "device not connected (stale entry)",
}

DRIVER_HINTS = {
    0x1A86: "WCH CH340/CH341/CH9102 driver (wch-ic.com, 'CH341SER')",
    0x10C4: "Silicon Labs CP210x VCP driver (silabs.com)",
    0x0403: "FTDI VCP driver (ftdichip.com)",
    0x067B: "Prolific PL2303 driver (prolific.com.tw); many cheap 'PL2303' chips are clones",
}

_VIDPID = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.I)


@dataclass
class DriverProblem:
    name: str
    device_id: str
    code: int
    vid: int | None
    pid: int | None

    def explain(self) -> str:
        what = PNP_CODES.get(self.code, f"Device Manager error code {self.code}")
        fix = DRIVER_HINTS.get(self.vid or -1, "")
        if (self.vid, self.pid) == (0x0000, 0x0002) or "descriptor" in self.name.lower():
            return ("USB device descriptor request failed -> charge-only/broken cable, "
                    "bad USB port, or board not powering up. Try another data cable/port.")
        return what + (f" -> install {fix}" if fix and self.code in (1, 10, 28, 31) else "")


def parse_pnp_json(text: str) -> list[DriverProblem]:
    """Parse `Get-CimInstance Win32_PnPEntity | ConvertTo-Json` output (object or list)."""
    import json
    text = (text or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data:
        dev_id = str(d.get("DeviceID") or "")
        code = int(d.get("ConfigManagerErrorCode") or 0)
        if code == 0 or not dev_id.upper().startswith(("USB\\", "FTDIBUS\\", "USBSTOR\\")):
            continue
        m = _VIDPID.search(dev_id)
        vid, pid = (int(m.group(1), 16), int(m.group(2), 16)) if m else (None, None)
        name = str(d.get("Name") or "Unknown device")
        relevant = (vid in USB_VENDORS or vid in DRIVER_HINTS or (vid, pid) == (0, 2)
                    or "serial" in name.lower() or "uart" in name.lower()
                    or "descriptor" in name.lower())
        if relevant:
            out.append(DriverProblem(name, dev_id, code, vid, pid))
    return out


def windows_driver_problems(timeout: float = 20.0) -> list[DriverProblem]:
    if os.name != "nt":
        return []
    import subprocess
    ps = ("Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode <> 0' | "
          "Select-Object Name,DeviceID,ConfigManagerErrorCode | ConvertTo-Json -Compress")
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=timeout)
    except Exception:
        return []
    return parse_pnp_json(res.stdout)


@dataclass
class EnvIssue:
    level: str   # "warn" | "fail"
    message: str
    fix: str


def environment_issues(project_dir: Path | None = None, core: Path | None = None,
                       platform: str | None = None) -> list[EnvIssue]:
    """Host problems that make builds/uploads fail in confusing ways. Read-only."""
    platform = platform or sys.platform
    issues: list[EnvIssue] = []
    proj = (project_dir or Path.cwd()).resolve()
    core = core or pio_core_dir()
    proj_s = str(proj)

    if "onedrive" in proj_s.lower() or "dropbox" in proj_s.lower() or "icloud" in proj_s.lower():
        issues.append(EnvIssue("warn", f"project is inside a synced folder: {proj_s}",
                               "Sync of .pio/ (thousands of build files) slows builds and locks "
                               "files. Move the project to e.g. C:\\dev\\<name>, or exclude .pio "
                               "from sync."))
    if platform.startswith("win"):
        if len(proj_s) > 80:
            issues.append(EnvIssue("warn", f"long project path ({len(proj_s)} chars)",
                                   "ESP32 builds create deep object paths; Windows' 260-char limit "
                                   "can break them. Use a short path (C:\\dev\\x) or enable "
                                   "LongPathsEnabled (admin, user's decision)."))
        try:
            str(core).encode("ascii")
        except UnicodeEncodeError:
            issues.append(EnvIssue("fail", f"PlatformIO core dir has non-ASCII characters: {core}",
                                   "Toolchains break on non-ASCII paths. Set the user environment "
                                   "variable PLATFORMIO_CORE_DIR=C:\\.platformio and reinstall."))
        if " " in str(core):
            issues.append(EnvIssue("warn", f"PlatformIO core dir contains spaces: {core}",
                                   "Some toolchains mishandle spaces; PLATFORMIO_CORE_DIR=C:\\.platformio "
                                   "avoids it."))
    if platform.startswith("linux"):
        try:
            import grp
            names = {grp.getgrgid(g).gr_name for g in os.getgroups()}
            if not names & {"dialout", "uucp", "plugdev"}:
                issues.append(EnvIssue("fail", "user is not in the 'dialout' (or 'uucp') group",
                                       "sudo usermod -aG dialout $USER  (then log out/in)"))
        except Exception:
            pass
        if not any(Path(p).is_file() for p in ("/etc/udev/rules.d/99-platformio-udev.rules",
                                                 "/lib/udev/rules.d/99-platformio-udev.rules")):
            issues.append(EnvIssue("warn", "PlatformIO udev rules not installed",
                                   "curl -fsSL https://raw.githubusercontent.com/platformio/platformio-core/"
                                   "develop/platformio/assets/system/99-platformio-udev.rules | "
                                   "sudo tee /etc/udev/rules.d/99-platformio-udev.rules && "
                                   "sudo udevadm control --reload-rules && sudo udevadm trigger"))
        if shutil.which("brltty"):
            issues.append(EnvIssue("warn", "brltty is installed",
                                   "On Ubuntu it grabs CH340/CH341 adapters (port appears then "
                                   "vanishes). If the user has no braille display: sudo apt remove brltty"))
    try:
        probe = core if core.exists() else Path.home()
        free_gb = shutil.disk_usage(probe).free / 1e9
        if free_gb < 5:
            issues.append(EnvIssue("warn", f"only {free_gb:.1f} GB free on the PlatformIO drive",
                                   "ESP32 toolchains+framework need ~2-4 GB; free space or move "
                                   "PLATFORMIO_CORE_DIR."))
    except OSError:
        pass
    return issues


# ---------------------------------------------------------------------------
# ELF helpers
# ---------------------------------------------------------------------------

EM_XTENSA = 94
EM_RISCV = 243
EM_ARM = 40
EM_AVR = 83


def elf_machine(path: Path) -> int | None:
    try:
        with open(path, "rb") as fh:
            head = fh.read(20)
    except OSError:
        return None
    if len(head) < 20 or head[:4] != b"\x7fELF":
        return None
    endian = "<" if head[5] == 1 else ">"
    return struct.unpack(endian + "H", head[18:20])[0]


def find_elf(env: str | None, root: Path | None = None) -> Path | None:
    build = (root or Path.cwd()) / ".pio" / "build"
    if not build.is_dir():
        return None
    if env:
        cand = build / env / "firmware.elf"
        return cand if cand.is_file() else None
    elfs = sorted(build.glob("*/firmware.elf"), key=lambda p: p.stat().st_mtime, reverse=True)
    return elfs[0] if elfs else None


def skill_log_dir(root: Path | None = None) -> Path:
    d = (root or Path.cwd()) / ".pio" / "skill-logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def configure_stdout() -> None:
    """Avoid UnicodeEncodeError on Windows consoles with legacy code pages."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
