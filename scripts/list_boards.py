#!/usr/bin/env python3
"""List serial ports and identify Arduino / ESP32 / IoT boards (Bluetooth ports ignored).

Use --json for machine-readable output. Exit code 0 even when nothing is found;
the last line always states the recommendation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

FAMILY_NOTES = {
    "esp": "ESP: auto-reset via RTS/DTR works; upload resets the chip.",
    "avr": "AVR: DTR auto-reset; opening the port may reset the board.",
    "native": "native USB: port re-enumerates on reset/upload (COM number may change).",
    "stm32": "STM32 VCP: no line-based reset; upload via ST-Link/DFU per upload_protocol.",
    "probe": "debug-probe VCP: check it is wired to the target's UART.",
    "ambiguous": "USB-UART chip used by both Arduino clones and ESP boards: check platformio.ini.",
}


def main() -> int:
    C.configure_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--all", action="store_true", help="also show Bluetooth/other ports")
    args = ap.parse_args()

    try:
        ports = C.scan_ports()
    except ImportError:
        print("ERROR: pyserial missing. Run: python -m pip install pyserial", file=sys.stderr)
        return 2

    boards = C.board_candidates(ports)
    problems = C.windows_driver_problems()
    if args.json:
        print(json.dumps({"boards": [p.to_dict() for p in boards],
                          "ignored": [p.to_dict() for p in ports if p.score <= 0],
                          "driver_problems": [{"name": d.name, "device_id": d.device_id,
                                               "code": d.code, "hint": d.explain()}
                                              for d in problems]}, indent=2))
        return 0

    shown = ports if args.all else [p for p in ports if p.score > 0 or p.kind == "BLUETOOTH"]
    if not shown:
        print("No serial ports found.")
    else:
        print(f"{'PORT':<14} {'TYPE':<11} {'VID:PID':<10} {'FAMILY':<10} HINT")
        print("-" * 90)
        for p in shown:
            sn = f" sn={p.serial_number}" if p.serial_number and p.score > 0 else ""
            print(f"{p.device:<14} {p.kind:<11} {p.vid_pid:<10} {p.family:<10} {p.hint}{sn}")
        print("-" * 90)

    for d in problems:
        vp = f"{d.vid:04X}:{d.pid:04X}" if d.vid is not None else "----:----"
        print(f"{'(no port)':<14} {'DRIVER!':<11} {vp:<10} {'':<10} {d.name} -> {d.explain()}")

    if not boards and problems:
        print("RESULT: a USB device is attached but has no working driver/port (see DRIVER! rows). "
              "Ask the user to install the named driver or swap the cable; then re-run.")
    elif not boards:
        print("RESULT: no USB board detected. Ask the user to check: data-capable USB cable "
              "(not charge-only), driver (CP210x/CH340), board powered, try another USB port. "
              "Run setup_env.py for a full diagnosis.")
    elif len(boards) == 1:
        b = boards[0]
        print(f"RESULT: one board -> {b.device} ({b.family}). {FAMILY_NOTES.get(b.family, '')}")
    else:
        print("RESULT: several board ports -> " + ", ".join(b.device for b in boards)
              + ". Always pass --port / --upload-port explicitly. (An ESP32-S3 may expose two "
                "ports: USB-UART bridge and native USB.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
