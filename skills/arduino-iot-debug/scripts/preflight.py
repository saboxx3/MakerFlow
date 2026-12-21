#!/usr/bin/env python3
"""
One-call environment + project check. Run once at the start of a session instead of
probing tools one by one. Prints [OK]/[WARN]/[FAIL] lines and a final RESULT line.

Exit code: 0 ready, 1 warnings only, 2 blocking problem.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-ports", action="store_true", help="skip USB port scan")
    args = ap.parse_args()

    fails, warns = 0, 0

    def ok(msg):
        print(f"[OK]   {msg}")

    def warn(msg):
        nonlocal warns
        warns += 1
        print(f"[WARN] {msg}")

    def fail(msg):
        nonlocal fails
        fails += 1
        print(f"[FAIL] {msg}")

    v = sys.version_info
    (ok if v >= (3, 9) else fail)(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")

    try:
        import serial
        ok(f"pyserial {serial.__version__}")
        have_serial = True
    except ImportError:
        fail("pyserial missing -> python -m pip install pyserial")
        have_serial = False

    pio = C.find_pio()
    if pio:
        try:
            out = subprocess.run(pio + ["--version"], capture_output=True, text=True, timeout=60)
            ok(f"PlatformIO: {out.stdout.strip() or out.stderr.strip()} ({' '.join(pio)})")
        except Exception as exc:
            warn(f"PlatformIO found but '--version' failed: {exc}")
    else:
        fail("PlatformIO missing -> python -m pip install -U platformio")

    project = C.load_pio_project()
    if not project:
        warn("no platformio.ini in current directory (create one from references/platformio_templates.md)")
    else:
        default, err = project.resolve_env(None)
        ok(f"platformio.ini: envs={project.envs} default={default or '-'}")
        if err:
            warn(err)
        bauds = C.detect_serial_begin(project.path.parent)
        for env in project.envs:
            board = project.get(env, "board") or "?"
            plat = project.get(env, "platform") or "?"
            ms = project.get(env, "monitor_speed")
            fam = project.family(env)
            elf = C.find_elf(env)
            age = ""
            if elf:
                mins = (time.time() - elf.stat().st_mtime) / 60
                age = f", ELF {mins:.0f} min old"
            print(f"       env:{env:<16} board={board:<22} platform={plat:<20} family={fam:<7} "
                  f"monitor_speed={ms or '(unset)'}{age}")
            if not ms:
                warn(f"env:{env} has no monitor_speed (PlatformIO default is 9600) - set it to the "
                     "Serial.begin() baud")
            elif ms.isdigit() and bauds and int(ms) not in bauds:
                warn(f"env:{env} monitor_speed={ms} but Serial.begin uses {sorted(bauds)} -> garbled output")
            if plat.strip() in ("espressif32",) and "@" not in plat:
                print("       note: unpinned 'espressif32' = Arduino-ESP32 core 2.x. Core 3.x APIs "
                      "need the pioarduino platform (see platformio_templates.md).")
        if len(bauds) > 1:
            warn(f"several Serial.begin() bauds in src: {sorted(bauds)}")
        if not (project.path.parent / "src").is_dir():
            warn("no src/ directory - PlatformIO compiles src/*.cpp (rename .ino or set src_dir)")
        for env in project.envs:
            spec = project.get(env, "platform")
            if spec and not C.platform_installed(spec):
                warn(f"env:{env}: platform '{C.platform_name(spec)}' not downloaded yet - first build "
                     "downloads toolchains (ESP32: GBs, many minutes). Prefetch: setup_env.py --install")

    for issue in C.environment_issues():
        (fail if issue.level == "fail" else warn)(f"{issue.message} -> {issue.fix}")

    if have_serial and not args.no_ports:
        boards = C.board_candidates(C.scan_ports())
        if not boards:
            warn("no USB board detected (OK for --build-only work)")
        for b in boards:
            ok(f"board port {b.device} [{b.family}] {b.hint}")
        if len(boards) > 1:
            warn("several boards connected -> always pass --port explicitly")
        for d in C.windows_driver_problems():
            fail(f"USB device without working driver: {d.name} (code {d.code}) -> {d.explain()}")

    if fails:
        print(f"RESULT: NOT READY ({fails} blocking, {warns} warning(s))")
        return 2
    print(f"RESULT: READY ({warns} warning(s))")
    return 1 if warns else 0


if __name__ == "__main__":
    raise SystemExit(main())
