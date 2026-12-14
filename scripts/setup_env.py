#!/usr/bin/env python3
"""
First-time development-environment setup and diagnosis.

Default (no --install): read-only check. Prints [OK]/[WARN]/[FAIL] with a [FIX] line for
every problem: Python, pyserial, PlatformIO, host pitfalls (synced folders, long or
non-ASCII paths, Linux dialout/udev/brltty, disk space), USB-serial driver problems
(Windows Device Manager error codes), connected boards, and whether the board's
platform/toolchain is already downloaded.

--install: performs ONLY user-space installs, after the user agreed:
  * pyserial into the current Python (pip)
  * PlatformIO into its own venv at <core>/penv (same layout as the official installer)
  * platform + toolchain + framework + lib_deps prefetch (`pio pkg install`) for the
    project env, or for --board without a project
It never installs drivers, edits the registry/PATH, changes groups, or uses sudo -
those are printed as [FIX] steps for the user.

Exit code: 0 ready, 1 warnings only, 2 blocking problem remains.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402


class Report:
    def __init__(self) -> None:
        self.fails = 0
        self.warns = 0

    def ok(self, msg: str) -> None:
        print(f"[OK]   {msg}", flush=True)

    def warn(self, msg: str, fix: str = "") -> None:
        self.warns += 1
        print(f"[WARN] {msg}", flush=True)
        if fix:
            print(f"       [FIX] {fix}", flush=True)

    def fail(self, msg: str, fix: str = "") -> None:
        self.fails += 1
        print(f"[FAIL] {msg}", flush=True)
        if fix:
            print(f"       [FIX] {fix}", flush=True)

    def act(self, msg: str) -> None:
        print(f"[DO]   {msg}", flush=True)


def run(cmd: list[str], timeout: int, log: Path | None = None) -> int:
    """Run a command with heartbeat (reuses debug_cycle.run_pio), log the output."""
    import debug_cycle as DC
    log = log or Path(tempfile.gettempdir()) / "arduino-iot-setup.log"
    code, text, secs = DC.run_pio(cmd[:1], cmd[1:], log, timeout)
    tail = [l for l in text.splitlines() if l.strip()][-6:]
    print(f"       exit={code} in {secs:.0f}s (log: {log})")
    if code != 0:
        for ln in tail:
            print(f"       > {ln}")
    return code


def check_python(r: Report) -> None:
    v = sys.version_info
    if v >= (3, 9):
        r.ok(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    else:
        r.fail(f"Python {v.major}.{v.minor} is too old", "install Python 3.10+ from python.org")


def check_pyserial(r: Report, install: bool) -> bool:
    try:
        import serial  # noqa: F401
        r.ok(f"pyserial {serial.__version__}")
        return True
    except ImportError:
        pass
    cmd = [sys.executable, "-m", "pip", "install", "-U", "pyserial"]
    if install:
        r.act("installing pyserial: " + " ".join(cmd))
        if run(cmd, 600) == 0:
            r.ok("pyserial installed")
            return True
    r.fail("pyserial missing", " ".join(cmd))
    return False


def check_platformio(r: Report, install: bool) -> list[str] | None:
    pio = C.find_pio()
    core = C.pio_core_dir()
    if not pio and install:
        penv = core / "penv"
        py = penv / ("Scripts/python.exe" if sys.platform.startswith("win") else "bin/python")
        r.act(f"creating PlatformIO venv at {penv}")
        if not py.is_file() and run([sys.executable, "-m", "venv", str(penv)], 600) != 0:
            r.fail("could not create venv", f"{sys.executable} -m venv \"{penv}\"")
            return None
        r.act("installing PlatformIO into that venv")
        if run([str(py), "-m", "pip", "install", "-U", "platformio"], 1200) != 0:
            r.fail("pip install platformio failed", "check internet/proxy, then retry --install")
            return None
        pio = C.find_pio()
    if not pio:
        r.fail("PlatformIO not found",
               "python setup_env.py --install  (creates <core>/penv), or: python -m pip install -U platformio")
        return None
    try:
        out = subprocess.run(pio + ["--version"], capture_output=True, text=True, timeout=120)
        r.ok(f"{(out.stdout or out.stderr).strip()} ({' '.join(pio)})")
    except Exception as exc:
        r.fail(f"PlatformIO found but does not run: {exc}",
               "reinstall: delete <core>/penv and run setup_env.py --install")
        return None
    if shutil.which("pio") is None:
        scripts = core / "penv" / ("Scripts" if sys.platform.startswith("win") else "bin")
        print(f"       note: 'pio' is not on PATH (the skill scripts find it anyway). For a terminal: "
              f"add {scripts} to the user PATH - the user's decision.")
    return pio


def check_host(r: Report) -> None:
    issues = C.environment_issues()
    for i in issues:
        (r.fail if i.level == "fail" else r.warn)(i.message, i.fix)
    if not issues:
        r.ok(f"host paths/permissions OK (PlatformIO core: {C.pio_core_dir()})")


def check_usb(r: Report, have_serial: bool) -> None:
    probs = C.windows_driver_problems()
    for p in probs:
        ids = f"{p.vid:04X}:{p.pid:04X}" if p.vid is not None else p.device_id
        r.fail(f"USB device with driver problem: {p.name} [{ids}] code {p.code}", p.explain())
    if not have_serial:
        return
    boards = C.board_candidates(C.scan_ports())
    if boards:
        for b in boards:
            r.ok(f"board port {b.device} [{b.family}] {b.hint}")
    elif not probs:
        r.warn("no USB board connected (fine for --build-only)",
               "for uploads: plug the board with a DATA cable; if nothing appears, try another "
               "cable/port and re-run this check")


def prefetch(r: Report, pio: list[str] | None, install: bool, env: str | None,
             board: str | None, platform: str | None) -> None:
    project = C.load_pio_project()
    targets: list[tuple[str, str, Path | None]] = []   # (label, platform spec, project dir)
    if project:
        envs = [env] if env else (project.default_envs or project.envs)
        for e in envs:
            if e in project.envs:
                targets.append((f"env:{e}", project.get(e, "platform") or "", project.path.parent))
    elif board:
        import new_project as NP
        spec = platform or NP.BOARDS.get(board, {}).get("platform")
        if not spec:
            r.fail(f"unknown board '{board}' for prefetch", "pass --platform <name> too")
            return
        targets.append((f"board:{board}", spec, None))
    if not targets:
        print("       note: no project/--board given: skipping toolchain prefetch")
        return

    for label, spec, pdir in targets:
        if C.platform_installed(spec):
            r.ok(f"{label}: platform '{C.platform_name(spec)}' already installed")
            continue
        size = "~1-3 GB, 5-20 min" if "espressif32" in spec or "pioarduino" in spec else "~100-500 MB"
        cmd_hint = f"pio pkg install -d \"{pdir}\"" if pdir else f"setup_env.py --install --board {board}"
        if not install or not pio:
            r.warn(f"{label}: platform '{C.platform_name(spec)}' not downloaded yet ({size}); the first "
                   "build would download it and may hit the build timeout", cmd_hint)
            continue
        if pdir is None:
            tmp = Path(tempfile.mkdtemp(prefix="pio-prefetch-"))
            extra = ""
            if board in ("pico", "rpipicow"):
                extra = "board_build.core = earlephilhower\n"
            (tmp / "platformio.ini").write_text(
                f"[env:{board}]\nplatform = {spec}\nboard = {board}\nframework = arduino\n{extra}",
                encoding="utf-8")
            pdir = tmp
        r.act(f"{label}: downloading platform/toolchain/framework ({size})")
        try:
            if run(pio + ["pkg", "install", "-d", str(pdir)], 3600) == 0:
                r.ok(f"{label}: toolchain ready")
            else:
                r.fail(f"{label}: prefetch failed", "check internet/proxy/disk space and retry")
        finally:
            if label.startswith("board:"):
                shutil.rmtree(pdir, ignore_errors=True)   # temporary prefetch project only


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true",
                    help="perform user-space installs (pyserial, PlatformIO venv, toolchain prefetch)")
    ap.add_argument("--env", help="project env to prefetch (default: default_envs or all)")
    ap.add_argument("--board", help="board id to prefetch when there is no project yet")
    ap.add_argument("--platform", help="platform for --board if it is not a known board")
    ap.add_argument("--no-usb", action="store_true", help="skip USB/driver checks")
    args = ap.parse_args()

    r = Report()
    print("== Python ==")
    check_python(r)
    have_serial = check_pyserial(r, args.install)
    print("== PlatformIO ==")
    pio = check_platformio(r, args.install)
    print("== Host ==")
    check_host(r)
    if not args.no_usb:
        print("== USB / drivers ==")
        check_usb(r, have_serial)
    print("== Toolchains ==")
    prefetch(r, pio, args.install, args.env, args.board, args.platform)

    print("-" * 64)
    if r.fails:
        print(f"RESULT: NOT READY ({r.fails} blocking, {r.warns} warning(s)) - apply the [FIX] lines"
              + ("" if args.install else "; user-space installs can be done with --install after the user agrees"))
        return 2
    print(f"RESULT: READY ({r.warns} warning(s))")
    return 1 if r.warns else 0


if __name__ == "__main__":
    raise SystemExit(main())
