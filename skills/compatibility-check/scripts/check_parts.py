#!/usr/bin/env python3
"""
check_parts.py - check that a microcontroller board and its parts work together BEFORE
anything is bought or wired.

Checks: supply voltage per part, logic levels (5 V outputs into 3.3 V pins, 3.3 V HIGH too
weak for 5 V inputs, I2C pull-ups to the wrong rail), current budget of the board's 3V3
regulator and of the power source, parts that need their own supply, I2C address clashes
(with automatic re-addressing / second bus / mux suggestions), SPI MISO sharing, UART count,
ADC count (incl. ADC2 vs Wi-Fi on ESP32), radio needs, library per platform, RAM, parts best
avoided, and a pin plan (given pins are checked, missing ones are auto-assigned).

Usage:
  check_parts.py bom.json                 report (exit 0 = no FAIL, 4 = FAIL, 2 = usage)
  check_parts.py bom.json --markdown      Parts / Compatibility / Power / Wiring tables
                                          for maker-project.md
  check_parts.py bom.json --json          machine-readable result
  check_parts.py --boards | --parts       list catalog keys
  check_parts.py --show bme280            one part's data
  check_parts.py --find humidity --board esp32dev [--needs wifi]
                                          candidates for a capability, ranked for that board
Stdlib only, Python 3.9+.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import BOARDS, PART_ALIASES, PARTS  # noqa: E402

FAIL, WARN, INFO = "FAIL", "WARN", "INFO"
ORDER = {FAIL: 0, WARN: 1, INFO: 2}

DRIVES_MCU = {"digital_in", "analog_in", "uart_tx", "spi_miso", "interrupt_in"}
MCU_DRIVES = {"digital_out", "pwm_out", "uart_rx", "spi_mosi", "spi_sck", "spi_cs"}
OPEN_DRAIN = {"i2c_sda", "i2c_scl", "onewire"}
SHARED_KINDS = {"i2c_sda", "i2c_scl", "spi_sck", "spi_mosi", "spi_miso"}
OUTPUT_KINDS = MCU_DRIVES | OPEN_DRAIN
RAIL_V = {"3V3": 3.3, "5V": 5.0}


class UsageError(Exception):
    pass


# ---------------------------------------------------------------------------
# lookup helpers
# ---------------------------------------------------------------------------

def find_board(key: str) -> tuple[str, dict]:
    k = key.strip().lower()
    for bk, b in BOARDS.items():
        if k == bk or k in b.get("aliases", []):
            return bk, b
    raise UsageError(f"unknown board '{key}'. Known: {', '.join(BOARDS)}. "
                     "Pick the closest and say so, or describe the board in the BOM.")


def find_part(key: str) -> tuple[str, dict] | None:
    k = key.strip().lower()
    k = PART_ALIASES.get(k, k)
    if k in PARTS:
        return k, PARTS[k]
    return None


def norm_pin(board: dict, pin) -> str:
    s = str(pin).strip().upper()
    prefix = board["pin_prefix"]
    lm = {k.upper(): v for k, v in board.get("label_map", {}).items()}
    if s in lm:
        return lm[s]
    if re.fullmatch(r"\d+", s):
        return f"{prefix}{int(s)}"
    m = re.fullmatch(r"(?:GPIO|IO|GP|P)(\d+)", s)
    if m and prefix in ("GPIO", "GP"):
        return f"{prefix}{int(m.group(1))}"
    return s


def pin_caps(board: dict, kind: str) -> list[str]:
    """Pins usable for a signal kind, in preference order (never strapping/console)."""
    bad = set(board["forbidden"]) | set(board["console"]) | set(board["strapping"])
    if kind == "analog_in":
        blocked = set(board.get("_adc_blocked", []))
        pref = [p for p in board["order_in"] if p in board["adc"]]
        rest = [p for p in board["adc"] if p not in pref]
        return [p for p in pref + rest if p not in bad and p not in blocked]
    if kind in DRIVES_MCU or kind == "interrupt_in":
        order = board["order_in"]
    else:
        order = board["order_out"]
    out = []
    for p in order:
        if p in bad:
            continue
        if kind in OUTPUT_KINDS and p in board["input_only"]:
            continue
        if kind == "pwm_out" and not supports(board, "pwm", p):
            continue
        if kind == "interrupt_in" and not supports(board, "interrupt", p):
            continue
        out.append(p)
    return out


def supports(board: dict, cap: str, pin: str) -> bool:
    v = board[cap]
    if pin in board.get("no_pwm_irq", []):
        return False
    if v == "all":
        return True
    if v == "all_output":
        return pin not in board["input_only"]
    return pin in v


# ---------------------------------------------------------------------------
# BOM expansion
# ---------------------------------------------------------------------------

class Inst:
    """One physical instance of a part on the board."""

    def __init__(self, iid: str, key: str, spec: dict, entry: dict):
        self.id, self.key, self.spec, self.entry = iid, key, spec, entry
        self.units = int(entry.get("units", 1)) if spec.get("units") else 1
        self.rail = None          # "3V3" | "5V" | "external"
        self.rail_v = None
        self.io_v = None
        self.addr = None
        self.bus = int(entry.get("i2c_bus", 0))
        self.pins: dict[str, tuple[str, bool]] = {}   # signal -> (pin, auto?)

    @property
    def name(self):
        return self.entry.get("name") or self.spec.get("name", self.key)

    def typ_ma(self):
        return self.spec.get("current_ma", 0) * self.units

    def peak_ma(self):
        return self.spec.get("peak_ma", self.spec.get("current_ma", 0)) * self.units

    def is_i2c(self):
        return "i2c_sda" in self.spec.get("signals", {}).values()


def expand(bom: dict) -> list[Inst]:
    out, seen = [], set()
    for entry in bom.get("parts", []):
        if "spec" in entry:
            key = entry.get("part") or entry.get("id") or "custom"
            spec = entry["spec"]
            spec.setdefault("name", entry.get("name", key))
            spec.setdefault("signals", {})
            spec.setdefault("libs", {})
        else:
            found = find_part(entry.get("part", ""))
            if not found:
                raise UsageError(f"unknown part '{entry.get('part')}'. Use --parts to list, "
                                 "or describe it inline with \"spec\" (see SKILL.md).")
            key, spec = found
            spec = copy.deepcopy(spec)
            spec.update(entry.get("override", {}))
        qty = int(entry.get("qty", 1))
        base = entry.get("id", key)
        for i in range(qty):
            iid = base if qty == 1 else f"{base}#{i + 1}"
            if iid in seen:
                iid = f"{iid}_{len(seen)}"
            seen.add(iid)
            out.append(Inst(iid, key, spec, entry))
    return out


# ---------------------------------------------------------------------------
# the checker
# ---------------------------------------------------------------------------

class Checker:
    def __init__(self, bom: dict):
        self.bom = bom
        self.board_key, b = find_board(bom.get("board", ""))
        self.board = copy.deepcopy(b)
        self.needs = [n.lower() for n in bom.get("needs", [])]
        self.wifi = "wifi" in self.needs
        self.board["_adc_blocked"] = self.board["adc_wifi_blocked"] if self.wifi else []
        p = bom.get("power", {})
        self.source = p.get("source", "usb")
        self.source_ma = p.get("max_ma", {"usb": 500}.get(self.source))
        self.source_v = p.get("v", 5.0 if self.source in ("usb", "adapter") else None)
        self.battery = bool(bom.get("battery")) or self.source == "battery"
        self.parts = expand(bom)
        self.findings: list[dict] = []
        self.ext_ma = 0

    def add(self, level, area, part, msg, fix=""):
        self.findings.append({"level": level, "area": area, "part": part, "msg": msg, "fix": fix})

    # -- run ---------------------------------------------------------------------
    def run(self):
        self.check_board_needs()
        for p in self.parts:
            self.pick_rail(p)
            self.check_logic(p)
            self.check_part_notes(p)
            self.check_library(p)
        self.check_power()
        self.check_i2c()
        self.check_spi()
        self.check_uart()
        self.check_analog()
        self.check_ram()
        self.assign_and_check_pins()
        self.findings.sort(key=lambda f: ORDER[f["level"]])
        return self

    @property
    def failed(self):
        return any(f["level"] == FAIL for f in self.findings)

    # -- board / radio -------------------------------------------------------------
    def check_board_needs(self):
        b = self.board
        for need in self.needs:
            if need in ("wifi", "ble", "bt_classic") and need not in b["radio"]:
                boards = [k for k, x in BOARDS.items() if need in x["radio"]]
                self.add(FAIL, "board", "Board", f"{b['name']} has no {need}.",
                         f"choose a board with {need}: {', '.join(boards[:4])}")
        if self.battery and b.get("sleep_ma", 0) >= 5:
            self.add(WARN, "power", "Board",
                     f"{b['name']} draws ~{b['sleep_ma']} mA even in deep sleep (regulator, "
                     "USB-UART, LED): a 2000 mAh cell lasts days, not months.",
                     "use a low-quiescent board (e.g. FireBeetle ESP32, LOLIN D32, XIAO "
                     "ESP32-C3) or remove the power LED/regulator")
        for note in b.get("variant_notes", []):
            self.add(INFO, "board", "Board", note)

    # -- supply rail ---------------------------------------------------------------
    def pick_rail(self, p: Inst):
        s, b = p.spec, self.board
        lo, hi = s.get("supply_v", [3.3, 5.5])
        ext = s.get("external")
        if s.get("external_above_ma") and p.peak_ma() > s["external_above_ma"]:
            ext = "required"
        want = p.entry.get("rail")
        if want:
            want = {"3.3": "3V3", "3v3": "3V3", "5": "5V", "5v": "5V"}.get(str(want).lower(), want)
        if not want:
            if ext == "required":
                want = "external"
            else:
                logic_rail = "3V3" if b["logic_v"] < 4 else "5V"
                other = "5V" if logic_rail == "3V3" else "3V3"
                if lo <= RAIL_V[logic_rail] <= hi:
                    want = logic_rail
                elif lo <= RAIL_V[other] <= hi:
                    want = other
                else:
                    want = "external"
        p.rail = want
        if want == "external":
            v = float(p.entry.get("supply_v", min(max(5.0, lo), hi)))
            p.rail_v = v
            self.ext_ma += p.peak_ma()
            if not (lo <= v <= hi):
                self.add(FAIL, "supply", p.id, f"external {v} V is outside {lo}-{hi} V.",
                         f"use a {lo}-{hi} V supply")
        else:
            p.rail_v = RAIL_V[want]
            if not (lo <= p.rail_v <= hi):
                self.add(FAIL, "supply", p.id,
                         f"needs {lo}-{hi} V but is on the board's {want} pin.",
                         "move VCC to the other rail" if lo <= RAIL_V["5V" if want == "3V3" else "3V3"] <= hi
                         else f"give it its own {lo}-{hi} V supply (common GND)")
            if ext == "required":
                self.add(FAIL, "supply", p.id,
                         f"peak {p.peak_ma()} mA can't come from the board's {want} pin.",
                         "own supply sized for the peak, common GND with the board")
            elif ext == "recommended":
                self.add(WARN, "supply", p.id,
                         f"peak {p.peak_ma()} mA on the board's {want} pin causes brownout "
                         "resets when it moves.",
                         "own 5 V supply (≥ 1 A), common GND; or accept the risk for a test")
            if want == "5V" and self.source == "battery" and (self.source_v or 0) < 4.5:
                self.add(FAIL, "supply", p.id,
                         f"needs 5 V but a {self.source_v} V battery gives no 5 V rail.",
                         "add a 5 V boost converter or pick a 3.3 V part")
        io = s.get("io", "supply")
        p.io_v = p.rail_v if io == "supply" else float(io)
        if io != "supply" and p.rail_v < p.io_v:
            p.io_v = p.rail_v

    # -- logic levels ---------------------------------------------------------------
    def check_logic(self, p: Inst):
        if p.entry.get("level_shifter"):
            self.add(INFO, "logic", p.id, "level shifter declared; levels not checked.")
            return
        s, b = p.spec, self.board
        out_v = float(s.get("out_v", p.io_v))
        in_max = float(s.get("in_max_v", p.io_v + 0.3 if p.io_v < 4.5 else 5.5))
        vih = s.get("vih_v")
        if vih and s.get("io", "supply") == "supply" and p.io_v:
            vih = round(vih * p.io_v / 5.0, 2) if p.io_v < 5 else vih
        too_high, too_weak, od_high, od_low = [], [], [], []
        for sig, kind in s.get("signals", {}).items():
            if kind in DRIVES_MCU and out_v > b["max_in_v"]:
                too_high.append(sig)
            if kind in MCU_DRIVES and b["logic_v"] > in_max:
                too_high.append(sig + "(in)")
            if kind in MCU_DRIVES and vih and b["logic_v"] < vih:
                too_weak.append(sig)
            if kind in OPEN_DRAIN:
                if p.io_v > b["max_in_v"]:
                    od_high.append(sig)
                elif b["logic_v"] > in_max:
                    od_low.append(sig)
        if too_high:
            ins = [x for x in too_high if x.endswith("(in)")]
            outs = [x for x in too_high if not x.endswith("(in)")]
            if outs:
                self.add(FAIL, "logic", p.id,
                         f"{', '.join(outs)} output {out_v:g} V into a {b['logic_v']:g} V pin "
                         f"(max {b['max_in_v']:g} V): damages the GPIO.",
                         "voltage divider (1 kΩ/2 kΩ) on each, or a level shifter, or a "
                         "3.3 V variant" + self._alt_hint(p))
            if ins:
                names = ", ".join(x[:-4] for x in ins)
                self.add(FAIL, "logic", p.id,
                         f"{names}: max input {in_max:g} V but the board drives "
                         f"{b['logic_v']:g} V.",
                         "level shifter (e.g. TXS0108E / 74LVC245) or divider on each line")
        if too_weak:
            gap = vih - b["logic_v"]
            lvl = FAIL if gap >= 0.5 else WARN
            self.add(lvl, "logic", p.id,
                     f"{', '.join(too_weak)}: needs HIGH ≥ {vih:g} V; the board gives "
                     f"{b['logic_v']:g} V" + (" (won't switch reliably)." if lvl == FAIL
                                              else " (marginal, may glitch)."),
                     "74AHCT125 / 74HCT245 buffer powered at 5 V, or a transistor"
                     + self._alt_hint(p))
        if od_high:
            lo, hi = s.get("supply_v", [0, 0])
            fix = ("power the module from 3V3 instead (its range allows it)"
                   if lo <= 3.3 <= hi else
                   "BSS138 bidirectional I2C level shifter (module side 5 V, board side 3.3 V)")
            self.add(FAIL, "logic", p.id,
                     f"module pull-ups take {'/'.join(od_high)} to {p.io_v:g} V; "
                     f"the board's pins max {b['max_in_v']:g} V.", fix + self._alt_hint(p))
        if od_low:
            self.add(WARN, "logic", p.id,
                     f"{'/'.join(od_low)} are {p.io_v:g} V but the 5 V board's internal "
                     "pull-ups pull them toward 5 V (often works, out of spec).",
                     "BSS138 I2C level shifter or a 5 V-ready breakout")

    def _alt_hint(self, p: Inst) -> str:
        alts = [a["part"] for a in p.spec.get("alternatives", []) if a.get("part") in PARTS]
        return f"; or switch to {', '.join(alts)}" if alts else ""

    # -- part notes -----------------------------------------------------------------
    def check_part_notes(self, p: Inst):
        s = p.spec
        if s.get("avoid"):
            alts = "; ".join(f"{a['part']} ({a['why']})" for a in s.get("alternatives", []))
            self.add(WARN, "part", p.id, f"best avoided: {s['avoid']}.",
                     f"consider {alts}" if alts else "")
        red = s.get("redundant_with")
        if red and red in self.board["radio"]:
            self.add(WARN, "part", p.id,
                     f"the board already has built-in {red}; this module adds wiring for nothing.",
                     "remove it and use the board's radio")
        if s.get("inductive") and p.entry.get("bare"):
            self.add(WARN, "power", p.id, "inductive load without a module: needs a driver "
                     "transistor/MOSFET and a flyback diode.", "")
        for t in s.get("traps", []):
            self.add(INFO, "part", p.id, t)

    # -- libraries ------------------------------------------------------------------
    def check_library(self, p: Inst):
        libs = p.spec.get("libs", {})
        plat = self.board["platform"]
        lib = libs.get(plat, libs.get("*"))
        if lib is None:
            known = ", ".join(libs) or "none"
            self.add(WARN, "library", p.id,
                     f"no known library for {plat} (known: {known}).",
                     "search `pio pkg search \"<part>\"` and check the library's "
                     "'platforms' field before buying")
        p.lib = lib

    # -- power budget -----------------------------------------------------------------
    def power_numbers(self):
        b = self.board
        on3 = [p for p in self.parts if p.rail == "3V3"]
        on5 = [p for p in self.parts if p.rail == "5V"]
        mcu_typ, mcu_peak = b["mcu_ma"], b["mcu_peak_ma"]
        if "wifi" not in self.needs and "ble" not in self.needs:
            mcu_peak = max(mcu_typ, min(mcu_peak, mcu_typ * 2))
        r3_typ = sum(p.typ_ma() for p in on3) + (mcu_typ if b["logic_v"] < 4 else 0)
        r3_peak = sum(p.peak_ma() for p in on3) + (mcu_peak if b["logic_v"] < 4 else 0)
        in_typ = r3_typ + sum(p.typ_ma() for p in on5) + (mcu_typ if b["logic_v"] >= 4 else 0)
        in_peak = r3_peak + sum(p.peak_ma() for p in on5) + (mcu_peak if b["logic_v"] >= 4 else 0)
        r3_typ, r3_peak, in_typ, in_peak = (round(x) for x in (r3_typ, r3_peak, in_typ, in_peak))
        return dict(r3_typ=r3_typ, r3_peak=r3_peak, in_typ=in_typ, in_peak=in_peak,
                    r3_max=b["rails"]["3V3"], src_max=self.source_ma, ext_peak=self.ext_ma)

    def check_power(self):
        n = self.power_numbers()
        self.power = n
        if n["r3_typ"] > n["r3_max"]:
            self.add(FAIL, "power", "Board",
                     f"3V3 pin load {n['r3_typ']} mA typical > {n['r3_max']} mA the board's "
                     "regulator can give.", "move parts to 5V or an external 3.3 V regulator")
        elif n["r3_peak"] > n["r3_max"]:
            self.add(WARN, "power", "Board",
                     f"3V3 pin peaks at {n['r3_peak']} mA > {n['r3_max']} mA (brownout risk).",
                     "external 3.3 V regulator for the hungry parts, or a bigger bulk capacitor")
        if n["src_max"]:
            if n["in_typ"] > n["src_max"]:
                self.add(FAIL, "power", "Board",
                         f"board + parts draw {n['in_typ']} mA typical > {n['src_max']} mA "
                         f"from the {self.source}.", "bigger supply or move loads to their own supply")
            elif n["in_peak"] > n["src_max"]:
                self.add(WARN, "power", "Board",
                         f"peak {n['in_peak']} mA > {n['src_max']} mA from the {self.source}.",
                         "use a ≥ 1 A adapter instead of a PC USB port")
        if n["ext_peak"]:
            names = ", ".join(p.id for p in self.parts if p.rail == "external")
            self.add(INFO, "power", "Board",
                     f"own supply for {names}: size it for ≥ {n['ext_peak']} mA peak; connect its "
                     "GND to the board's GND.")

    # -- I2C ------------------------------------------------------------------------
    def check_i2c(self):
        devs = [p for p in self.parts if p.is_i2c()]
        nbus = self.board["i2c_buses"]
        used: dict[int, dict[str, str]] = {}
        fixed_first = sorted(devs, key=lambda p: (0 if p.entry.get("i2c_address") else 1,
                                                  len(p.spec.get("i2c", {}).get("options", [""]))))
        for p in fixed_first:
            info = p.spec.get("i2c", {})
            opts = [p.entry["i2c_address"]] if p.entry.get("i2c_address") else \
                [info.get("default")] + [o for o in info.get("options", []) if o != info.get("default")]
            opts = [o.upper().replace("0X", "0x") for o in opts if o]
            buses = [p.bus] + ([b for b in range(nbus) if b != p.bus]
                               if "i2c_bus" not in p.entry else [])
            placed = False
            for bus in buses:
                occ = used.setdefault(bus, {})
                for a in opts:
                    if a not in occ:
                        occ[a] = p.id
                        p.addr, p.bus = a, bus
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                who = ", ".join(sorted({used[b][a] for b in used for a in opts if a in used[b]}))
                self.add(FAIL, "i2c", p.id,
                         f"no free address: {'/'.join(opts)} taken by {who} on every bus.",
                         "TCA9548A I2C multiplexer, or a part with a selectable address")
                continue
            default = (info.get("default") or "").upper().replace("0X", "0x")
            if p.addr != default and not p.entry.get("i2c_address"):
                self.add(WARN, "i2c", p.id,
                         f"default {default} is taken; set address {p.addr}"
                         + (f" ({info['how']})" if info.get("how") else "") + ".",
                         f"set {p.addr} in hardware and in code")
            if p.bus != 0 and "i2c_bus" not in p.entry:
                self.add(WARN, "i2c", p.id,
                         f"address clash on bus 0; moved to a second I2C bus (Wire1).",
                         "own SDA/SCL pins (see wiring) and Wire1 in code")
        for p in devs:
            for extra in p.spec.get("i2c", {}).get("extra", []):
                owner = used.get(p.bus, {}).get(extra)
                if owner and owner != p.id:
                    self.add(WARN, "i2c", p.id,
                             f"also answers at {extra}, which {owner} uses.",
                             p.spec["i2c"].get("how", "change the other device's address"))
                else:
                    used.setdefault(p.bus, {})[extra] = p.id
        self.i2c_map = used

    # -- SPI ------------------------------------------------------------------------
    def check_spi(self):
        spi = [p for p in self.parts if "spi_sck" in p.spec.get("signals", {}).values()]
        if len(spi) > 1:
            for p in spi:
                if p.spec.get("miso_not_tristate"):
                    others = ", ".join(x.id for x in spi if x is not p)
                    self.add(FAIL, "spi", p.id,
                             f"does not release MISO, so {others} on the same SPI bus fail.",
                             "put it on its own SPI bus (ESP32: HSPI) or use a bufferless "
                             "3.3 V module" + self._alt_hint(p))

    # -- UART -----------------------------------------------------------------------
    def check_uart(self):
        u = [p for p in self.parts if "uart_tx" in p.spec.get("signals", {}).values()]
        free = self.board["uarts_free"]
        if len(u) > free:
            plat = self.board["platform"]
            if plat in ("avr", "esp8266"):
                self.add(WARN, "uart", ", ".join(p.id for p in u),
                         f"{len(u)} serial part(s), {free} free hardware UART: SoftwareSerial "
                         "needed (one listens at a time, keep baud ≤ 38400).",
                         "Mega 2560 or an ESP32 if two serial parts must run together")
            else:
                self.add(FAIL, "uart", ", ".join(p.id for p in u),
                         f"{len(u)} serial parts but only {free} free hardware UART(s).",
                         "pick an I2C variant of one part, or a board with more UARTs")

    # -- ADC -------------------------------------------------------------------------
    def check_analog(self):
        need = [(p, s) for p in self.parts for s, k in p.spec.get("signals", {}).items()
                if k == "analog_in"]
        usable = pin_caps(self.board, "analog_in")
        if len(need) > len(usable):
            why = " with Wi-Fi on (ADC2 is blocked)" if self.wifi and self.board["adc_wifi_blocked"] else ""
            self.add(FAIL, "analog", ", ".join(p.id for p, _ in need),
                     f"{len(need)} analog inputs, {len(usable)} usable ADC pin(s){why}.",
                     "ADS1115 (4 channels over I2C) or a board with more ADC pins")

    # -- RAM ---------------------------------------------------------------------------
    def check_ram(self):
        ram = sum(p.spec.get("ram_bytes", 0) for p in self.parts)
        total = self.board["ram_kb"] * 1024
        if ram and ram > total * 0.4:
            self.add(WARN, "library", ", ".join(p.id for p in self.parts if p.spec.get("ram_bytes")),
                     f"display/driver buffers need ~{ram} B of {total} B RAM.",
                     "lighter library (SSD1306Ascii, U8g2 page mode) or a board with more RAM")

    # -- pins --------------------------------------------------------------------------
    def assign_and_check_pins(self):
        b = self.board
        given = {}
        for k, v in self.bom.get("pins", {}).items():
            given[k.lower()] = norm_pin(b, v)
        taken: dict[str, str] = {}          # pin -> "part.SIG"
        shared: dict[tuple, str] = {}       # (kind, bus) -> pin
        servo = any(p.key in ("sg90", "mg996r") for p in self.parts)
        uart_owner: list[str] = []         # UART parts in order -> hardware UART pin pairs
        slots = b["uart_pins"] if isinstance(b["uart_pins"], list) else [b["uart_pins"]]

        def uart_slot(p):
            if p.id not in uart_owner:
                uart_owner.append(p.id)
            i = uart_owner.index(p.id)
            return slots[i] if i < len(slots) else None

        def mark(p, sig, kind, pin, auto):
            p.pins[sig] = (pin, auto)
            key = (kind, p.bus if kind.startswith("i2c") else 0)
            if kind in SHARED_KINDS:
                shared.setdefault(key, pin)
            label = f"{p.id}.{sig}"
            if pin in taken and not (kind in SHARED_KINDS and shared.get(key) == pin):
                self.add(FAIL, "pins", p.id, f"{sig} on {pin}, already used by {taken[pin]}.",
                         "pick another free pin")
            taken.setdefault(pin, label)

        # 1) user-given pins first, checked
        for p in self.parts:
            for sig, kind in p.spec.get("signals", {}).items():
                pin = given.get(f"{p.id}.{sig}".lower())
                if pin:
                    self.check_pin(p, sig, kind, pin)
                    mark(p, sig, kind, pin, False)
        # 2) auto-assign the rest
        for p in self.parts:
            for sig, kind in p.spec.get("signals", {}).items():
                if sig in p.pins:
                    continue
                key = (kind, p.bus if kind.startswith("i2c") else 0)
                if kind in SHARED_KINDS and key in shared:
                    pin = shared[key]
                elif kind.startswith("i2c") and p.bus == 0:
                    pin = b["i2c"]["SDA" if kind == "i2c_sda" else "SCL"]
                elif kind.startswith("spi") and kind != "spi_cs":
                    pin = b["spi"][{"spi_sck": "SCK", "spi_mosi": "MOSI", "spi_miso": "MISO"}[kind]]
                elif kind in ("uart_tx", "uart_rx") and uart_slot(p) is not None:
                    pin = uart_slot(p)["RX" if kind == "uart_tx" else "TX"]
                else:
                    pin = self.next_free(kind, taken, servo)
                if pin is None:
                    self.add(FAIL, "pins", p.id, f"no free pin left for {sig} ({kind}).",
                             "MCP23017 I/O expander, fewer parts, or a board with more pins")
                    continue
                if pin in taken and not (kind in SHARED_KINDS and shared.get(key) == pin):
                    alt = self.next_free(kind, taken, servo)
                    if alt is None:
                        self.add(FAIL, "pins", p.id, f"no free pin left for {sig} ({kind}).",
                                 "MCP23017 I/O expander or a bigger board")
                        continue
                    pin = alt
                mark(p, sig, kind, pin, True)
        # AVR: Servo library kills PWM on D9/D10 (Uno/Nano)
        if servo and b["platform"] == "avr":
            lost = {"D11", "D12"} if self.board_key == "megaatmega2560" else {"D9", "D10"}
            for p in self.parts:
                if p.key in ("sg90", "mg996r"):
                    continue
                for sig, (pin, _) in p.pins.items():
                    if p.spec["signals"][sig] == "pwm_out" and pin in lost:
                        self.add(WARN, "pins", p.id, f"{sig} on {pin}: the Servo library "
                                 "disables PWM there.", "use D3, D5, D6 or D11")

    def next_free(self, kind, taken, servo):
        for pin in pin_caps(self.board, kind):
            if pin in taken:
                continue
            lost = ("D11", "D12") if self.board_key == "megaatmega2560" else ("D9", "D10")
            if servo and self.board["platform"] == "avr" and kind == "pwm_out" and pin in lost:
                continue
            return pin
        return None

    def check_pin(self, p, sig, kind, pin):
        b = self.board
        label = f"{sig} on {pin}"
        if pin not in b["pins"] and pin not in b["forbidden"] and pin not in b["console"]:
            self.add(FAIL, "pins", p.id, f"{label}: no such pin on {b['name']}.", "")
            return
        if pin in b["forbidden"]:
            self.add(FAIL, "pins", p.id, f"{label}: {b['forbidden'][pin]}, never usable.",
                     "pick a pin from the wiring table")
        if pin in b["console"]:
            self.add(FAIL, "pins", p.id, f"{label}: {b['console'][pin]} (breaks upload/serial).",
                     "pick another pin")
        if pin in b["strapping"]:
            self.add(WARN, "pins", p.id, f"{label}: strapping pin ({b['strapping'][pin]}).",
                     "move it unless the part keeps the pin in its safe state at reset")
        if kind in OUTPUT_KINDS and pin in b["input_only"]:
            self.add(FAIL, "pins", p.id, f"{label}: input-only pin.", "pick an output-capable pin")
        if kind == "analog_in":
            if pin not in b["adc"]:
                self.add(FAIL, "pins", p.id, f"{label}: not an ADC pin.",
                         f"use one of {', '.join(pin_caps(b, 'analog_in')[:6])}")
            elif pin in b["_adc_blocked"]:
                self.add(FAIL, "pins", p.id, f"{label}: ADC2 pin, analogRead fails while Wi-Fi is on.",
                         f"use an ADC1 pin: {', '.join(pin_caps(b, 'analog_in')[:6])}")
        if kind == "pwm_out" and not supports(b, "pwm", pin):
            self.add(FAIL, "pins", p.id, f"{label}: no PWM on this pin.", "pick a PWM pin")
        if kind == "interrupt_in" and not supports(b, "interrupt", pin):
            self.add(FAIL, "pins", p.id, f"{label}: no external interrupt on this pin.",
                     f"use {', '.join(b['interrupt'][:6]) if isinstance(b['interrupt'], list) else 'another pin'}")
        if b["platform"] == "avr" and kind.startswith("i2c"):
            want = b["i2c"]["SDA" if kind == "i2c_sda" else "SCL"]
            if pin != want:
                self.add(FAIL, "pins", p.id, f"{label}: hardware I2C is on {want} on this board.",
                         f"use {want}")

    # -- output ------------------------------------------------------------------------
    def wiring_rows(self):
        rows = []
        for p in self.parts:
            vcc = p.rail if p.rail != "external" else f"external {p.rail_v:g} V supply"
            rows.append((f"{p.id} VCC", vcc, f"{p.rail_v:g} V", ""))
            rows.append((f"{p.id} GND", "GND", "", "common GND" if p.rail == "external" else ""))
            for sig, kind in p.spec.get("signals", {}).items():
                if sig not in p.pins:
                    continue
                pin, auto = p.pins[sig]
                note = []
                if kind.startswith("i2c") and p.addr:
                    note.append(f"I2C {p.addr}" + (f" bus {p.bus}" if p.bus else ""))
                if auto:
                    note.append("auto")
                rows.append((f"{p.id} {sig}", pin, f"{p.io_v:g} V", ", ".join(note)))
        return rows

    def pin_summary(self):
        buses: dict[int, list[str]] = {}
        sda_scl: dict[int, str] = {}
        rest = []
        for p in self.parts:
            for sig, (pin, _) in p.pins.items():
                kind = p.spec["signals"][sig]
                if kind.startswith("i2c"):
                    buses.setdefault(p.bus, [])
                    if f"{p.id} {p.addr}" not in buses[p.bus]:
                        buses[p.bus].append(f"{p.id} {p.addr}")
                    if kind == "i2c_sda":
                        sda_scl[p.bus] = pin + "/" + sda_scl.get(p.bus, "?").split("/")[-1]
                    else:
                        sda_scl[p.bus] = sda_scl.get(p.bus, "?").split("/")[0] + "/" + pin
                else:
                    rest.append(f"{p.id}.{sig}->{pin}")
        parts = [f"I2C{b} SDA/SCL {sda_scl[b]} ({', '.join(v)})" for b, v in sorted(buses.items())]
        return "; ".join(parts + rest)

    def as_dict(self):
        return {
            "board": self.board_key, "needs": self.needs, "power": self.power,
            "ok": not self.failed, "findings": self.findings,
            "parts": [{"id": p.id, "part": p.key, "rail": p.rail, "rail_v": p.rail_v,
                       "io_v": p.io_v, "i2c": p.addr, "i2c_bus": p.bus if p.is_i2c() else None,
                       "typ_ma": p.typ_ma(), "peak_ma": p.peak_ma(), "library": p.lib,
                       "pins": {s: v[0] for s, v in p.pins.items()}} for p in self.parts],
        }

    def text(self, verbose=False):
        n = self.power
        out = [f"[BOARD] {self.board['name']} ({self.board_key}), {self.board['logic_v']:g} V logic"
               + (f", needs {', '.join(self.needs)}" if self.needs else "")]
        src = f"{self.source} {n['src_max']} mA" if n["src_max"] else self.source
        out.append(f"[POWER] 3V3 pin {n['r3_typ']}/{n['r3_peak']} mA (typ/peak) of {n['r3_max']}; "
                   f"input {n['in_typ']}/{n['in_peak']} mA of {src}"
                   + (f"; external supply ≥ {n['ext_peak']} mA" if n["ext_peak"] else ""))
        for f in self.findings:
            if f["level"] == INFO and not verbose:
                continue
            line = f"[{f['level']}] {f['area']}: {f['part']}: {f['msg']}"
            if f["fix"]:
                line += f"\n       fix: {f['fix']}"
            out.append(line)
        info = sum(1 for f in self.findings if f["level"] == INFO)
        if info and not verbose:
            out.append(f"[INFO] {info} part notes/traps hidden; --verbose shows them.")
        out.append("[PINS] " + self.pin_summary())
        c = {k: sum(1 for f in self.findings if f["level"] == k) for k in (FAIL, WARN)}
        out.append(f"[RESULT] {'FAIL' if self.failed else 'OK'}: {c[FAIL]} fail, {c[WARN]} warn")
        return "\n".join(out)

    def markdown(self):
        L = ["## Parts", "",
             "| Part | Exact identity | Supply V | Logic V | Interface / address | Peak mA | "
             "Library@version | Reason |", "|---|---|---|---|---|---|---|---|",
             f"| Board | {self.board['name']} | {'5' if self.board['logic_v'] > 4 else '3.3'} | "
             f"{self.board['logic_v']:g} | | {self.board['mcu_peak_ma']} | | |"]
        for p in self.parts:
            kinds = sorted({k.split("_")[0] for k in p.spec.get("signals", {}).values()})
            iface = "/".join(kinds) + (f" {p.addr}" if p.addr else "")
            lib = p.lib or "?"
            if lib not in ("builtin",) and not lib.startswith("builtin"):
                lib += "@(pin version)"
            L.append(f"| {p.id} | {p.name} | {p.rail_v:g} ({p.rail}) | {p.io_v:g} | {iface} | "
                     f"{p.peak_ma():g} | {lib} | {p.entry.get('reason', '')} |")
        cols = {"logic": 1, "supply": 2, "power": 3, "i2c": 4, "spi": 4, "uart": 4, "pins": 4,
                "analog": 4, "library": 5}
        L += ["", "## Compatibility", "",
              "| Part | Logic level | Supply | Power budget | Bus / pins | Library vs core | Fix |",
              "|---|---|---|---|---|---|---|"]
        ids = ["Board"] + [p.id for p in self.parts]
        for pid in ids:
            cells = ["OK"] * 5
            fixes = []
            for f in self.findings:
                if f["level"] == INFO or pid not in [x.strip() for x in f["part"].split(",")]:
                    continue
                mark = "✗" if f["level"] == FAIL else "⚠"
                ci = cols.get(f["area"])
                if ci is None:
                    fixes.append(f"{mark} {f['msg']}")
                else:
                    cur = cells[ci - 1]
                    cells[ci - 1] = (f"{mark} {f['msg']}" if cur == "OK" else f"{cur}<br>{mark} {f['msg']}")
                if f["fix"]:
                    fixes.append(f["fix"])
            L.append(f"| {pid} | " + " | ".join(cells) + f" | {'; '.join(fixes)} |")
        n = self.power
        verdict = "OK" if not any(f["area"] == "power" and f["level"] == FAIL for f in self.findings) else "✗"
        src = n["src_max"] if n["src_max"] else "?"
        L += ["", f"Power budget: sum of peak currents = {n['in_peak']} mA, source can give "
                  f"{src} mA → {verdict}"
              + (f"; external supply ≥ {n['ext_peak']} mA" if n["ext_peak"] else "")]
        L += ["", "## Wiring", "", "| Part pin | Board pin | Voltage | Note |", "|---|---|---|---|"]
        for r in self.wiring_rows():
            L.append("| " + " | ".join(r) + " |")
        return "\n".join(L)


# ---------------------------------------------------------------------------
# catalog queries
# ---------------------------------------------------------------------------

def find_candidates(cap: str, board: str, needs: list[str]):
    rows = []
    for key, s in PARTS.items():
        if cap.lower() not in s.get("provides", []):
            continue
        c = Checker({"board": board, "needs": needs, "parts": [{"part": key}]}).run()
        nf = sum(1 for f in c.findings if f["level"] == FAIL and f["part"] != "Board")
        nw = sum(1 for f in c.findings if f["level"] == WARN and f["part"] != "Board")
        first = next((f["msg"] for f in c.findings
                      if f["level"] in (FAIL, WARN) and f["part"] != "Board"), "")
        rows.append((nf, nw, key, s["name"], first))
    rows.sort()
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bom", nargs="?", help="BOM JSON file ('-' = stdin)")
    ap.add_argument("--markdown", action="store_true", help="tables for maker-project.md")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verbose", "-v", action="store_true", help="also show part traps (INFO)")
    ap.add_argument("--boards", action="store_true")
    ap.add_argument("--parts", action="store_true")
    ap.add_argument("--show", metavar="PART")
    ap.add_argument("--find", metavar="CAPABILITY", help="e.g. humidity, distance, display")
    ap.add_argument("--board", help="board for --find")
    ap.add_argument("--needs", action="append", default=[], help="for --find, e.g. wifi")
    a = ap.parse_args(argv)
    try:
        if a.boards:
            for k, b in BOARDS.items():
                print(f"{k:22} {b['logic_v']:g} V  {', '.join(b['radio']) or '-':22} {b['name']}")
            return 0
        if a.parts:
            for k, s in PARTS.items():
                print(f"{k:18} {s['supply_v'][0]:g}-{s['supply_v'][1]:g} V  "
                      f"{', '.join(s.get('provides', [])):28} {s['name']}")
            return 0
        if a.show:
            found = find_part(a.show)
            if not found:
                raise UsageError(f"unknown part '{a.show}'")
            print(json.dumps({found[0]: found[1]}, indent=2, ensure_ascii=False))
            return 0
        if a.find:
            if not a.board:
                raise UsageError("--find needs --board")
            rows = find_candidates(a.find, a.board, a.needs)
            if not rows:
                caps = sorted({c for s in PARTS.values() for c in s.get("provides", [])})
                print(f"no catalog part provides '{a.find}'. Known: {', '.join(caps)}")
                return 0
            for nf, nw, key, name, first in rows:
                tag = "FAIL" if nf else ("WARN" if nw else "OK  ")
                print(f"[{tag}] {key:16} {name}" + (f"  -- {first}" if first else ""))
            return 0
        if not a.bom:
            raise UsageError("give a BOM file, or --boards/--parts/--show/--find")
        text = sys.stdin.read() if a.bom == "-" else Path(a.bom).read_text(encoding="utf-8")
        try:
            bom = json.loads(text)
        except json.JSONDecodeError as e:
            raise UsageError(f"BOM is not valid JSON: {e}")
        c = Checker(bom).run()
        if a.json:
            print(json.dumps(c.as_dict(), indent=2, ensure_ascii=False))
        elif a.markdown:
            print(c.markdown())
        else:
            print(c.text(a.verbose))
        return 4 if c.failed else 0
    except UsageError as e:
        print(f"[USAGE] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
