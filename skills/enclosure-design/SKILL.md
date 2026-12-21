---
name: enclosure-design
description: >-
  Designs the case for a microcontroller project and checks it against the electronics:
  inner size from the actual modules, heat and ventilation, temperature/humidity sensors that
  read the box instead of the room, Wi-Fi/BLE through the material, IP rating for outdoor or
  wet use, cable glands and strain relief, USB access for reflashing, display/PIR/ultrasonic
  windows, mounting standoffs, and the build route (3D printed in PLA/PETG/ASA, laser-cut
  acrylic or plywood, or an off-the-shelf junction box) with a parametric OpenSCAD file. Use
  when the maker asks about a case, box, housing, enclosure, 3D printing or laser cutting a
  case, mounting the project outdoors, or when sensors read wrong once the project is boxed.
---

# Enclosure Design

The box is where a working bench prototype quietly breaks: the BME280 reads 6 °C high next
to the regulator, Wi-Fi drops inside an aluminium case, the USB port is behind a wall,
condensation shorts the relay, the display window is 3 mm off. Every one of those is a
mismatch between the electronics and the case, and every one is cheaper to catch before
printing than after.

`<SKILL>` = the directory containing this file. Phase in the tree: **P5 Enclosure &
assembly**, after P4 passes on the bench. It also runs early as a quick **envelope check**
(P0/P1) when size, outdoor use or battery life constrain the part choice. Shared rules:
the router's `references/flow_rules.md`.

## Workflow

### Early envelope check (P0/P1, two minutes)
Run it when Constraints mention size, outdoor/wet use, wearables, or a box the maker already
owns. With the draft `bom.json` plus an `enclosure` block:
`python <SKILL>/scripts/enclosure.py bom.json`. If the minimum inner size doesn't fit the
target, or the material/radio check fails, that changes **parts** (smaller board, external
antenna, sensor on a cable), so log it as a Mismatch (kind `part↔enclosure`) now and hand it
back to P1. Write the result to Constraints, not to a design.

### Full design (P5)
1. **Read** `maker-project.md`: Constraints (environment, size, power), Parts, Wiring,
   Simulations (regulator/MOSFET heat), and P4 status. P4 should have passed on the bench;
   boxing an unproven circuit hides faults.
2. **Collect what only the maker knows**, in one message, defaults included: where it lives
   (indoor / sheltered outdoor / exposed / wet), mounting (wall, pole, desk, DIN rail), build
   route (3D printer and material, laser cutter, or buy a box), what must be reachable with
   the lid closed (USB, buttons, display, SD card), and **measured** sizes of any module that
   differs from the typical table (`enclosure.py --dims`).
3. **Write the `enclosure` block** into `bom.json` (format in the script's header and
   `references/enclosure_guide.md` §1): environment, process, material, placements that
   differ from the defaults, connectors with the wall they go on, measured sizes, extras
   (battery holder, power supply, terminal blocks).
4. **Run** `python <SKILL>/scripts/enclosure.py bom.json --scad <project>/enclosure/box.scad`
   (exit 0 = no FAIL, 4 = FAIL). Fix FAIL lines first (material too soft for the heat, metal
   box with radio), then decide each WARN: vent or relocate heat sources, separate sensor
   chamber, glands for outside cables. Re-run `sim_calc.py ldo`/`mosfet` with
   `--ambient` = room max + the reported rise when the box is sealed.
   **Any modelling tool:** to model in another tool (any CAD program or MCP modelling tool
   the session has: CadQuery, FreeCAD, Blender, Onshape, Fusion, …), write the numbers with
   `enclosure.py bom.json --geometry <project>/enclosure/model.json` and follow
   `references/modelleme-kılavuzu.md`: one measurement source, the same build order in every
   tool, a verification checklist and export formats. The generated `.scad` is the fallback
   when no tool is available.
5. **Review with the maker** before any print or cut: inner/outer size, layout, every
   opening and which wall it's on, how it mounts, how the lid closes. One message with the
   numbers and a rendered view (OpenSCAD *F6* → export PNG/STL) if they have OpenSCAD.
   A print is a material and time cost: this is an **ask** step.
6. **Build and fit check**: maker prints/cuts, test-fits the parts **before** final wiring:
   board on its standoffs, USB plug reaches, display aligned with its window, lid closes over
   the tallest part and the cables. Record each result.
7. **Acceptance in the box** (the gate): re-run the P4 acceptance with the lid closed after
   30 minutes powered: sensor readings vs. a reference outside the box, Wi-Fi RSSI vs. open
   bench, buttons and display usable, nothing hot to the touch. `arduino-iot-debug` runs it.
8. **Write back** the `--markdown` output into the `Enclosure` section of
   `maker-project.md`, update Checkpoints (P5 rows) and log each problem found in the Mismatch
   log.

## Gate P5

Passes when, with evidence:
- the fit check is done (`Fit check with the lid closed: yes`),
- the P4 acceptance passes **inside** the closed box: temperature within the requirement's
  tolerance of an outside reference, RSSI drop ≤ 10 dB vs. bench, every requirement check
  still passes,
- outdoor/wet: cable entries at the bottom, drip loops, gland or membrane vent in place,
- no open `HIGH` mismatch.

Show: `[GATE P5] ✓ in box 30 min: temp +0.4 °C vs reference, RSSI −61 → −66 dBm, lid closes`.

## Mismatches this phase catches

| Symptom / finding | Kind | Severity | Usual fix | Walk back to |
|---|---|---|---|---|
| Temp/humidity sensor reads high once boxed | part↔enclosure | MED (HIGH if it drives a heater/fan decision) | Sensor in a vented chamber below the electronics, on a cable, or radiation shield; deep sleep between reads | P5, or P1 if the board must change to lower heat |
| Wi-Fi/BLE drops or RSSI −10 dB worse | part↔enclosure | MED/HIGH | Plastic box, antenna at a wall away from metal/batteries, external-antenna board | P5 or P1 |
| Regulator/MOSFET too hot at the box's inner temperature | requirement↔physics | HIGH | Buck converter, vents, move the load supply outside | P2S → P1 |
| Parts don't fit, cables don't fit | part↔enclosure | MED | Re-layout, bigger box, right-angle headers, smaller module | P5 (P1 for module) |
| Outdoor box without gland/vent, condensation | requirement↔physics | HIGH outdoors | Glands at the bottom, membrane vent, conformal coat | P5 |
| PLA box in sun or near heat | requirement↔physics | HIGH | PETG/ASA, light colour, shade | P5 |
| USB unreachable, can't reflash | maker↔agent | MED | USB cut-out at the board edge, tool-less lid, OTA | P5 (P4 for OTA) |
| Mains in the same box as low voltage | safety | HIGH | Stop. Certified mains module in its own enclosure, separated wiring | P1 |

## Safety lines

Say these plainly before any design that involves them, and do not design around them:
- **Mains (230/120 V AC)**: use a certified, enclosed module (SSR/relay board with
  isolation, a ready-made smart plug); mains wiring stays in its own grounded or
  double-insulated box with strain relief; the maker must be competent or use an electrician.
- **Li-ion/LiPo**: charge with a proper protected charger module, give the cell space and no
  pressure, keep it away from the regulator and out of direct sun; never seal a swelling-prone
  pouch in a tight printed pocket.

Details (materials, tolerances, IP, glands, vents, mounting, laser-cut and stock boxes):
`references/enclosure_guide.md`. Modelling in any tool from `model.json` (Turkish):
`references/modelleme-kılavuzu.md`.
