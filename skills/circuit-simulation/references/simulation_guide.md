# Simulation guide

Recipes for the simulations the `circuit-simulation` skill requires. Pick the cheapest tool
that answers the question.

## Contents
1. Tool choice
2. Electrical: sim_calc.py cheat sheet
3. Electrical: Falstad (browser, no install)
4. Electrical: ngspice netlists (offline, scriptable)
5. Logic: Wokwi with PlatformIO
6. Logic: Tinkercad Circuits
7. Recording results

---

## 1. Tool choice

| Tool | Runs | Good for | Not for |
|---|---|---|---|
| `scripts/sim_calc.py` | here, offline | The 8 checks most maker circuits need; worst case with tolerances | Anything with dynamics beyond one RC |
| Falstad Circuit Simulator (falstad.com/circuit) | maker's browser | Seeing currents move; RC, transistor switches, flyback spikes, 555, op-amps | Exact part models, thermal |
| ngspice (`apt install ngspice`, also inside KiCad) | here or maker's PC | Netlists the agent can write and run in batch; real MOSFET/diode models | Microcontroller code |
| LTspice | maker's PC (Windows/macOS) | Vendor models (LT/ADI regulators), switching supplies | Agent automation (GUI) |
| Wokwi (wokwi.com, VS Code extension, `wokwi-cli`) | browser / VS Code / CI | ESP32, Arduino Uno/Nano/Mega, Pico, real firmware binaries, I2C/SPI parts, Wi-Fi to the internet, automation scenarios | Electrical limits, ESP8266, parts without a model |
| Tinkercad Circuits | browser, account | Arduino Uno beginners, breadboard view, multimeter on the virtual board | ESP32/Pico, PlatformIO, libraries outside its list |

Rule of thumb: electrical question → `sim_calc.py`, then ngspice/Falstad if it says "use a
simulator". Code question → Wokwi. Uno-only beginner who wants to see a breadboard →
Tinkercad.

## 2. sim_calc.py cheat sheet

All subcommands accept SI suffixes (`4k7`, `100n`, `22m`) and `--json`.

| Situation | Command |
|---|---|
| HC-SR04 echo (5 V) into ESP32 | `divider --vin 5 --vout 3.2 --vmax 3.6 --vih 2.5` → suggests an E12 pair, checks worst case |
| Battery voltage on an ADC | `divider --vin 4.2 --r1 100k --r2 100k --vmax 3.3 --adc --battery` |
| LED on a GPIO | `led --vsupply 3.3 --vf 2.0 --ma 8 --pin-max-ma 20` |
| 12 V pump from ESP32 via IRLZ44N | `mosfet --vgs 3.3 --rds-on 25m --rds-spec-vgs 5 --vgs-th-max 2 --ma 1500 --inductive` |
| 5 V relay coil via 2N2222 | `bjt --vdrive 3.3 --ic-ma 75 --hfe-min 100` |
| AMS1117 from 5 V feeding ESP32 + sensors in a box at 40 °C | `ldo --vin 5 --vout 3.3 --ma 450 --package sot223 --ambient 40` |
| 18650 weather node, wakes every 10 min for 4 s (FAIL: ~110 d; waking every 20 min passes) | `battery --mah 2500 --active-ma 110 --active-s 4 --period-s 600 --sleep-ma 0.02 --quiescent-ma 0.005 --target-days 180` |
| Five I2C modules with 10 kΩ pull-ups each, 1 m cable | `pullup --vcc 3.3 --r 10k --r 10k --r 10k --r 10k --r 10k --cbus-pf 160 --mode standard` |
| Button debounce RC | `rc --r 10k --c 1u --debounce-ms 5` |

Read the `Verdict` line. FAIL lines name the fix; copy it into the Mismatch log Options.

## 3. Falstad (browser)

