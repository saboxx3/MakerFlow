#!/usr/bin/env python3
"""
Size an enclosure for a maker project from its bom.json, check heat, sensor placement,
radio, environment and connectors, and write a parametric OpenSCAD box (3D print) or the
inner dimensions for a laser-cut or off-the-shelf box.

  python enclosure.py bom.json                       # report
  python enclosure.py bom.json --scad box.scad       # + OpenSCAD file (box + lid)
  python enclosure.py bom.json --markdown            # Enclosure section for maker-project.md
  python enclosure.py bom.json --geometry model.json # numbers for any CAD/MCP modelling tool
  python enclosure.py --dims                         # module size table

The BOM is the same file check_parts.py reads, plus an optional "enclosure" block:

  "enclosure": {
    "environment": "indoor" | "outdoor_sheltered" | "outdoor" | "wet",
    "process": "fdm" | "laser" | "stock",
    "material": "PLA" | "PETG" | "ASA" | "ABS" | "acrylic" | "plywood" | "aluminium",
    "wall_mm": 2.4, "gap_mm": 4, "ambient_max_c": 35, "max_rise_c": 10,
    "extra": [{"id": "batt", "size_mm": [77, 21, 21], "heat_w": 0}],
    "placement": {"bme280": "vent", "soil_capacitive#1": "outside"},
    "connectors": [{"type": "usb", "wall": "front"}, {"type": "gland_pg7", "wall": "bottom"}],
    "sizes": {"relay_3v3_trigger": [50, 26, 19]}
  }

Exit codes: 0 no FAIL, 4 at least one FAIL, 2 usage problem.
Sizes are typical hobby modules; measure the real module before printing (calipers win).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "compatibility-check" / "scripts"))

import check_parts as CP  # noqa: E402

# ---------------------------------------------------------------------------
# Typical module sizes (L x W x H mm, H incl. components, excl. pin headers below the board)
# and default placement: inside | vent (needs outside air) | window (needs an opening to
# see/sense through) | outside (probe or actuator outside the box, cable through a gland)
# ---------------------------------------------------------------------------

DIMS: dict[str, dict] = {
    # boards
    "esp32dev": {"size": [55, 28, 13], "holes": None},
    "esp32-s3-devkitc-1": {"size": [70, 26, 13], "holes": None},
    "esp32-c3-devkitm-1": {"size": [55, 26, 13], "holes": None},
    "d1_mini": {"size": [35, 26, 8], "holes": None},
    "uno": {"size": [69, 54, 15],
            "holes": [[13.97, 2.54], [15.24, 50.8], [66.04, 7.62], [66.04, 35.56]], "hole_d": 3.2},
    "nanoatmega328": {"size": [45, 18, 8], "holes": None},
    "megaatmega2560": {"size": [102, 54, 15], "holes": None},
    "pico": {"size": [51, 21, 4], "holes": [[2.0, 4.8], [2.0, 16.2], [49.0, 4.8], [49.0, 16.2]],
             "hole_d": 2.1},
    "rpipicow": {"size": [51, 21, 4], "holes": [[2.0, 4.8], [2.0, 16.2], [49.0, 4.8], [49.0, 16.2]],
                 "hole_d": 2.1},
    # parts
    "bme280": {"size": [13, 10, 3], "place": "vent"},
    "bmp280": {"size": [13, 10, 3], "place": "vent"},
    "aht20": {"size": [16, 11, 3], "place": "vent"},
    "sht31": {"size": [18, 13, 3], "place": "vent"},
    "dht11": {"size": [16, 12, 6], "place": "vent"},
    "dht22": {"size": [28, 15, 8], "place": "vent"},
    "ds18b20": {"size": [0, 0, 0], "place": "outside"},
    "lm35": {"size": [5, 5, 5], "place": "vent"},
    "bh1750": {"size": [19, 14, 4], "place": "window"},
    "mq2": {"size": [32, 20, 22], "place": "vent", "heat_w": 0.75},
    "soil_capacitive": {"size": [0, 0, 0], "place": "outside"},
    "soil_resistive": {"size": [0, 0, 0], "place": "outside"},
    "hc_sr04": {"size": [45, 20, 15], "place": "window"},
    "hc_sr04p": {"size": [45, 20, 15], "place": "window"},
    "vl53l0x": {"size": [25, 11, 3], "place": "window"},
    "pir_hc_sr501": {"size": [32, 24, 25], "place": "window"},
    "pir_am312": {"size": [12, 12, 25], "place": "window"},
    "mpu6050": {"size": [21, 16, 3], "place": "inside"},
    "ds3231": {"size": [38, 22, 14], "place": "inside"},
    "ssd1306": {"size": [27, 27, 4], "place": "window"},
    "lcd1602_i2c": {"size": [80, 36, 20], "place": "window"},
    "ili9341": {"size": [86, 50, 6], "place": "window"},
    "max7219_matrix": {"size": [32, 32, 15], "place": "window"},
    "sg90": {"size": [23, 12, 29], "place": "outside"},
    "mg996r": {"size": [41, 20, 38], "place": "outside"},
    "pca9685": {"size": [62, 25, 10], "place": "inside"},
    "relay_5v": {"size": [50, 26, 19], "place": "inside"},
    "relay_3v3_trigger": {"size": [50, 26, 19], "place": "inside"},
    "ws2812b": {"size": [0, 0, 0], "place": "outside"},
    "stepper_28byj48": {"size": [35, 32, 15], "place": "inside", "note": "ULN2003 board inside, motor outside"},
    "l298n": {"size": [43, 43, 27], "place": "inside"},
    "tb6612fng": {"size": [20, 20, 4], "place": "inside"},
    "drv8833": {"size": [18, 16, 4], "place": "inside"},
    "mfrc522": {"size": [60, 40, 5], "place": "inside", "note": "reads through ≤ 3 mm plastic, not metal"},
    "pn532": {"size": [43, 41, 5], "place": "inside", "note": "reads through ≤ 3 mm plastic, not metal"},
    "sd_spi": {"size": [42, 24, 6], "place": "inside"},
    "sd_spi_3v3": {"size": [18, 18, 4], "place": "inside"},
    "neo6m": {"size": [36, 26, 10], "place": "inside", "note": "patch antenna facing the sky, no metal above"},
    "hc05": {"size": [37, 16, 5], "place": "inside"},
    "tca9548a": {"size": [21, 18, 3], "place": "inside"},
    "ads1115": {"size": [28, 17, 3], "place": "inside"},
    "ina219": {"size": [25, 23, 4], "place": "inside"},
    "mcp23017": {"size": [30, 20, 4], "place": "inside"},
}

# Wall openings: diameter (round) or [w, h] (rectangular), mm. Glands: thread size.
CONNECTORS = {
    "usb": [12, 7], "usb_c": [10, 4.5], "dc_barrel": 8, "button_12": 12, "button_16": 16,
    "toggle": 6.5, "led_5mm": 5, "gland_pg7": 12.5, "gland_pg9": 15.2, "gland_m12": 12,
    "gland_m16": 16, "sma": 6.5, "vent_membrane_m12": 12, "oled_096": [26, 15],
    "lcd1602": [72, 25], "hc_sr04": [42, 17], "pir_dome": 23,
}

MATERIAL = {   # max continuous °C, UV ok, RF transparent
    "PLA": (50, False, True), "PETG": (70, False, True), "ASA": (85, True, True),
    "ABS": (85, False, True), "acrylic": (70, False, True), "plywood": (60, False, True),
    "aluminium": (150, True, False), "steel": (150, True, False),
}

IP_FOR = {"indoor": "IP20", "outdoor_sheltered": "IP54", "outdoor": "IP65", "wet": "IP67"}

H_SEALED = 5.0      # W/(m²·K) natural convection, plastic box, conservative

STOCK_BOXES = [     # common ABS junction boxes, inner-ish L x W x H mm (check the listing)
    [83, 58, 33], [100, 68, 50], [115, 90, 55], [150, 110, 70], [158, 90, 60],
    [200, 120, 75], [200, 150, 100], [250, 200, 100],
]


class Finding:
    def __init__(self, level, area, msg):
        self.level, self.area, self.msg = level, area, msg


def pack(items, gap):
    """Shelf-pack footprints. items: list of (id, L, W). Returns (inner_L, inner_W, positions)."""
    if not items:
        return 40.0, 30.0, {}
    items = sorted(items, key=lambda t: (-max(t[1], t[2]), -min(t[1], t[2])))
    longest = max(max(L, W) for _, L, W in items)
    area = sum((L + gap) * (W + gap) for _, L, W in items)
    best = None
    width_candidates = sorted({longest + gap} | {round(longest + gap + k * 5) for k in range(0, 40)})
    for limit in width_candidates:
        x = y = shelf_h = 0.0
        pos = {}
        used_w = 0.0
        for iid, L, W in items:
            l, w = (L, W) if L >= W else (W, L)
            if x + l > limit + 1e-6:
                y += shelf_h + gap
                x, shelf_h = 0.0, 0.0
            pos[iid] = (x + gap, y + gap, l, w)
            x += l + gap
            used_w = max(used_w, x)
            shelf_h = max(shelf_h, w)
        total_l = used_w + gap
        total_w = y + shelf_h + 2 * gap
        aspect = max(total_l, total_w) / min(total_l, total_w)
        score = total_l * total_w * (1 + max(0, aspect - 1.8))
        if best is None or score < best[0]:
            best = (score, total_l, total_w, pos)
        if total_l * total_w < area * 0.9:
            break
    _, L, W, pos = best
    return round(L, 1), round(W, 1), pos


class Enclosure:
    def __init__(self, bom: dict):
        self.bom = bom
        self.cfg = dict(bom.get("enclosure", {}))
        self.env = self.cfg.get("environment", "indoor")
        if self.env not in IP_FOR:
            raise CP.UsageError(f"environment must be one of {', '.join(IP_FOR)}")
        self.process = self.cfg.get("process", "fdm")
        default_mat = {"indoor": "PLA", "outdoor_sheltered": "PETG"}.get(self.env, "ASA")
        if self.process == "laser":
            default_mat = "acrylic"
        self.material = self.cfg.get("material", default_mat)
        if self.material not in MATERIAL:
            raise CP.UsageError(f"material must be one of {', '.join(MATERIAL)}")
        self.wall = float(self.cfg.get("wall_mm", 3.0 if self.process == "laser" else 2.4))
        self.gap = float(self.cfg.get("gap_mm", 4.0))
        self.ambient = float(self.cfg.get("ambient_max_c", 35.0))
        self.max_rise = float(self.cfg.get("max_rise_c", 10.0))
        self.findings: list[Finding] = []
        self.checker = CP.Checker(bom).run()
        self.items: list[dict] = []

    def add(self, level, area, msg):
        self.findings.append(Finding(level, area, msg))

    # ------------------------------------------------------------------
    def collect(self):
        c = self.checker
        sizes = self.cfg.get("sizes", {})
        places = self.cfg.get("placement", {})
        bk = c.board_key
        bd = DIMS.get(bk, {"size": [60, 30, 13], "holes": None})
        board_heat = (c.board.get("mcu_ma", 80) * 5.0) / 1000.0
        self.items.append({"id": "board", "key": bk, "size": sizes.get("board", bd["size"]),
                           "place": "inside", "heat_w": float(self.cfg.get("board_heat_w", board_heat)),
                           "holes": bd.get("holes"), "hole_d": bd.get("hole_d", 3.0),
                           "measured": "board" in sizes})
        for p in c.parts:
            d = DIMS.get(p.key, {})
            size = sizes.get(p.id) or sizes.get(p.key) or d.get("size")
            place = places.get(p.id) or places.get(p.key) or d.get("place", "inside")
            if p.rail == "external" and p.key in ("sg90", "mg996r"):
                place = places.get(p.id, "outside")
            if size is None:
                size = [30, 20, 10]
                self.add("WARN", "size", f"{p.id}: no size known, assumed 30×20×10 mm; measure it "
                                         "and set enclosure.sizes")
            heat = d.get("heat_w")
            if heat is None:
                heat = p.typ_ma() * (p.rail_v or 3.3) / 1000.0 if p.rail != "external" else 0.0
            self.items.append({"id": p.id, "key": p.key, "size": size, "place": place,
                               "heat_w": round(heat, 3), "note": d.get("note"),
                               "measured": p.id in sizes or p.key in sizes})
        for e in self.cfg.get("extra", []):
            self.items.append({"id": e["id"], "key": e.get("key", e["id"]), "size": e["size_mm"],
                               "place": e.get("place", "inside"), "heat_w": e.get("heat_w", 0.0),
                               "measured": True})
        # the board regulator: drop from 5 V to 3.3 V for everything on 3V3
        r3 = c.power.get("r3_typ", 0) if hasattr(c, "power") else 0
        if r3:
            ldo_w = (5.0 - 3.3) * r3 / 1000.0
            self.items[0]["heat_w"] = round(self.items[0]["heat_w"] + ldo_w, 3)

    def layout(self):
        inside = [i for i in self.items if i["place"] != "outside" and i["size"][0] > 0]
        fp = [(i["id"], float(i["size"][0]), float(i["size"][1])) for i in inside]
        L, W, pos = pack(fp, self.gap)
        standoff = 5.0
        tall = max((float(i["size"][2]) for i in inside), default=10.0)
        H = round(standoff + tall + self.gap + 5.0, 1)   # 5 mm for wires above parts
        self.inner = [L, W, H]
        self.outer = [round(L + 2 * self.wall, 1), round(W + 2 * self.wall, 1),
                      round(H + 2 * self.wall, 1)]
        self.positions = pos
        self.standoff = standoff

    # ------------------------------------------------------------------
    def thermal(self):
        inside_heat = sum(i["heat_w"] for i in self.items if i["place"] != "outside")
        L, W, H = (v / 1000.0 for v in self.outer)
        area = 2 * (L * W + L * H + W * H)
        rise = inside_heat / (H_SEALED * area)
        self.heat_w, self.rise_c, self.area_m2 = inside_heat, rise, area
        self.vent_mm2 = 0.0
        tmax, _, _ = MATERIAL[self.material]
        inside_t = self.ambient + rise
        if rise > self.max_rise:
            # chimney flow estimate: Q = P / (rho*cp*dT), v ≈ 0.1 m/s, ×2 for grille blockage
            q = inside_heat / (1.2 * 1005 * self.max_rise)
            self.vent_mm2 = round(q / 0.1 * 2 * 1e6)
            self.add("WARN", "heat", f"sealed box rises ~{rise:.0f} °C above ambient "
                                     f"({inside_heat:.2f} W in {area * 1e4:.0f} cm²): add vents "
                                     f"≈ {self.vent_mm2} mm² low on one side and the same high on "
                                     "the opposite side, or move the heat source out")
        else:
            self.add("OK", "heat", f"sealed box rises ~{rise:.1f} °C ({inside_heat:.2f} W)")
        if inside_t + 10 > tmax:
            self.add("FAIL", "material", f"{self.material} softens near {tmax} °C; inside can reach "
                                         f"{inside_t:.0f} °C (+ sun): use "
                                         + ("ASA/ABS" if tmax < 80 else "a lighter colour/shade"))
        if self.env.startswith("outdoor") or self.env == "wet":
            _, uv_ok, _ = MATERIAL[self.material]
            if not uv_ok and self.env == "outdoor":
                self.add("WARN", "material", f"{self.material} degrades in UV: use ASA, paint it, or "
                                             "use a stock ABS/PC junction box")
            self.add("INFO", "heat", "in direct sun a dark box gains +15-25 °C: light colour, "
                                     "shade, or a radiation shield for sensors")

    def sensors(self):
        heat_sources = [i for i in self.items if i["place"] != "outside" and i["heat_w"] >= 0.2]
        for i in self.items:
            if i["place"] == "vent":
                if heat_sources and not self.cfg.get("separate_chamber"):
                    offset = self.rise_c if self.rise_c else 1.0
                    self.add("WARN", "sensor", f"{i['id']} measures air inside a box with "
                                               f"{', '.join(h['id'] for h in heat_sources)} "
                                               f"(~{offset:.1f} °C warmer): put it in a vented "
                                               "chamber below the electronics, on a 10 cm cable outside, "
                                               "or in a radiation shield; set \"separate_chamber\": true "
                                               "once designed")
                else:
                    self.add("OK", "sensor", f"{i['id']} gets outside air (vent/chamber)")
            if i["place"] == "window":
                self.add("INFO", "window", f"{i['id']}: needs an opening or window in the wall/lid "
                                           "(see the connector list)")
            if i.get("note"):
                self.add("INFO", "part", f"{i['id']}: {i['note']}")
        outside = [i["id"] for i in self.items if i["place"] == "outside"]
        glands = [c for c in self.cfg.get("connectors", []) if c["type"].startswith("gland")]
        if outside and not glands and self.env != "indoor":
            self.add("WARN", "cable", f"{', '.join(outside)} are outside the box but no cable gland "
                                      "is listed: add gland_pg7 (3-6.5 mm cable) per cable bundle")
        if outside:
            self.add("INFO", "cable", f"outside: {', '.join(outside)}; strain relief + drip loop "
                                      "on every cable")

    def radio(self):
        radios = self.checker.board.get("radio", [])
        uses = self.checker.wifi or "ble" in self.checker.needs
        _, _, rf_ok = MATERIAL[self.material]
        if radios and uses and not rf_ok:
            self.add("FAIL", "radio", f"{self.material} box blocks Wi-Fi/BLE: use a plastic box, a "
                                      "plastic window over the antenna, or a board with an external "
                                      "antenna (u.FL + SMA through the wall)")
        elif radios and uses:
            self.add("INFO", "radio", "keep the module antenna ≥ 10 mm from metal, batteries and "
                                      "wires; it should be at a wall, not under the display")

    def environment(self):
        ip = IP_FOR[self.env]
        self.ip = ip
        if self.env in ("outdoor", "wet"):
            vents = [c for c in self.cfg.get("connectors", []) if c["type"].startswith("vent_membrane")]
            if self.vent_mm2 and not vents:
                self.add("WARN", "ip", f"{ip} and open vents conflict: use a breathable membrane vent "
                                       "(vent_membrane_m12) + a drip-shielded chamber for sensors")
            if not vents:
                self.add("INFO", "ip", "sealed outdoor boxes collect condensation: add a membrane "
                                       "vent and put cable entries at the bottom")
        if self.process == "fdm" and self.env in ("outdoor", "wet"):
            self.add("INFO", "ip", "FDM prints are not waterproof by default: ≥ 3 perimeters, "
                                   "a gasket (TPU or O-ring cord) in the lid groove, or a stock box")
        usb = [c for c in self.cfg.get("connectors", []) if c["type"] in ("usb", "usb_c")]
        if not usb:
            self.add("INFO", "access", "no USB opening listed: plan how to reflash (USB cut-out, "
                                       "lid that opens without tools, or OTA)")

    def run(self):
        self.collect()
        self.layout()
        self.thermal()
        self.sensors()
        self.radio()
        self.environment()
        self.stock = next((b for b in STOCK_BOXES if all(
            x >= y for x, y in zip(sorted(b, reverse=True)[:2], sorted(self.inner[:2], reverse=True)))
            and b[2] >= self.inner[2]), None)
        return self

    @property
    def failed(self):
        return any(f.level == "FAIL" for f in self.findings)

    # ------------------------------------------------------------------
    def text(self) -> str:
        L, W, H = self.inner
        oL, oW, oH = self.outer
        out = [f"[ENCLOSURE] {self.env} ({self.ip}), {self.process}, {self.material}, wall "
               f"{self.wall:g} mm",
               f"  inner {L:g} × {W:g} × {H:g} mm, outer {oL:g} × {oW:g} × {oH:g} mm",
               f"  heat inside {self.heat_w:.2f} W → +{self.rise_c:.1f} °C sealed"
               + (f", vents ≈ {self.vent_mm2} mm² in + out" if self.vent_mm2 else "")]
        if self.process == "stock":
            out.append(f"  stock box: {'×'.join(map(str, self.stock)) + ' mm (inner, check listing)' if self.stock else 'none in the common list; use a bigger box'}")
        out.append("  layout (floor, mm from inner corner):")
        for iid, (x, y, l, w) in self.positions.items():
            out.append(f"    {iid:20s} at ({x:.0f}, {y:.0f}) size {l:g}×{w:g}")
        for i in self.items:
            if i["place"] == "outside":
                out.append(f"    {i['id']:20s} outside (cable through a gland)")
        unmeasured = [i["id"] for i in self.items if not i.get("measured") and i["place"] != "outside"]
        if unmeasured:
            out.append(f"  typical sizes used for: {', '.join(unmeasured)} (measure before printing)")
        for f in sorted(self.findings, key=lambda f: ["FAIL", "WARN", "OK", "INFO"].index(f.level)):
            out.append(f"[{f.level}] {f.area}: {f.msg}")
        out.append(f"Verdict: {'FAIL' if self.failed else 'OK'}")
        return "\n".join(out)

    def markdown(self) -> str:
        L, W, H = self.inner
        rows = ["## Enclosure", "",
                f"- Environment: {self.env} → {self.ip}; process {self.process}; material "
                f"{self.material}; wall {self.wall:g} mm",
                f"- Inner {L:g} × {W:g} × {H:g} mm; outer {self.outer[0]:g} × {self.outer[1]:g} × "
                f"{self.outer[2]:g} mm",
                f"- Heat inside {self.heat_w:.2f} W → +{self.rise_c:.1f} °C sealed"
                + (f"; vents {self.vent_mm2} mm² in + out" if self.vent_mm2 else ""), "",
                "| Item | Size mm | Placement | Heat W | Measured |", "|---|---|---|---|---|"]
        for i in self.items:
            rows.append(f"| {i['id']} | {'×'.join(str(v) for v in i['size'])} | {i['place']} | "
                        f"{i['heat_w']:g} | {'yes' if i.get('measured') else 'no'} |")
        rows += ["", "| Opening | Wall | Size mm |", "|---|---|---|"]
        for c in self.cfg.get("connectors", []):
            size = CONNECTORS.get(c["type"], "?")
            rows.append(f"| {c['type']} | {c.get('wall', 'front')} | "
                        f"{'Ø' + str(size) if not isinstance(size, list) else '×'.join(map(str, size))} |")
        rows += ["", "Fit check with the lid closed: no", "Acceptance re-run inside the enclosure: no"]
        return "\n".join(rows)

    # ------------------------------------------------------------------
    def geometry(self) -> dict:
        """Tool-independent model data: every number a CAD tool needs, in mm.

        Origin = outer bottom-left-front corner of the box body. X along the inner length,
        Y from the front wall (y=0) to the back wall, Z up from the outside of the floor.
        The lid is a separate part lying on the box, its own Z=0 at its outer face.
        Same numbers as the generated OpenSCAD file.
        """
        L, W, H = self.inner
        t = self.wall
        r = lambda v: round(v, 2)  # noqa: E731
        bx, by, bl, bw = self.positions.get("board", (self.gap, self.gap, 50, 25))
        openings, by_wall = [], {}
        for c in self.cfg.get("connectors", []):
            wall = "left" if c["type"] in ("usb", "usb_c") else c.get("wall", "front")
            by_wall.setdefault(wall, []).append(c)
        for wall, conns in by_wall.items():
            n = len(conns)
            for k, c in enumerate(conns):
                size = CONNECTORS.get(c["type"])
                if size is None:
                    openings.append({"type": c["type"], "wall": wall, "shape": "unknown"})
                    continue
                frac = (k + 1) / (n + 1)
                shape = {"shape": "rect", "w": size[0], "h": size[1]} if isinstance(size, list) \
                    else {"shape": "round", "d": size}
                if wall in ("lid", "top"):
                    ctr, axis, part = [t + L * frac, t + W / 2, 0.0], "z", "lid"
                elif wall == "bottom":
                    ctr, axis, part = [t + L * frac, t + W / 2, 0.0], "z", "box"
                elif c["type"] in ("usb", "usb_c"):
                    z = float(c.get("z_mm", t + self.standoff + 3))
                    ctr, axis, part = [0.0, t + by + bw / 2, z], "x", "box"
                else:
                    z = float(c.get("z_mm", t + H / 2))
                    if wall in ("front", "back"):
                        ctr = [t + L * frac, 0.0 if wall == "front" else W + 2 * t, z]
                        axis = "y"
                    else:
                        ctr = [0.0 if wall == "left" else L + 2 * t, t + W * frac, z]
                        axis = "x"
                    part = "box"
                openings.append({"type": c["type"], "part": part, "wall": wall,
                                 "center": [r(v) for v in ctr], "axis": axis, **shape,
                                 "note": "w is horizontal, h vertical (rect on a side wall)"
                                 if shape["shape"] == "rect" and axis != "z" else ""})
        standoffs = []
        for iid, (x, y, l, w) in self.positions.items():
            item = next(i for i in self.items if i["id"] == iid)
            if item.get("holes"):
                d = item.get("hole_d", 3.0) * 0.8
                pts = [(x + hx, y + hy) for hx, hy in item["holes"]]
                src = "board hole (datasheet)"
            elif iid == "board":
                d = 2.5
                pts = [(x + 2.5, y + 2.5), (x + l - 2.5, y + 2.5), (x + 2.5, y + w - 2.5),
                       (x + l - 2.5, y + w - 2.5)]
                src = "corner guess: measure the board's holes"
            else:
                continue
            for px, py in pts:
                standoffs.append({"for": iid, "base_center": [r(t + px), r(t + py), r(t)],
                                  "outer_d": r(d + 3.5), "hole_d": r(d * 0.85),
                                  "height": self.standoff, "source": src})
        post_d = 7.0
        posts = [{"base_center": [r(t + px), r(t + py), r(t)], "d": post_d, "screw_hole_d": 2.6,
                  "height": r(H - 1.6)}
                 for px in (post_d / 2, L - post_d / 2) for py in (post_d / 2, W - post_d / 2)]
        vents = []
        if self.vent_mm2:
            n_slots = max(4, math.ceil(self.vent_mm2 / (2 * 30)))
            vents = [{"wall": "left", "slots": n_slots, "slot_w": 2, "slot_h": 30, "pitch": 4,
                      "first_slot_y": r(t + 6), "z_bottom": r(t + 3)},
                     {"wall": "right", "slots": n_slots, "slot_w": 2, "slot_h": 30, "pitch": 4,
                      "first_slot_y": r(t + 6), "z_bottom": r(t + H - 33)}]
        parts = [{"id": iid, "footprint_origin": [r(t + x), r(t + y), r(t + self.standoff)],
                  "size": [l, w, next(i for i in self.items if i["id"] == iid)["size"][2]]}
                 for iid, (x, y, l, w) in self.positions.items()]
        return {
            "units": "mm",
            "origin": "outer bottom-left-front corner; X length, Y front->back, Z up",
            "box": {"outer": self.outer, "inner": self.inner, "wall": t, "floor": t,
                    "body_height": r(H + t), "corner_radius": 2.0,
                    "note": "outer height includes the lid plate; the open body is body_height"},
            "lid": {"plate": [self.outer[0], self.outer[1], t], "lip_depth": 1.6,
                    "lip_wall": 1.2, "fit_clearance": 0.3,
                    "screw_holes": [{"center": [p["base_center"][0], p["base_center"][1]], "d": 3.4}
                                    for p in posts]},
            "corner_posts": posts, "standoffs": standoffs, "openings": openings,
            "vents": vents, "parts": parts,
            "print": {"process": self.process, "material": self.material,
                      "fdm_clearance": 0.3, "orientation": "box opening up, lid flat"},
        }

    def as_dict(self):
        return {"environment": self.env, "ip": self.ip, "process": self.process,
                "material": self.material, "wall_mm": self.wall, "inner_mm": self.inner,
                "outer_mm": self.outer, "heat_w": round(self.heat_w, 3),
                "rise_c": round(self.rise_c, 2), "vent_mm2": self.vent_mm2, "stock": self.stock,
                "ok": not self.failed, "items": self.items,
                "positions": {k: list(v) for k, v in self.positions.items()},
                "geometry": self.geometry(),
                "findings": [{"level": f.level, "area": f.area, "msg": f.msg} for f in self.findings]}

    # ------------------------------------------------------------------
    def scad(self) -> str:
        L, W, H = self.inner
        t = self.wall
        lines = [
            "// Generated by agent-skill-for-makers enclosure.py. Parametric: edit the numbers.",
            "// Measure every module before printing; typical sizes were used where noted.",
            f"inner = [{L}, {W}, {H}];   // L, W, H inside (mm)",
            f"wall = {t};",
            "floor_t = wall;",
            "lid_t = wall;",
            "lip = 1.6;            // lid lip depth into the box",
            "fit = 0.3;            // FDM clearance between lid lip and walls",
            "post_d = 7; screw_d = 2.6;   // M3 self-tapping (use 4.0 for heat-set inserts)",
            f"standoff_h = {self.standoff};",
            "$fn = 40;",
            "",
            "module rounded_box(s, r=2) {",
            "  hull() for (x=[r, s[0]-r], y=[r, s[1]-r]) translate([x, y, 0]) cylinder(r=r, h=s[2]);",
            "}",
            "module standoff(x, y, hole=2.5) {",
            "  translate([x, y, floor_t]) difference() {",
            "    cylinder(d=hole+3.5, h=standoff_h);",
            "    cylinder(d=hole*0.85, h=standoff_h+1);",
            "  }",
            "}",
            "module corner_posts() {",
            "  for (x=[post_d/2, inner[0]-post_d/2], y=[post_d/2, inner[1]-post_d/2])",
            "    translate([wall+x, wall+y, floor_t]) difference() {",
            "      cylinder(d=post_d, h=inner[2]-lip);",
            "      cylinder(d=screw_d, h=inner[2]);",
            "    }",
            "}",
            "",
            "module cutouts() {",
        ]
        lid_cuts = []
        by_wall: dict[str, list] = {}
        for c in self.cfg.get("connectors", []):
            wall = "left" if c["type"] in ("usb", "usb_c") else c.get("wall", "front")
            by_wall.setdefault(wall, []).append(c)
        bx, by, bl, bw = self.positions.get("board", (self.gap, self.gap, 50, 25))
        for wall, conns in by_wall.items():
            n = len(conns)
            for k, c in enumerate(conns):
                size = CONNECTORS.get(c["type"])
                if size is None:
                    lines.append(f"  // unknown opening {c['type']}: add its cut-out by hand")
                    continue
                frac = (k + 1) / (n + 1)
                if isinstance(size, list):
                    body = f"cube([{size[0]}, {size[1]}, wall*4], center=true);"
                else:
                    body = f"cylinder(d={size}, h=wall*4, center=true);"
                # rotate([0,90,0]) turns X into height: swap so the first size stays horizontal
                side_body = (f"cube([{size[1]}, {size[0]}, wall*4], center=true);"
                             if isinstance(size, list) else body)
                tag = f"   // {c['type']} ({wall})"
                if wall in ("lid", "top"):
                    lid_cuts.append(f"    translate([wall+inner[0]*{frac:.2f}, wall+inner[1]/2, 0]) "
                                    f"{body}{tag}")
                elif wall == "bottom":
                    lines.append(f"  translate([wall+inner[0]*{frac:.2f}, wall+inner[1]/2, 0]) "
                                 f"{body}{tag}: keep clear of parts above")
                elif c["type"] in ("usb", "usb_c"):
                    # at the board's short edge, which the layout puts against the left wall
                    z = c.get("z_mm", "floor_t+standoff_h+3")
                    lines.append(f"  translate([0, wall+{by + bw / 2:.1f}, {z}]) rotate([0,90,0]) "
                                 f"{side_body}   // {c['type']}: "
                                 "board's USB end against the left wall; check its height on the board")
                else:
                    z = c.get("z_mm", "floor_t+inner[2]/2")
                    if wall in ("front", "back"):
                        y = "0" if wall == "front" else "inner[1]+2*wall"
                        lines.append(f"  translate([wall+inner[0]*{frac:.2f}, {y}, {z}]) "
                                     f"rotate([90,0,0]) {body}{tag}")
                    else:
                        x = "0" if wall == "left" else "inner[0]+2*wall"
                        lines.append(f"  translate([{x}, wall+inner[1]*{frac:.2f}, {z}]) "
                                     f"rotate([0,90,0]) {side_body}{tag}")
        self._lid_cuts = lid_cuts
        if self.vent_mm2:
            n_slots = max(4, math.ceil(self.vent_mm2 / (2 * 30)))   # 2 × 30 mm slots
            lines.append(f"  // vents: {self.vent_mm2} mm² low on the left wall, same high on the right")
            lines.append(f"  for (i=[0:{n_slots - 1}]) translate([-1, wall+6+i*4, floor_t+3]) "
                         "cube([wall+2, 2, 30]);")
            lines.append(f"  for (i=[0:{n_slots - 1}]) translate([inner[0]+wall-1, wall+6+i*4, "
                         "inner[2]-33]) cube([wall+2, 2, 30]);")
        lines += ["}", "", "module box() {", "  difference() {",
                  "    rounded_box([inner[0]+2*wall, inner[1]+2*wall, inner[2]+floor_t]);",
                  "    translate([wall, wall, floor_t]) cube([inner[0], inner[1], inner[2]+1]);",
                  "    cutouts();", "  }", "  corner_posts();"]
        for iid, (x, y, l, w) in self.positions.items():
            item = next(i for i in self.items if i["id"] == iid)
            holes = item.get("holes")
            if holes:
                d = item.get("hole_d", 3.0)
                for hx, hy in holes:
                    # positions are given for the board's long side along X
                    lines.append(f"  standoff(wall+{x + hx:.2f}, wall+{y + hy:.2f}, {d * 0.8:.1f});"
                                 f"   // {iid} hole")
            elif iid == "board":
                for hx, hy in ((2.5, 2.5), (l - 2.5, 2.5), (2.5, w - 2.5), (l - 2.5, w - 2.5)):
                    lines.append(f"  standoff(wall+{x + hx:.2f}, wall+{y + hy:.2f});"
                                 f"   // {iid}: measure its holes, or use a snap-in cradle")
            else:
                lines.append(f"  // {iid}: {l:g}×{w:g} mm at ({x:.0f}, {y:.0f}): double-sided tape, "
                             "or move standoffs to its holes")
        lines += ["}", "", "module lid() {",
                  "  difference() {",
                  "    union() {",
                  "      rounded_box([inner[0]+2*wall, inner[1]+2*wall, lid_t]);",
                  "      translate([wall+fit, wall+fit, lid_t]) difference() {",
                  "        cube([inner[0]-2*fit, inner[1]-2*fit, lip]);",
                  "        translate([1.2, 1.2, -1]) cube([inner[0]-2*fit-2.4, inner[1]-2*fit-2.4, lip+2]);",
                  "      }",
                  "    }",
                  "    for (x=[post_d/2, inner[0]-post_d/2], y=[post_d/2, inner[1]-post_d/2])",
                  "      translate([wall+x, wall+y, -1]) cylinder(d=3.4, h=lid_t+lip+2);",
                  *self._lid_cuts,
                  "  }",
                  "}", "",
                  "box();",
                  "translate([0, inner[1]+2*wall+10, 0]) lid();", ""]
        return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bom", nargs="?")
    ap.add_argument("--scad", metavar="FILE", help="write an OpenSCAD box + lid")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--geometry", metavar="FILE",
                    help="write tool-independent model data (see references/modelleme-kılavuzu.md)")
    ap.add_argument("--dims", action="store_true", help="list typical module sizes")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if a.dims:
        for k, v in DIMS.items():
            print(f"{k:20s} {'×'.join(map(str, v['size'])):12s} {v.get('place', 'board')}")
        print("openings: " + ", ".join(f"{k}" for k in CONNECTORS))
        return 0
    if not a.bom:
        ap.print_usage(sys.stderr)
        return 2
    try:
        bom = json.loads(sys.stdin.read() if a.bom == "-" else Path(a.bom).read_text(encoding="utf-8"))
        enc = Enclosure(bom).run()
    except (OSError, json.JSONDecodeError, CP.UsageError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(enc.as_dict(), indent=2))
    elif a.markdown:
        print(enc.markdown())
    else:
        print(enc.text())
    if a.geometry:
        Path(a.geometry).parent.mkdir(parents=True, exist_ok=True)
        Path(a.geometry).write_text(json.dumps(enc.geometry(), indent=2, ensure_ascii=False) + "\n",
                                    encoding="utf-8")
        if not a.json:
            print(f"wrote {a.geometry}")
    if a.scad:
        Path(a.scad).parent.mkdir(parents=True, exist_ok=True)
        Path(a.scad).write_text(enc.scad(), encoding="utf-8")
        if not a.json:
            print(f"wrote {a.scad}")
    return 4 if enc.failed else 0


if __name__ == "__main__":
    sys.exit(main())
