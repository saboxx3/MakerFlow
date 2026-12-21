---
name: circuit-simulation
description: >-
  Decides which simulations a microcontroller project needs before parts are bought or wired,
  and runs them: quick circuit calculations (voltage dividers and level shifting, LED and
  base resistors, MOSFET/transistor switches, linear regulator heat, battery life, RC
  debounce/filters, I2C pull-ups), SPICE-style checks in Falstad/ngspice/LTspice for
  anything analog, and Wokwi or Tinkercad runs of the firmware against the exact pin map
  from the compatibility check. Use after the compatibility check and before wiring, when the
  maker asks "do I need to simulate this", "will this divider/transistor/regulator work",
  "how long will the battery last", wants to try the code before the parts arrive, or
  mentions Wokwi, Tinkercad, Falstad, LTspice or ngspice.
---

# Circuit Simulation

A simulation is cheap; a wrong purchase, a cooked regulator or a week of debugging the
wrong layer is not. But a simulation also lies in a specific way: **Wokwi and Tinkercad
simulate logic, not electricity**. A 5 V echo pin into an ESP32 works fine in Wokwi and kills
the real pin. So this skill splits the job in two and never lets one stand in for the other:

| Layer | Question | Tool | Proves |
|---|---|---|---|
| **Electrical** | Will this circuit survive and give valid levels? | `sim_calc.py`, Falstad, ngspice/LTspice | Voltages, currents, heat, timing of RC/pull-ups, battery life |
| **Logic / firmware** | Does the code do the right thing with this pin map? | Wokwi (`wokwi_project.py`), Tinkercad Circuits | Pin map, libraries, state machine, thresholds, display output |

`<SKILL>` = the directory containing this file. Phase in the tree: **P2S**, between the
compatibility check (P2) and wiring (P3). Shared rules: the router's `references/flow_rules.md`.

## Workflow

1. **Read** `maker-project.md`: Requirements, Parts, Compatibility, the `Risks` table and its
   `Sim` column (written in planning), and `bom.json` if it exists. P2 should be passed; if
   it isn't, run `compatibility-check` first: simulating parts that don't fit is wasted.
2. **Decide which simulations are required** with the trigger table below. Add each one to
   the `Simulations` table of the project file with its pass criterion **before** running it.
   No trigger fires → write `P2S n/a: no analog/power/timing risk` in Checkpoints and move on.
   Don't simulate for its own sake.
3. **Run the electrical checks first** (they can change parts):
   `python <SKILL>/scripts/sim_calc.py <check> …` (exit 0 = no FAIL, 4 = FAIL). For anything
   the calculator doesn't cover (op-amps, filters beyond first order, H-bridges, charging
   circuits, inrush), use Falstad or ngspice; recipes in `references/simulation_guide.md`.
