#!/usr/bin/env python3
"""
Turn a checked bom.json into a Wokwi simulation project (diagram.json + wokwi.toml), using
exactly the pins the compatibility check assigned, so the simulated circuit, the wiring table
and include/config.h cannot drift apart.

  python wokwi_project.py bom.json --out <project folder> [--env esp32dev] [--force]
  python wokwi_project.py bom.json --coverage            # only report what can be simulated
  python wokwi_project.py --list                         # catalog part -> Wokwi part map

Exit codes: 0 written (or coverage printed), 3 board not supported by Wokwi (nothing to
simulate), 4 the BOM still has a FAIL in the compatibility check (fix it first, or
--allow-fail), 2 usage problem.

Wokwi simulates logic and firmware, not electricity. A green simulation does NOT prove logic
levels, current, brownouts, pull-ups to 5 V or heat; those come from check_parts.py and
sim_calc.py. The report says which parts were left out or stood in for by a substitute.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "compatibility-check" / "scripts"))

import check_parts as CP  # noqa: E402

# ---------------------------------------------------------------------------
# Boards: catalog key -> Wokwi part type, power pins, pin translation.
# Pin names verified against wokwi-boards / wokwi-elements (Dec 2026); run
# `wokwi-cli lint` on the result if Wokwi changes them.
# ---------------------------------------------------------------------------


def _esp(pin: str, special: dict) -> str:
    n = pin.replace("GPIO", "")
    return special.get(n, n)


BOARDS = {
    "esp32dev": {
        "type": "board-esp32-devkit-c-v4", "v3": "3V3", "v5": "5V", "gnd": "GND.1",
        "pin": lambda p: _esp(p, {"36": "VP", "39": "VN", "1": "TX", "3": "RX"}),
        "firmware": "firmware.bin",
    },
    "esp32-s3-devkitc-1": {
        "type": "board-esp32-s3-devkitc-1", "v3": "3V3.1", "v5": "5V", "gnd": "GND.1",
        "pin": lambda p: _esp(p, {"43": "TX", "44": "RX"}), "firmware": "firmware.bin",
    },
    "esp32-c3-devkitm-1": {
        "type": "board-esp32-c3-devkitm-1", "v3": "3V3.1", "v5": "5V.1", "gnd": "GND.1",
        "pin": lambda p: _esp(p, {"21": "TX", "20": "RX"}), "firmware": "firmware.bin",
    },
    "uno": {
        "type": "wokwi-arduino-uno", "v3": "3.3V", "v5": "5V", "gnd": "GND.1",
        "pin": lambda p: p[1:] if p.startswith("D") else p, "firmware": "firmware.hex",
    },
    "nanoatmega328": {
        "type": "wokwi-arduino-nano", "v3": "3.3V", "v5": "5V", "gnd": "GND.1",
        "pin": lambda p: p[1:] if p.startswith("D") else p, "firmware": "firmware.hex",
    },
    "megaatmega2560": {
        "type": "wokwi-arduino-mega", "v3": "3.3V", "v5": "5V", "gnd": "GND.1",
        "pin": lambda p: p[1:] if p.startswith("D") else p, "firmware": "firmware.hex",
    },
    "pico": {
        "type": "wokwi-pi-pico", "v3": "3V3", "v5": "VBUS", "gnd": "GND.1",
        "pin": lambda p: p, "firmware": "firmware.uf2",
    },
    "rpipicow": {
        "type": "board-pi-pico-w", "v3": "3V3", "v5": "VBUS", "gnd": "GND.1",
        "pin": lambda p: p, "firmware": "firmware.uf2",
    },
}
UNSUPPORTED_BOARDS = {"d1_mini": "ESP8266 is not simulated by Wokwi"}

# ---------------------------------------------------------------------------
# Parts: catalog key -> Wokwi part. "pins" maps catalog signal -> Wokwi pin.
# kind: exact (same part), substitute (stand-in with the same interface: firmware may need a
# sim-only build flag), and anything missing is reported as not simulated.
# ---------------------------------------------------------------------------

PARTS = {
    "dht22": {"type": "wokwi-dht22", "kind": "exact", "pins": {"DATA": "SDA"},
              "vcc": "VCC", "gnd": "GND"},
    "ds18b20": {"type": "wokwi-ds18b20", "kind": "exact", "pins": {"DQ": "DQ"},
                "vcc": "VCC", "gnd": "GND"},
    "hc_sr04": {"type": "wokwi-hc-sr04", "kind": "exact", "pins": {"TRIG": "TRIG", "ECHO": "ECHO"},
                "vcc": "VCC", "gnd": "GND",
                "note": "the simulated ECHO is never 5 V: the divider/level issue is not simulated"},
    "hc_sr04p": {"type": "wokwi-hc-sr04", "kind": "exact",
                 "pins": {"TRIG": "TRIG", "ECHO": "ECHO"}, "vcc": "VCC", "gnd": "GND"},
    "pir_hc_sr501": {"type": "wokwi-pir-motion-sensor", "kind": "exact", "pins": {"OUT": "OUT"},
                     "vcc": "VCC", "gnd": "GND"},
    "pir_am312": {"type": "wokwi-pir-motion-sensor", "kind": "exact", "pins": {"OUT": "OUT"},
                  "vcc": "VCC", "gnd": "GND"},
    "mpu6050": {"type": "wokwi-mpu6050", "kind": "exact", "pins": {"SDA": "SDA", "SCL": "SCL"},
                "vcc": "VCC", "gnd": "GND"},
    "ssd1306": {"type": "board-ssd1306", "kind": "exact", "pins": {"SDA": "SDA", "SCL": "SCL"},
                "vcc": "VCC", "gnd": "GND", "attrs": {"i2cAddress": "0x3c"}},
    "lcd1602_i2c": {"type": "wokwi-lcd1602", "kind": "exact", "pins": {"SDA": "SDA", "SCL": "SCL"},
                    "vcc": "VCC", "gnd": "GND", "attrs": {"pins": "i2c"}},
    "ili9341": {"type": "wokwi-ili9341", "kind": "exact",
                "pins": {"SCK": "SCK", "MOSI": "MOSI", "MISO": "MISO", "CS": "CS", "DC": "D/C",
                         "RST": "RST"}, "vcc": "VCC", "gnd": "GND"},
    "max7219_matrix": {"type": "wokwi-max7219-matrix", "kind": "exact",
                       "pins": {"DIN": "DIN", "CLK": "CLK", "CS": "CS"}, "vcc": "VCC", "gnd": "GND",
                       "units_attr": "chain"},
    "sg90": {"type": "wokwi-servo", "kind": "exact", "pins": {"SIG": "PWM"}, "vcc": "V+",
             "gnd": "GND", "note": "stall current and brownout are not simulated"},
    "mg996r": {"type": "wokwi-servo", "kind": "exact", "pins": {"SIG": "PWM"}, "vcc": "V+",
               "gnd": "GND", "note": "stall current and brownout are not simulated"},
    "relay_5v": {"type": "wokwi-relay-module", "kind": "exact", "pins": {"IN": "IN"},
                 "vcc": "VCC", "gnd": "GND",
                 "note": "the simulated relay switches from 3.3 V; the real 5 V module may not"},
    "relay_3v3_trigger": {"type": "wokwi-relay-module", "kind": "exact", "pins": {"IN": "IN"},
                          "vcc": "VCC", "gnd": "GND"},
    "ws2812b": {"type": "wokwi-led-strip", "kind": "exact", "pins": {"DIN": "DIN"},
                "vcc": "VDD", "gnd": "VSS", "units_attr": "pixels",
                "note": "strip current (60 mA per LED at full white) is not simulated"},
    "mfrc522": {"type": "board-mfrc522", "kind": "exact",
                "pins": {"SCK": "SCK", "MOSI": "MOSI", "MISO": "MISO", "SDA(SS)": "SDA",
                         "RST": "RST"}, "vcc": "3.3V", "gnd": "GND"},
    "sd_spi": {"type": "wokwi-microsd-card", "kind": "exact",
               "pins": {"SCK": "SCK", "MOSI": "DI", "MISO": "DO", "CS": "CS"},
               "vcc": "VCC", "gnd": "GND",
               "note": "MISO sharing (no tri-state on cheap 5 V adapters) is not simulated"},
    "sd_spi_3v3": {"type": "wokwi-microsd-card", "kind": "exact",
                   "pins": {"SCK": "SCK", "MOSI": "DI", "MISO": "DO", "CS": "CS"},
                   "vcc": "VCC", "gnd": "GND"},
    "lm35": {"type": "board-lm35", "kind": "exact", "pins": {"VOUT": "OUT"},
             "vcc": "VCC", "gnd": "GND"},
    "mq2": {"type": "wokwi-gas-sensor", "kind": "exact", "pins": {"AOUT": "AOUT"},
            "vcc": "VCC", "gnd": "GND",
            "note": "the real MQ-2 needs 5 V heater power and a 24 h burn-in"},
    # substitutes: same interface, different chip -> firmware needs a sim build flag
    "soil_capacitive": {"type": "wokwi-potentiometer", "kind": "substitute",
                        "pins": {"AOUT": "SIG"}, "vcc": "VCC", "gnd": "GND",
                        "note": "potentiometer stands in for the analog output; turn it to "
                                "test dry/wet thresholds"},
    "soil_resistive": {"type": "wokwi-potentiometer", "kind": "substitute",
                       "pins": {"AOUT": "SIG"}, "vcc": "VCC", "gnd": "GND",
                       "note": "potentiometer stands in for the analog output"},
    "ds3231": {"type": "wokwi-ds1307", "kind": "substitute", "pins": {"SDA": "SDA", "SCL": "SCL"},
               "vcc": "5V", "gnd": "GND",
               "note": "DS1307 at the same address 0x68; in the sim build use RTC_DS1307 "
                       "(RTClib) instead of RTC_DS3231, temperature register not available"},
    "dht11": {"type": "wokwi-dht22", "kind": "substitute", "pins": {"DATA": "SDA"},
              "vcc": "VCC", "gnd": "GND",
              "note": "simulated as DHT22: the sim build must use DHT22 as the sensor type"},
}

SIM_FLAG = "-D WOKWI_SIM"


def wid(iid: str) -> str:
    """'soil_capacitive#1' -> 'soil_capacitive_1' (Wokwi ids: letters, digits, _ and -)."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", iid)


