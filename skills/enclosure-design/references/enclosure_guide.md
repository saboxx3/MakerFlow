# Enclosure guide

## Contents
1. The `enclosure` block
2. Choosing the build route and material
3. Sizing and layout
4. Heat and ventilation
5. Sensors in a box
6. Radio
7. Water, dust and condensation (IP)
8. Openings, connectors and cables
9. Mounting the electronics and the box
10. 3D printing details
11. Laser cutting and stock boxes

---

## 1. The `enclosure` block

Goes into the same `bom.json` that `check_parts.py` reads:

```json
"enclosure": {
  "environment": "outdoor_sheltered",
  "process": "fdm",
  "material": "PETG",
  "wall_mm": 2.4,
  "gap_mm": 4,
  "ambient_max_c": 35,
  "max_rise_c": 10,
  "separate_chamber": false,
  "placement": {"bme280": "vent", "hc_sr04p": "window", "sg90": "outside"},
  "sizes": {"board": [52, 28, 12], "relay_3v3_trigger": [50, 26, 19]},
  "extra": [{"id": "psu_5v", "size_mm": [45, 25, 20], "heat_w": 0.3},
            {"id": "18650_holder", "size_mm": [77, 21, 21], "heat_w": 0}],
  "connectors": [{"type": "usb"}, {"type": "gland_pg7", "wall": "bottom"},
                 {"type": "oled_096", "wall": "lid"}, {"type": "vent_membrane_m12", "wall": "back"}]
}
```

- `environment`: `indoor` (IP20), `outdoor_sheltered` (IP54: under a roof), `outdoor` (IP65:
  rain, sun), `wet` (IP67: splashes, temporary immersion).
- `process`: `fdm` (3D print), `laser`, `stock` (buy a junction box).
- `placement` per part id or catalog key: `inside`, `vent` (needs room air), `window`
  (needs an opening to see/sense through), `outside` (on a cable through a gland). Defaults
  come from the size table (`enclosure.py --dims`).
- `sizes`: measured L × W × H mm, overrides the typical table. Use `"board"` for the board.
- `connectors[].type`: `usb`, `usb_c`, `dc_barrel`, `button_12`, `button_16`, `toggle`,
  `led_5mm`, `gland_pg7`, `gland_pg9`, `gland_m12`, `gland_m16`, `sma`, `vent_membrane_m12`,
  `oled_096`, `lcd1602`, `hc_sr04`, `pir_dome`. `wall`: `front`, `back`, `left`, `right`,
  `bottom`, `lid`; optional `z_mm` height of the centre. USB always goes to the board's short
  edge, which the layout puts against the left wall.

## 2. Build route and material

| Route | When | Watch out |
|---|---|---|
| FDM print | Custom shape, windows, integrated standoffs; maker has a printer | Not waterproof by default; tolerances; material vs. heat/UV |
| Laser-cut (3 mm acrylic/plywood) | Box shapes, displays behind clear acrylic, classroom | Plywood + humidity; finger joints need kerf compensation |
| Stock ABS/PC junction box | Outdoors, IP65 needed, fastest | Drilling openings cleanly; size steps are coarse |
| Project box + printed internal plate | Best of both outdoors | Plate standoffs must match the box's bosses |

| Material | Max continuous | Outdoors | Notes |
|---|---|---|---|
| PLA | ~50 °C | No (sun softens it, a car or attic kills it) | Easiest; indoor only |
| PETG | ~70 °C | Shaded yes, UV slowly yellows it | Good default for sheltered outdoor |
| ASA | ~85 °C | Yes, UV stable | Needs enclosure-printer; best outdoor print |
| ABS | ~85 °C | Not UV stable unless painted | Warps; fumes |
| Acrylic (laser) | ~70 °C | Cracks with UV/cold over years | Clear windows |
| Plywood (laser) | ~60 °C | No | Seal/varnish |
| Aluminium | high | Yes | **Blocks Wi-Fi/BLE/GPS**: external antenna needed; great heatsink |

Colour matters in sun: white/light grey boxes stay 10–20 °C cooler than black.

## 3. Sizing and layout

- `enclosure.py` shelf-packs the inside parts with `gap_mm` between them and the walls,
  adds 5 mm standoffs, the tallest part, and 5 mm above for wires. It is a starting point:
  arrange in CAD, keep the antenna end of the ESP32 at a wall, keep sensors away from heat.
- Leave room for **cables and connectors**: Dupont housings add ~14 mm above a header;
  right-angle headers or soldered wires save height. Screw terminals need screwdriver access.
- **Measure** every module with calipers before printing; clones differ by several mm.
  Mark `measured: yes` in the Enclosure table only when they were.
- Batteries: an 18650 holder is ~77 × 21 × 21 mm, 3×AA ~58 × 47 × 16, a LiPo pouch is its
  label size + 10 % for swelling.

## 4. Heat and ventilation

Estimate: ΔT ≈ P / (h · A), with h ≈ 5 W/m²K for a sealed plastic box in still air and A the
outer surface. `enclosure.py` uses this; the board's heat is counted as 5 V × its typical
current plus the regulator drop for everything on 3V3.

| Inside power | Typical result in a small box | Action |
|---|---|---|
| < 0.5 W | + 2–5 °C | Fine sealed; sensors still need a chamber |
| 0.5–2 W | + 5–15 °C | Vents or a bigger box; sensor outside the electronics' air |
| > 2 W (LED driver, L298N, linear regulator from 12 V) | + 15 °C or more | Move the hot part out, buck converter, heatsink through the wall, fan |