4. **Run the logic simulation** when firmware logic is a risk (thresholds, state machines,
   timing between parts, display layout) or the parts haven't arrived yet:
   `python <SKILL>/scripts/wokwi_project.py bom.json --out <project>` writes `diagram.json` and
   `wokwi.toml` with **the exact pins from the compatibility check**. Build with PlatformIO, then
   run in the Wokwi VS Code extension or `wokwi-cli` (needs the maker's `WOKWI_CLI_TOKEN`;
   don't ask for it unless they want headless runs). `--coverage` shows what can be simulated
   first. Substituted parts need a `-D WOKWI_SIM` build env (recipe in the guide); parts with
   no Wokwi model are stubbed in firmware under the same flag.
5. **Record** each result in `Simulations`: tool, input values, result line, PASS/FAIL. A
   FAIL is a Mismatch log entry (kind `plan↔simulation`, or `requirement↔physics` for battery
   life and heat). Electrical FAIL that risks damage = `HIGH`; a FAIL that makes the device
   miss a requirement = `HIGH`; a WARN = `MED`. Walk back to P1/P2 when the fix is a part
   change (router "Walking back").
6. **Gate P2S:** every required simulation has PASS, or a logged decision ("accepted risk"
   by the maker). Show `[GATE P2S] ✓ divider 3.47 V worst case < 3.6 V; battery 412 d ≥ 365 d`.
   Hand to wiring with the values the simulation fixed (resistor values, MOSFET part, sleep
   interval): they go into the Wiring table and `include/config.h` as-is.

## Which simulations are required

Required = run it before buying or wiring. Recommended = run it if cheap or if the maker
is unsure. A row fires when the condition is in the Parts, Requirements or Constraints.

| Condition in the project | Simulation | Required? | Pass criterion |
|---|---|---|---|
| Any 5 V output into a 3.3 V board through a resistor divider | `sim_calc.py divider --vmax <board max> --vih <receiver VIH>` | **Required** | Worst case (5 % parts, Vin +5 %) ≤ max input and ≥ VIH |
| Analog sensor or battery voltage read by an ADC through resistors | `divider --adc` (+ `--battery`) | **Required** | Within ADC range, source ≤ 10 kΩ or 100 nF cap, standby current fits budget |
| A transistor/MOSFET switches a load (motor, pump, LED strip, solenoid, relay coil) | `mosfet` / `bjt` | **Required** | Gate/base drive valid at the MCU's logic voltage, Tj < 90 °C, flyback diode present |
| Linear regulator (AMS1117, LM7805, board's own LDO) feeds more than ~150 mA or gets > 5 V | `ldo --ambient <inside the enclosure>` | **Required** | Tj < 100 °C, headroom ≥ dropout |
| Runs on battery | `battery --target-days <requirement>` | **Required** | Life ≥ requirement with 0.8 derating |
| More than 3 I2C modules, wires > 30 cm, or 400 kHz | `pullup --r … --cbus-pf …` | **Required** | Rise time within mode, sink ≤ 3 mA, no pull-up to 5 V on a 3.3 V bus |
| Button/switch/reed input without software debounce, RC reset/delay | `rc` | Recommended | τ covers the bounce time |
| Op-amp, filter > 1st order, charge pump, H-bridge, Li-ion charger, inrush/soft start, anything with an inductor | Falstad or ngspice/LTspice (`references/simulation_guide.md`) | **Required** | Defined per circuit in the Simulations table before running |
| Firmware with thresholds, state machine, menus, or > 2 interacting parts | Wokwi (`wokwi_project.py`) | Recommended (**required** if parts aren't bought yet and logic is the main risk) | Scenario/serial output meets each requirement's check |
| Mains voltage anywhere | **No simulation makes it safe.** | Stop | Use a certified module (e.g. a pre-built relay/SSR board with isolation), keep mains in its own enclosure; tell the maker plainly |

## What simulations cannot tell you

Say these in one line when the maker reads a green simulation as "done":
- Wokwi/Tinkercad parts are ideal: no 5 V damage, no brownout, no current limits, no I2C
  pull-up voltage, no noise, no Wi-Fi RF, no heat. `wokwi_project.py` prints which parts were
  substituted or left out; carry those as `[ASSUME]` lines into P4.
- Datasheet "typical" numbers are not your module: a clone AMS1117, a fake 18650 "9900 mAh",
  a BMP280 sold as BME280. The P4 bench measurements win over any simulation.
- Thermal numbers assume free air. Inside a closed box the ambient is higher; re-run `ldo`
  and `mosfet` with `--ambient` from the enclosure estimate (`enclosure-design`).

## Writing to the project file

`maker-project.md` sections this skill owns: `Simulations` (one row per run) and the P2S
Checkpoints row. It also updates Parts (a value the simulation chose, e.g. "R1 6.8 kΩ / R2
12 kΩ divider"), Assumptions (substitutes, stubbed parts) and the Mismatch log. A part change
caused by a simulation marks Compatibility, Wiring and Firmware `Stale`.