def build(bom: dict, allow_fail=False):
    """Return (diagram, report dict). Raises SystemExit codes via return value."""
    checker = CP.Checker(bom).run()
    data = checker.as_dict()
    board_key = data["board"]
    rep = {"board": board_key, "simulated": [], "substituted": [], "not_simulated": [],
           "notes": [], "fails": [f for f in data["findings"] if f["level"] == "FAIL"]}
    if board_key in UNSUPPORTED_BOARDS:
        rep["error"] = UNSUPPORTED_BOARDS[board_key]
        return None, rep, 3
    if rep["fails"] and not allow_fail:
        rep["error"] = "the BOM has FAIL findings; fix them with check_parts.py first"
        return None, rep, 4
    b = BOARDS[board_key]
    parts = [{"id": "mcu", "type": b["type"], "left": 0, "top": 0, "attrs": {}}]
    conns = []
    col = 0
    for p in data["parts"]:
        m = PARTS.get(p["part"])
        if not m:
            rep["not_simulated"].append(p["id"])
            continue
        pid = wid(p["id"])
        attrs = dict(m.get("attrs", {}))
        if m.get("units_attr"):
            units = next((int(e.get("units", 1)) for e in bom.get("parts", [])
                          if e.get("part") == p["part"] or e.get("id") == p["id"]), 1)
            attrs[m["units_attr"]] = str(units)
        if p["part"] == "ssd1306" and p.get("i2c"):
            attrs["i2cAddress"] = p["i2c"].lower()
        parts.append({"id": pid, "type": m["type"], "left": 260 + (col % 4) * 170,
                      "top": -180 + (col // 4) * 200, "attrs": attrs})
        col += 1
        for sig, wpin in m["pins"].items():
            bpin = p["pins"].get(sig)
            if not bpin:
                continue
            conns.append([f"{pid}:{wpin}", f"mcu:{b['pin'](bpin)}", "green", []])
        if p["rail"] == "external":
            rail_pin = b["v5"]
            rep["notes"].append(f"{p['id']}: real build uses an external supply; the sim powers "
                                f"it from the board's {rail_pin}")
        else:
            rail_pin = b["v3"] if (p.get("rail_v") or 3.3) < 4 else b["v5"]
        conns.append([f"{pid}:{m['vcc']}", f"mcu:{rail_pin}", "red", []])
        conns.append([f"{pid}:{m['gnd']}", f"mcu:{b['gnd']}", "black", []])
        (rep["simulated"] if m["kind"] == "exact" else rep["substituted"]).append(p["id"])
        if m.get("note"):
            rep["notes"].append(f"{p['id']}: {m['note']}")
    diagram = {"version": 1, "author": "agent-skill-for-makers", "editor": "wokwi",
               "parts": parts, "connections": conns, "dependencies": {}}
    return diagram, rep, 0


def wokwi_toml(board_key: str, env: str) -> str:
    fw = BOARDS[board_key]["firmware"]
    return ("[wokwi]\nversion = 1\n"
            f"firmware = '.pio/build/{env}/{fw}'\n"
            f"elf = '.pio/build/{env}/firmware.elf'\n")


def print_report(rep: dict):
    print(f"[WOKWI] board {rep['board']}")
    if rep.get("error"):
        print(f"[STOP] {rep['error']}")
        for f in rep.get("fails", []):
            print(f"  FAIL {f['part']}: {f['msg']}")
        return
    print(f"  simulated:     {', '.join(rep['simulated']) or '-'}")
    print(f"  substituted:   {', '.join(rep['substituted']) or '-'}"
          + (f"   (build the sim with {SIM_FLAG})" if rep["substituted"] else ""))
    print(f"  not simulated: {', '.join(rep['not_simulated']) or '-'}"
          + ("   (stub them in firmware under WOKWI_SIM, or write a custom chip)"
             if rep["not_simulated"] else ""))
    for n in rep["notes"]:
        print(f"  note: {n}")
    print("  The simulation proves pin map + firmware logic only. Electrical checks stay with "
          "check_parts.py and sim_calc.py.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bom", nargs="?")
    ap.add_argument("--out", help="project folder to write diagram.json / wokwi.toml into")
    ap.add_argument("--env", help="PlatformIO env (default: the board key)")
    ap.add_argument("--force", action="store_true", help="overwrite existing files")
    ap.add_argument("--allow-fail", action="store_true")
    ap.add_argument("--coverage", action="store_true", help="report only, write nothing")
    ap.add_argument("--list", action="store_true", help="show the part map")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0

    if a.list:
        for k in sorted(CP.PARTS):
            m = PARTS.get(k)
            print(f"{k:20s} {m['type'] + ' (' + m['kind'] + ')' if m else '— not in Wokwi'}")
        print("boards: " + ", ".join(sorted(BOARDS)) + "; not simulated: "
              + ", ".join(sorted(UNSUPPORTED_BOARDS)))
        return 0
    if not a.bom:
        ap.print_usage(sys.stderr)
        return 2
    try:
        bom = json.loads(sys.stdin.read() if a.bom == "-" else Path(a.bom).read_text(encoding="utf-8"))
        diagram, rep, code = build(bom, a.allow_fail)
    except (OSError, json.JSONDecodeError, CP.UsageError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"report": rep, "diagram": diagram}, indent=2))
    else:
        print_report(rep)
    if code or a.coverage:
        return code
    if not a.out:
        if not a.json:
            print(json.dumps(diagram, indent=2))
        return 0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = a.env or rep["board"]
    for name, text in (("diagram.json", json.dumps(diagram, indent=2) + "\n"),
                       ("wokwi.toml", wokwi_toml(rep["board"], env))):
        f = out / name
        if f.exists() and not a.force:
            print(f"  kept existing {f} (use --force to overwrite)")
            continue
        f.write_text(text, encoding="utf-8")
        print(f"  wrote {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
