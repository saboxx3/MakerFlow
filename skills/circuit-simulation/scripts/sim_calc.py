#!/usr/bin/env python3
"""
Quick circuit checks a maker needs before buying or wiring: the small analog and power
calculations that a breadboard would otherwise "test" by smoke.

Each subcommand prints result lines and a verdict (OK / WARN / FAIL), then exits
0 = no FAIL, 4 = at least one FAIL, 2 = usage problem. --json prints the same as JSON.

Values accept SI suffixes: 10k, 4k7, 2.2M, 100n, 4.7u, 220p, 0.5m.

  divider  Resistor divider: output voltage, worst case with tolerance, load, max input.
           sim_calc.py divider --vin 5 --r1 10k --r2 20k --vmax 3.6
           sim_calc.py divider --vin 5 --vout 3.2 --vmax 3.6      (suggests an E12 pair)
  led      LED series resistor and pin current.
           sim_calc.py led --vsupply 3.3 --vf 2.0 --ma 8 --pin-max-ma 12
  ldo      Linear regulator dissipation and junction temperature.
           sim_calc.py ldo --vin 5 --vout 3.3 --ma 450 --package sot223 --ambient 40
  battery  Battery life for a duty-cycled device.
           sim_calc.py battery --mah 2000 --active-ma 120 --active-s 4 --period-s 600 --sleep-ma 0.15
  rc       RC time constant, cutoff, time to a threshold (debounce, reset delay, filter).
           sim_calc.py rc --r 10k --c 100n --threshold 0.63
  mosfet   Logic-level MOSFET low-side switch: gate drive and heating.
           sim_calc.py mosfet --vgs 3.3 --rds-spec-vgs 4.5 --rds-on 50m --vgs-th-max 2.5 --ma 2000
  bjt      NPN low-side switch (relay coil, buzzer): base resistor and saturation.
           sim_calc.py bjt --vdrive 3.3 --ic-ma 75 --hfe-min 100
  pullup   I2C pull-ups: rise time vs bus mode, combined module pull-ups, sink current.
           sim_calc.py pullup --vcc 3.3 --r 10k --r 10k --r 4k7 --cbus-pf 150 --mode fast
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1.0,
      "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
       3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]

# Thermal resistance junction-to-ambient (°C/W) for hobby boards: small copper, no heatsink.
THETA_JA = {"sot23": 250.0, "sot23-5": 250.0, "sot89": 180.0, "sot223": 90.0,
            "dpak": 80.0, "to252": 80.0, "to220": 50.0, "to220-heatsink": 15.0}


def parse_si(text) -> float:
    """'4k7' -> 4700, '100n' -> 1e-7, '2.2u' -> 2.2e-6, '0.5' -> 0.5."""
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip().replace("Ω", "").replace("ohm", "").replace("F", "")
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)([pnuµmkKMG]?)([0-9]*)", s)
    if not m:
        raise argparse.ArgumentTypeError(f"not a value: {text!r}")
    num, suf, tail = m.groups()
    if tail:                                   # 4k7 style
        if "." in num:
            raise argparse.ArgumentTypeError(f"not a value: {text!r}")
        num = f"{num}.{tail}"
    return float(num) * SI[suf]


def fmt(v: float, unit: str) -> str:
    """Engineering format: 4700 -> '4.7 kΩ'."""
    if v == 0:
        return f"0 {unit}"
    for pre, mul in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0),
                     ("m", 1e-3), ("µ", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(v) >= mul:
            return f"{v / mul:.3g} {pre}{unit}"
    return f"{v:.3g} {unit}"


def series_values(series: list[float]) -> list[float]:
    return [b * 10 ** d for d in range(0, 7) for b in series]


def nearest_up(value: float, series=E12) -> float:
    for v in series_values(series):
        if v >= value * 0.999:
            return v
    return value


class Report:
    def __init__(self, name: str):
        self.name = name
        self.lines: list[tuple[str, str]] = []
        self.values: dict = {}

    def val(self, key: str, value, text: str | None = None):
        self.values[key] = value
        self.lines.append(("", text or f"{key} = {value}"))

    def add(self, level: str, msg: str):
        self.lines.append((level, msg))

    @property
    def verdict(self) -> str:
        levels = [lv for lv, _ in self.lines]
        return "FAIL" if "FAIL" in levels else "WARN" if "WARN" in levels else "OK"

    def emit(self, as_json: bool) -> int:
        if as_json:
            print(json.dumps({"check": self.name, "verdict": self.verdict, "values": self.values,
                              "findings": [{"level": lv, "msg": m} for lv, m in self.lines if lv]},
                             indent=2))
        else:
            print(f"[{self.name}]")
            for lv, m in self.lines:
                print(f"  {lv + ': ' if lv else ''}{m}")
            print(f"Verdict: {self.verdict}")
        return 4 if self.verdict == "FAIL" else 0


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------

def divider(a) -> Report:
    r = Report("divider")
    vin = a.vin
    if a.r1 is None or a.r2 is None:
        if a.vout is None:
            raise SystemExit("divider: give --r1 and --r2, or --vout to get a suggestion")
        # Pick an E12 pair near 10-50 kΩ total with Vout <= target.
        best = None
        for r2 in series_values(E12):
            if not 1e3 <= r2 <= 100e3:
                continue
            for r1 in series_values(E12):
                if not 1e3 <= r1 <= 100e3:
                    continue
                v = vin * r2 / (r1 + r2)
                if v > a.vout + 1e-9:
                    continue
                score = (a.vout - v) + abs(math.log10((r1 + r2) / 30e3)) * 0.05
                if best is None or score < best[0]:
                    best = (score, r1, r2)
        if best is None:
            raise SystemExit("divider: no E12 pair found")
        _, a.r1, a.r2 = best
        r.add("", f"suggested E12 pair for ≤ {a.vout} V: R1 (top) = {fmt(a.r1, 'Ω')}, "
                  f"R2 (bottom) = {fmt(a.r2, 'Ω')}")
    r1, r2 = a.r1, a.r2
    r2_eff = r2 if not a.load else r2 * a.load / (r2 + a.load)
    vout = vin * r2_eff / (r1 + r2_eff)
    tol = a.tolerance / 100
    v_hi = vin * (1 + a.vin_tol / 100) * r2_eff * (1 + tol) / (r1 * (1 - tol) + r2_eff * (1 + tol))
    i = vin / (r1 + r2_eff)
    r.val("vout", round(vout, 3), f"Vout = {vout:.3f} V (worst case high {v_hi:.3f} V with "
                                  f"{a.tolerance:g} % resistors, Vin +{a.vin_tol:g} %)")
    r.val("current_ma", round(i * 1e3, 3), f"divider current = {i * 1e3:.3g} mA, "
                                           f"source impedance ≈ {fmt(r1 * r2_eff / (r1 + r2_eff), 'Ω')}")
    r.values["vout_worst_high"] = round(v_hi, 3)
    if a.vmax is not None:
        if v_hi > a.vmax:
            r.add("FAIL", f"worst case {v_hi:.2f} V exceeds the input maximum {a.vmax} V")
        elif v_hi > a.vmax - 0.1:
            r.add("WARN", f"worst case {v_hi:.2f} V is within 0.1 V of the input maximum {a.vmax} V")
        else:
            r.add("OK", f"worst case stays under the {a.vmax} V input maximum")
    if a.vih is not None:
        v_lo = vin * (1 - a.vin_tol / 100) * r2_eff * (1 - tol) / (r1 * (1 + tol) + r2_eff * (1 - tol))
        if v_lo < a.vih:
            r.add("FAIL", f"worst case low {v_lo:.2f} V is below the input HIGH threshold {a.vih} V")
        else:
            r.add("OK", f"worst case low {v_lo:.2f} V is a valid HIGH (≥ {a.vih} V)")
    zsrc = r1 * r2_eff / (r1 + r2_eff)
    if a.adc and zsrc > 10e3:
        r.add("WARN", f"source impedance {fmt(zsrc, 'Ω')} > 10 kΩ: ADC readings sag; add 100 nF "
                      "from output to GND or use smaller resistors")
    if a.signal_hz and zsrc * a.pin_pf * 1e-12 * 2 * math.pi * a.signal_hz > 0.3:
        r.add("WARN", f"edge rounding at {a.signal_hz:g} Hz with {fmt(zsrc, 'Ω')} and "
                      f"{a.pin_pf:g} pF: use smaller resistors or a level shifter")
    if a.battery and i > 50e-6:
        r.add("WARN", f"{i * 1e6:.0f} µA flows all the time: on battery use ≥ 1 MΩ total or "
                      "switch the divider with a MOSFET")
    return r


def led(a) -> Report:
    r = Report("led")
    i = a.ma / 1e3
    if a.vsupply <= a.vf:
        r.add("FAIL", f"supply {a.vsupply} V is not above the LED forward voltage {a.vf} V")
        return r
    rcalc = (a.vsupply - a.vf) / i
    rstd = nearest_up(rcalc, E12)
    iact = (a.vsupply - a.vf) / rstd
    p = iact ** 2 * rstd
    r.val("r_ohm", rstd, f"R = {fmt(rcalc, 'Ω')} → use {fmt(rstd, 'Ω')} (E12), "
                         f"I = {iact * 1e3:.1f} mA, resistor {p * 1e3:.0f} mW")
    r.values["i_ma"] = round(iact * 1e3, 2)
    if p > 0.125:
        r.add("WARN", f"{p * 1e3:.0f} mW is more than a 1/8 W resistor; use 1/4 W or bigger")
    if a.pin_max_ma is not None:
        if iact * 1e3 > a.pin_max_ma:
            r.add("FAIL", f"{iact * 1e3:.1f} mA exceeds the pin limit {a.pin_max_ma} mA: use a "
                          "transistor or less current")
        else:
            r.add("OK", f"within the {a.pin_max_ma} mA pin limit")
    return r


def ldo(a) -> Report:
    r = Report("ldo")
    i = a.ma / 1e3
    p = (a.vin - a.vout) * i + a.vin * a.iq_ma / 1e3
    theta = a.theta_ja if a.theta_ja else THETA_JA[a.package]
    tj = a.ambient + p * theta
    r.val("p_w", round(p, 3), f"dissipation = ({a.vin} − {a.vout}) V × {a.ma:g} mA = {p:.2f} W")
    r.val("tj_c", round(tj, 1), f"junction ≈ {a.ambient:g} °C + {p:.2f} W × {theta:g} °C/W "
                                f"= {tj:.0f} °C")
    if a.vin - a.vout < a.dropout:
        r.add("FAIL", f"headroom {a.vin - a.vout:.2f} V is below the dropout {a.dropout} V: output "
                      "sags (AMS1117 needs ~1.1 V; use an LDO like ME6211/AP2112 or a buck)")
    if tj > 125:
        r.add("FAIL", f"{tj:.0f} °C exceeds 125 °C: thermal shutdown. Use a buck converter or "
                      "lower the input voltage")
    elif tj > 100:
        r.add("WARN", f"{tj:.0f} °C: hot, little margin (also heats any sensor in the enclosure)")
    else:
        r.add("OK", "thermal margin OK")
    r.values["eff_pct"] = round(100 * a.vout / a.vin, 1)
    r.add("", f"efficiency ≈ {100 * a.vout / a.vin:.0f} % (a linear regulator wastes the rest as heat)")
    return r


def battery(a) -> Report:
    r = Report("battery")
    if a.period_s <= 0 or a.active_s > a.period_s:
        raise SystemExit("battery: need 0 < active-s ≤ period-s")
    duty = a.active_s / a.period_s
    avg = a.active_ma * duty + a.sleep_ma * (1 - duty) + a.quiescent_ma
    usable = a.mah * a.derate
    hours = usable / avg
    days = hours / 24
    # self discharge: lose pct per month of the full capacity
    if a.self_discharge_pct_month:
        loss_per_h = a.mah * a.self_discharge_pct_month / 100 / (30 * 24)
        hours = usable / (avg + loss_per_h)
        days = hours / 24
    r.val("avg_ma", round(avg, 4), f"average current = {avg:.3g} mA "
                                   f"(active {a.active_ma:g} mA × {duty * 100:.2g} % + sleep "
                                   f"{a.sleep_ma:g} mA + always-on {a.quiescent_ma:g} mA)")
    r.val("days", round(days, 1), f"life ≈ {days:.1f} days ({usable:.0f} mAh usable of {a.mah:g})")
    if a.target_days:
        if days < a.target_days:
            need = usable / (a.target_days * 24)
            r.add("FAIL", f"{days:.0f} days < required {a.target_days:g}: average must drop to "
                          f"{need:.3g} mA (sleep longer, shorter active time, remove always-on loads "
                          "like the dev board's USB-UART and LED)")
        else:
            r.add("OK", f"meets the {a.target_days:g}-day requirement")
    if a.sleep_ma >= 1:
        r.add("WARN", f"sleep current {a.sleep_ma:g} mA is dev-board level; a bare module or a "
                      "low-power board sleeps at 0.01-0.2 mA")
    return r


def rc(a) -> Report:
    r = Report("rc")
    tau = a.r * a.c
    fc = 1 / (2 * math.pi * tau)
    t = -tau * math.log(1 - a.threshold) if 0 < a.threshold < 1 else float("nan")
    r.val("tau_s", tau, f"τ = R·C = {fmt(tau, 's')}, cutoff = {fmt(fc, 'Hz')}")
    r.val("t_threshold_s", t, f"time to {a.threshold * 100:g} % of the step = {fmt(t, 's')}")
    if a.debounce_ms is not None:
        if t * 1e3 < a.debounce_ms:
            r.add("WARN", f"{t * 1e3:.2g} ms is shorter than the {a.debounce_ms:g} ms bounce time")
        else:
            r.add("OK", f"covers {a.debounce_ms:g} ms of contact bounce")
    if a.signal_hz is not None:
        if a.signal_hz > fc / 3:
            r.add("WARN", f"{a.signal_hz:g} Hz is close to/above the {fmt(fc, 'Hz')} cutoff: "
                          "the signal will be attenuated")
        else:
            r.add("OK", f"{a.signal_hz:g} Hz passes, noise above {fmt(fc, 'Hz')} is filtered")
    return r


def mosfet(a) -> Report:
    r = Report("mosfet")
    i = a.ma / 1e3
    rds = a.rds_on
    if a.vgs < a.rds_spec_vgs - 1e-9:
        # Rds(on) is only guaranteed at the spec Vgs; below it, estimate generously.
        if a.vgs_th_max is not None and a.vgs <= a.vgs_th_max + 0.5:
            r.add("FAIL", f"gate drive {a.vgs} V is within 0.5 V of Vgs(th) max {a.vgs_th_max} V: "
                          "the MOSFET will barely turn on. Use a logic-level part with Rds(on) "
                          f"specified at ≤ {a.vgs} V (e.g. AO3400, IRLZ44N at 5 V) or a gate driver")
            rds = rds * 10
        else:
            r.add("WARN", f"Rds(on) is specified at {a.rds_spec_vgs} V but the gate gets {a.vgs} V: "
                          "assume ~2× Rds(on); check the datasheet curve for Vgs = "
                          f"{a.vgs} V")
            rds = rds * 2
    else:
        r.add("OK", f"gate drive {a.vgs} V ≥ the {a.rds_spec_vgs} V where Rds(on) is specified")
    p = i ** 2 * rds
    tj = a.ambient + p * a.theta_ja
    r.val("p_w", round(p, 3), f"conduction loss = ({i:.2g} A)² × {fmt(rds, 'Ω')} = {p:.2f} W")
    r.val("tj_c", round(tj, 1), f"junction ≈ {tj:.0f} °C (θJA {a.theta_ja:g} °C/W)")
    if tj > 125:
        r.add("FAIL", f"{tj:.0f} °C: too hot. Lower Rds(on), add a heatsink, or a bigger package")
    elif tj > 90:
        r.add("WARN", f"{tj:.0f} °C: hot to the touch, heats the enclosure")
    if a.inductive:
        r.add("WARN", "inductive load: add a flyback diode across the load (1N5819/1N4007), "
                      "cathode to +V")
    r.add("", "add 100 kΩ gate-to-source pull-down so the load stays off while the MCU boots, "
              "and ~100 Ω in series with the gate")
    return r


def bjt(a) -> Report:
    r = Report("bjt")
    ib_needed = a.ic_ma / a.hfe_min * a.overdrive
    rb = (a.vdrive - a.vbe) / (ib_needed / 1e3)
    rb_std = 0.0
    for v in reversed(series_values(E12)):          # largest standard value ≤ rb
        if v <= rb:
            rb_std = v
            break
    ib = (a.vdrive - a.vbe) / rb_std * 1e3 if rb_std else float("inf")
    r.val("rb_ohm", rb_std, f"Rb ≤ {fmt(rb, 'Ω')} → use {fmt(rb_std, 'Ω')} (E12), "
                            f"Ib = {ib:.2f} mA (×{a.overdrive:g} overdrive for saturation)")
    r.values["ib_ma"] = round(ib, 3)
    if a.pin_max_ma is not None and ib > a.pin_max_ma:
        r.add("FAIL", f"base current {ib:.1f} mA exceeds the pin limit {a.pin_max_ma} mA: use a "
                      "Darlington/ULN2003 or a logic-level MOSFET")
    if a.ic_ma > a.ic_max_ma:
        r.add("FAIL", f"{a.ic_ma:g} mA exceeds the transistor's {a.ic_max_ma:g} mA rating "
                      "(2N2222/BC337 ≈ 600-800 mA, 2N3904/BC547 ≈ 100-200 mA)")
    elif a.ic_ma > 0.7 * a.ic_max_ma:
        r.add("WARN", f"{a.ic_ma:g} mA is > 70 % of the transistor's {a.ic_max_ma:g} mA rating")
    else:
        r.add("OK", "collector current within rating")
    r.add("", "relay/solenoid coil: add a flyback diode (1N4007/1N4148) across the coil, "
              "cathode to +V")
    return r


def pullup(a) -> Report:
    r = Report("pullup")
    rs = a.r or [4.7e3]
    req = 1 / sum(1 / x for x in rs)
    c = a.cbus_pf * 1e-12
    tr = 0.8473 * req * c
    limit = {"standard": 1000e-9, "fast": 300e-9, "fast+": 120e-9}[a.mode]
    rmin = (a.vcc - 0.4) / (a.sink_ma / 1e3)
    sink = (a.vcc - 0.4) / req * 1e3
    r.val("r_eq_ohm", round(req), f"combined pull-up = {fmt(req, 'Ω')}"
                                  + (f" ({len(rs)} in parallel)" if len(rs) > 1 else ""))
    r.val("rise_ns", round(tr * 1e9), f"rise time ≈ 0.85·R·C = {tr * 1e9:.0f} ns "
                                      f"(limit {limit * 1e9:.0f} ns for {a.mode} mode)")
    r.values["sink_ma"] = round(sink, 2)
    if tr > limit:
        r.add("FAIL", f"too slow for {a.mode} mode: lower the pull-up, shorten wires, or use "
                      "100 kHz (standard)")
    else:
        r.add("OK", "rise time within the bus spec")
    if req < rmin:
        r.add("FAIL", f"{fmt(req, 'Ω')} needs {sink:.1f} mA to pull LOW, above the "
                      f"{a.sink_ma:g} mA spec: remove pull-ups from some modules (solder jumpers)")
    if a.cbus_pf > 400:
        r.add("FAIL", f"{a.cbus_pf:g} pF exceeds the 400 pF I2C bus limit: shorter wires, "
                      "fewer modules, or an I2C buffer (P82B715) for long runs")
    if a.pull_to_v is not None and a.pull_to_v > a.vcc + 0.3:
        r.add("FAIL", f"pull-ups go to {a.pull_to_v} V on a {a.vcc} V bus: the MCU pins see "
                      f"{a.pull_to_v} V. Move them to {a.vcc} V or use a level shifter")
    return r


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="JSON output")
    sub = ap.add_subparsers(dest="cmd", required=True)
    V = parse_si

    p = sub.add_parser("divider", help="resistor divider / 5 V → 3.3 V input")
    p.add_argument("--vin", type=V, required=True)
    p.add_argument("--r1", type=V, help="top resistor (Vin side)")
    p.add_argument("--r2", type=V, help="bottom resistor (GND side)")
    p.add_argument("--vout", type=V, help="target, to get an E12 suggestion")
    p.add_argument("--load", type=V, help="load resistance on the output (ohm)")
    p.add_argument("--vmax", type=V, help="max allowed input voltage of the receiving pin")
    p.add_argument("--vih", type=V, help="min HIGH voltage the receiving pin needs")
    p.add_argument("--tolerance", type=float, default=5.0, help="resistor tolerance %%")
    p.add_argument("--vin-tol", type=float, default=5.0, help="Vin tolerance %%")
    p.add_argument("--adc", action="store_true", help="output goes to an ADC")
    p.add_argument("--battery", action="store_true", help="device runs on battery")
    p.add_argument("--signal-hz", type=V, help="signal frequency through the divider")
    p.add_argument("--pin-pf", type=float, default=10.0, help="pin + wire capacitance (pF)")
    p.set_defaults(fn=divider)

    p = sub.add_parser("led", help="LED series resistor")
    p.add_argument("--vsupply", type=V, required=True)
    p.add_argument("--vf", type=V, required=True, help="forward voltage (red 2.0, blue/white 3.0)")
    p.add_argument("--ma", type=V, required=True)
    p.add_argument("--pin-max-ma", type=float, help="GPIO limit (ESP32 ~20-40, AVR 20, RP2040 12)")
    p.set_defaults(fn=led)

    p = sub.add_parser("ldo", help="linear regulator heat")
    p.add_argument("--vin", type=V, required=True)
    p.add_argument("--vout", type=V, required=True)
    p.add_argument("--ma", type=V, required=True, help="load current (mA)")
    p.add_argument("--package", choices=sorted(THETA_JA), default="sot223")
    p.add_argument("--theta-ja", type=float, help="override °C/W")
    p.add_argument("--ambient", type=float, default=25.0, help="°C (inside the enclosure!)")
    p.add_argument("--dropout", type=float, default=1.1, help="V (AMS1117 1.1, ME6211 0.1)")
    p.add_argument("--iq-ma", type=float, default=5.0, help="quiescent current (mA)")
    p.set_defaults(fn=ldo)

    p = sub.add_parser("battery", help="battery life with duty cycle")
    p.add_argument("--mah", type=V, required=True)
    p.add_argument("--active-ma", type=V, required=True)
    p.add_argument("--active-s", type=V, required=True)
    p.add_argument("--period-s", type=V, required=True)
    p.add_argument("--sleep-ma", type=V, default=0.01)
    p.add_argument("--quiescent-ma", type=V, default=0.0,
                   help="always-on loads: regulator Iq, LEDs, dividers, sensors")
    p.add_argument("--derate", type=float, default=0.8, help="usable fraction (cold, aging)")
    p.add_argument("--self-discharge-pct-month", type=float, default=0.0)
    p.add_argument("--target-days", type=float)
    p.set_defaults(fn=battery)

    p = sub.add_parser("rc", help="RC time constant / filter / debounce")
    p.add_argument("--r", type=V, required=True)
    p.add_argument("--c", type=V, required=True)
    p.add_argument("--threshold", type=float, default=0.63, help="fraction of the step (0-1)")
    p.add_argument("--debounce-ms", type=float)
    p.add_argument("--signal-hz", type=V)
    p.set_defaults(fn=rc)

    p = sub.add_parser("mosfet", help="N-MOSFET low-side switch")
    p.add_argument("--vgs", type=V, required=True, help="gate drive = MCU logic voltage")
    p.add_argument("--rds-on", type=V, required=True, help="Rds(on) from the datasheet, ohm (50m)")
    p.add_argument("--rds-spec-vgs", type=V, required=True, help="Vgs at which Rds(on) is given")
    p.add_argument("--vgs-th-max", type=V, help="Vgs(th) maximum")
    p.add_argument("--ma", type=V, required=True, help="load current (mA)")
    p.add_argument("--theta-ja", type=float, default=62.0, help="°C/W (TO-220 free air 62)")
    p.add_argument("--ambient", type=float, default=25.0)
    p.add_argument("--inductive", action="store_true", help="motor, relay, solenoid, pump")
    p.set_defaults(fn=mosfet)

    p = sub.add_parser("bjt", help="NPN low-side switch")
    p.add_argument("--vdrive", type=V, required=True)
    p.add_argument("--ic-ma", type=V, required=True, help="load (coil) current, mA")
    p.add_argument("--hfe-min", type=float, default=100.0)
    p.add_argument("--overdrive", type=float, default=5.0)
    p.add_argument("--vbe", type=float, default=0.7)
    p.add_argument("--ic-max-ma", type=float, default=600.0)
    p.add_argument("--pin-max-ma", type=float, default=12.0)
    p.set_defaults(fn=bjt)

    p = sub.add_parser("pullup", help="I2C pull-up / rise time")
    p.add_argument("--vcc", type=V, required=True)
    p.add_argument("--r", type=V, action="append", help="each pull-up on the bus (repeat)")
    p.add_argument("--cbus-pf", type=float, default=100.0,
                   help="bus capacitance: ~10 pF per module + ~50-100 pF per metre of wire")
    p.add_argument("--mode", choices=["standard", "fast", "fast+"], default="standard")
    p.add_argument("--sink-ma", type=float, default=3.0)
    p.add_argument("--pull-to-v", type=V, help="voltage the module pull-ups go to")
    p.set_defaults(fn=pullup)
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        rep = a.fn(a)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    return rep.emit(a.json)


if __name__ == "__main__":
    sys.exit(main())