Vents: inlet low on one side, outlet high on the opposite side (chimney). Slots 2 mm wide
keep fingers and most insects out; outdoors, put vents underneath a drip edge or use membrane
vents. Re-run `sim_calc.py ldo --ambient <room max + rise>`.

## 5. Sensors in a box

- **Temperature/humidity** (BME280, SHT31, AHT20, DHT22): the commonest box mismatch. An
  ESP32 with Wi-Fi on warms its own box by several °C. Options, best first: sensor outside on a
  10–20 cm cable in a small radiation shield; a separate chamber below the electronics with its
  own vents and a wall between; deep sleep between readings so the board is cold when it
  measures. Never put the sensor above the regulator.
- **Gas (MQ-x)**: heater makes 0.75 W; it needs airflow and must not be next to the T/H sensor.
- **Light (BH1750)**: behind a clear window, not tinted acrylic, or calibrate for it.
- **PIR**: the dome must stick out; plastic in front of it blinds it.
- **Ultrasonic (HC-SR04)**: both transducers through 16–17 mm holes, flush, nothing in the cone.
- **ToF (VL53L0X)**: behind an IR-transparent window or an open hole; a cover glass needs
  crosstalk calibration.
- **RFID (MFRC522/PN532)**: reads through ≤ 3 mm plastic, never through metal.
- **IMU (MPU6050)**: mount it rigid and aligned to the box axes; soft foam ruins readings.
- **GPS**: patch antenna face up, no metal or batteries above it.

## 6. Radio

ESP32/ESP8266/Pico W antennas need ≥ 10 mm clearance from metal, batteries, displays and
wires, and want to be at a wall. In a metal box use a board with an external antenna (u.FL →
SMA bulkhead through the wall). Check: bench RSSI vs. closed-box RSSI in the P5 acceptance.

## 7. Water, dust and condensation (IP)

| Code | Means | Typical use |
|---|---|---|
| IP20 | Fingers can't touch | Indoor desk |
| IP54 | Dust protected, splashes | Under a roof, garage |
| IP65 | Dust tight, water jets | Outdoor, rain |
| IP67 | Temporary immersion | Garden irrigation, boat |

- Cable entries **at the bottom**, each with a gland sized to the cable (PG7: 3–6.5 mm,
  PG9: 4–8 mm), and a drip loop below the box.
- Sealed boxes breathe with temperature and pull in moist air; a membrane vent (M12
  "pressure equalisation" vent) stops condensation. A small silica gel bag helps.
- FDM prints leak along layer lines: ≥ 3 perimeters, 0.2 mm layers, a lid groove with a TPU
  gasket or O-ring cord, or use a stock IP65 box and print only the inside plate.
- Conformal coating on the PCB for wet/outdoor builds, except sensor openings and connectors.

## 8. Openings, connectors and cables

| Opening | Hole |
|---|---|
| Micro-USB plug body | 12 × 7 mm rectangle at the board edge, centre ~3 mm above the PCB |
| USB-C plug body | 10 × 4.5 mm |
| DC barrel jack (panel) | Ø 8 mm (check the nut) |
| Panel push button | Ø 12 or 16 mm |
| 5 mm LED / light pipe | Ø 5 mm |
| PG7 / PG9 gland | Ø 12.5 / 15.2 mm |
| SMA bulkhead | Ø 6.5 mm |
| 0.96" OLED visible area | 26 × 15 mm window (module 27 × 27) |
| LCD 1602 window | 72 × 25 mm |
| HC-SR04 | 42 × 17 mm slot, or two Ø 16.5 mm holes 26 mm apart |
| PIR dome | Ø 23 mm |

Strain relief on every cable that leaves the box (gland, cable tie anchor, or a printed
clamp). Label connectors if the maker will unplug them.

## 9. Mounting

- Electronics: standoffs at the board's real holes (Uno and Pico positions are built into the
  script; others: measure), M2.5/M3 screws or heat-set inserts; boards without holes go in a
  snap-in cradle or on double-sided foam tape. Keep the USB end against the wall opening.
- Modules without holes: hot glue or foam tape is fine indoors; outdoors use a clamp.
- Box: wall/pole/DIN mounting tabs **outside** the sealed volume so screws don't pierce it.

## 10. 3D printing details

- Clearance between mating parts (lid lip, slots): 0.2–0.4 mm on FDM (`fit` in the SCAD).
- Wall 2–2.4 mm (≥ 3 perimeters of 0.4 mm nozzle + infill), floor 2 mm.
- Holes print ~0.2–0.3 mm small: M3 self-tapping 2.6–2.8 mm, heat-set insert 4.0–4.2 mm.
- Print the box opening-up, the lid flat; no supports needed for the generated design.
- Test print a 10 mm tall ring of the box first ("fit check slice") when the fit is tight.

## 11. Laser cutting and stock boxes

- Laser: use the inner size from `enclosure.py` with a finger-joint box generator
  (boxes.py at festi.info, MakerCase), material thickness = `wall_mm`, kerf ~0.1–0.2 mm.
  Cut openings in the same file; engrave labels.
- Stock box: `enclosure.py` with `"process": "stock"` suggests the smallest common junction-box
  size that fits; confirm with the listing's **inner** dimensions and boss positions, then
  print or cut a mounting plate for the electronics.