Falstad is for *showing* the maker what a circuit does: moving dots for current, live
voltages, a scope per element. Give the maker a short build list in the circuit's own words
("Draw → Inputs and Sources → DC voltage source 5 V; two resistors 6.8 k and 12 k in series to
ground; voltmeter across the 12 k"), then ask for one reading in the `Tell me` line.
Built-in examples (*Circuits* menu) cover RC filters, transistor switches, 555 timers and
op-amps; start from the closest one. Best use: open the inductor + switch example, remove the
diode, and let the maker see the spike; that settles "do I really need a flyback diode".
Falstad's text format changes between versions, so the agent does not write it; if the maker
wants a shareable circuit, they use *File → Export As Link*.

## 4. ngspice (offline, scriptable)

The first line of a netlist is always its title (SPICE ignores it). Write the netlist to the project folder (`sim/<name>.cir`), run
`ngspice -b sim/<name>.cir`, and paste only the result line into the Simulations table.

**MOSFET low-side switch with motor (inductive) load and flyback diode**
```
* pump switch: 12 V, 8 ohm + 2 mH motor, gate from 3.3 V GPIO
V1 vcc 0 12
VG gpio 0 PULSE(0 3.3 1m 1u 1u 5m 10m)
RG gpio g 100
RPD g 0 100k
LM vcc m 2m
RM m d 8
D1 d vcc D1N5819
M1 d g 0 0 NMOD
.model NMOD NMOS (VTO=1.5 KP=20 RS=0.02)
.model D1N5819 D (IS=1e-5 RS=0.04 BV=40)
.tran 10u 20m
.control
run
let isrc = -i(V1)
meas tran vds_max MAX v(d)
meas tran id_on AVG isrc from=3m to=5m
.endc
.end
```
Pass: `vds_max` < the MOSFET's Vds rating with margin. With D1 this netlist gives
`vds_max ≈ 12.4 V`, `id_on ≈ 1.49 A`; comment D1 out and `vds_max` jumps to kilovolts, which
is why the flyback diode is not optional;
`id_on` matches the motor current used in `sim_calc.py mosfet`. Replace the generic model
with the vendor's SPICE model when the part is chosen (vendors publish `.lib` files).

**Regulator inrush with a big bulk capacitor** (USB 500 mA limit, hot-plug)
```
* inrush: USB source with 0.3 ohm cable into 470 uF
V1 vin 0 PWL(0 0 10u 5)
RS vin a 0.3
C1 a 0 470u
.tran 1u 2m
.control
run
let isrc = -i(V1)
meas tran ipeak MAX isrc
.endc
.end
```
Pass: peak current acceptable for the source, or add soft start (NTC/MOSFET).

Model sources: vendor site of the exact part; ngspice's built-in models are generic and
answer "does the topology work", not "is this exact part enough".

## 5. Wokwi with PlatformIO

1. `python <SKILL>/scripts/wokwi_project.py bom.json --coverage` → see simulated /
   substituted / not simulated.
2. Write the files: `wokwi_project.py bom.json --out <project>`. They use the same pins as the
   wiring table from `check_parts.py --markdown`; if the wiring changes, regenerate (never edit
   pins in `diagram.json` by hand: that is how the sim and the bench drift apart).
3. Add a simulation env to `platformio.ini` when anything is substituted or stubbed:
   ```ini
   [env:esp32dev_sim]
   extends = env:esp32dev
   build_flags = ${env:esp32dev.build_flags} -D WOKWI_SIM
   ```
   and point `wokwi.toml` at `.pio/build/esp32dev_sim/…` (`--env esp32dev_sim`). In code:
   ```cpp
   #ifdef WOKWI_SIM
     RTC_DS1307 rtc;              // DS3231 substitute in Wokwi
     float readHumidity() { return 45.0; }   // BME280 has no Wokwi model: stub
   #else
     RTC_DS3231 rtc;
     float readHumidity() { return bme.readHumidity(); }
   #endif
   ```
   Keep the `#ifdef` blocks tiny: only the driver line differs, never the logic under test.
4. Run: VS Code → *Wokwi: Start Simulator*, or headless
   `wokwi-cli --timeout 20000 --expect-text "[READY]" --fail-text "Guru Meditation" .`
   (`WOKWI_CLI_TOKEN` from wokwi.com/dashboard/ci; the free plan has a monthly simulation-time
   limit). Validate the diagram with `wokwi-cli lint` if the CLI is installed.
5. Automate the acceptance checks with a scenario file (`--scenario sim/accept.yaml`):
   ```yaml
   name: 'pump turns on when soil is dry'
   version: 1
   steps:
     - wait-serial: '[READY]'
     - set-control:
         part-id: soil_capacitive_1
         control: position
         value: 1          # pot at max = dry (depends on calibration direction)
     - delay: 3000ms
     - wait-serial: 'pump=ON'
   ```
   Scenario steps are documented by Wokwi as alpha; if a step name fails, fall back to
   `--expect-text` on serial output.
6. Use the same serial markers as the P4 bring-up stages (`[READY]`, `[GATE n]`) so a
   passing simulation and the bench run read the same.

## 6. Tinkercad Circuits

Only Arduino Uno (and micro:bit) code runs. Use it when the maker is on an Uno, wants a
visual breadboard, and the parts exist in Tinkercad (LEDs, buttons, potentiometers, servos,
HC-SR04, PIR, LCD 16x2, temperature sensor TMP36, DC motors with L293D). Give the maker a
parts list and a wiring list in the same pin names as the wiring table; Tinkercad has no
import format the agent can write. Its multimeter can show currents: ask for that reading
when the question is electrical.

## 7. Recording results

One row per run in `maker-project.md` → `Simulations`:

| # | What | Tool / command | Pass criterion | Result | Status |
|---|---|---|---|---|---|
| S1 | HC-SR04 echo divider | `sim_calc.py divider --vin 5 --r1 6.8k --r2 12k --vmax 3.6 --vih 2.5` | ≤ 3.6 V, ≥ 2.5 V worst case | 3.47 / 2.92 V | PASS |

A FAIL row links its Mismatch log entry (`→ M3`).
