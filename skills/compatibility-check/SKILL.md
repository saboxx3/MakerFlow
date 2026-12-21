---
name: compatibility-check
description: >-
  Proves that a microcontroller board and its parts work together before anything is bought
  or wired: supply voltage, 3.3 V/5 V logic levels, I2C pull-ups to the wrong rail, current
  budget of the board regulator and power source, servos/motors/LED strips that need their
  own supply, I2C address clashes, SPI MISO sharing, UART and ADC counts (ADC2 vs Wi-Fi on
  ESP32), strapping/flash/console pins, library support per core, RAM, and parts best avoided,
  with a concrete fix or alternative part for each problem. Use when the user asks "will X
  work with Y", shares a parts list or shopping cart, adds or swaps a part, or before writing
  a wiring table for Arduino, ESP32, ESP8266 or Raspberry Pi Pico projects.
---

# Compatibility Check

Most "my code doesn't work" hardware problems were decided at the shopping cart: a 5 V
sensor on a 3.3 V board, a relay that never turns off, a servo that browns out the ESP32,
two sensors on the same I2C address. This skill catches them in one call and gives the
maker a fix they can act on, so they stay in flow instead of debugging the wrong layer.

`<SKILL>` = the directory containing this file.

## Workflow

1. **Read the project file** `maker-project.md` in the project folder if it exists (board,
   Parts table, Constraints, Stale list). Otherwise use what the user said.
2. **Write the BOM** as JSON (format below) to the project folder as `bom.json`. Use catalog
   keys where they fit (`--parts` lists them, `--show <part>` shows one). Ask only what would
   change the result and you can't infer, in one message, with a default each:
   exact board, module variant when it matters (e.g. "5 V or 3.3 V relay module?"), power
   source, whether Wi-Fi/BLE is used.
3. **Run** `python <SKILL>/scripts/check_parts.py bom.json` (add `-v` to also see each part's
   traps). Exit 0 = no FAIL, 4 = at least one FAIL, 2 = usage problem.
4. **Fix every FAIL** with the user's preference in mind: change the part (the fix line names
   catalog alternatives), add a level shifter/divider (then set `"level_shifter": true` on that
   part), move a part to its own supply (`"rail": "external"`), set an I2C address, or pin.
   Decide small fixes yourself and say what you changed; ask only when the fix changes cost,
   the shopping list, or what the device does. Re-run until exit 0.
5. **Decide each WARN**: fix it, or keep it and say why in one line ("servo on USB is fine for
   a bench test; final build gets a 5 V 2 A supply").
6. **Write back** with `--markdown`: paste its Parts, Compatibility, Power budget and Wiring
   sections into `maker-project.md` (replace those sections, keep the rest). Then:
   - Each FAIL or WARN that changed or questions an earlier decision becomes a Mismatch log
     entry (the template's `### M<n>` block). Severity: FAIL on logic level or supply =
     **HIGH** (damage risk, ask before powering); other FAIL = **HIGH** (blocks the goal);
     WARN = **MED**; part traps you chose to mention = **LOW**. Kind is usually part↔board,
     part↔part or part↔library; Evidence = the checker line plus the datasheet value;
     Status `fixed` once a re-run is clean, `accepted risk` for a WARN the maker keeps.
   - Defaults you picked without asking (power source, module variant) go in Assumptions;
     the maker's answers go in Decisions so they are not asked again.
   - Remove fixed items from `Stale`. Open HIGH entries block the gate to wiring.
7. **Tell the user** in a few lines: verdict, what changed and why, the shopping-list delta
   (shifters, supplies, swapped parts), and the next step: the required simulations (P2S,
   `circuit-simulation`) when the plan lists any, otherwise wiring (P3).

No project file and the user only asked a quick "will X work with Y"? Run the check, answer
in two or three sentences with the fix, and skip the file.

## BOM format

```json
{
  "board": "esp32dev",
  "needs": ["wifi"],
  "power": {"source": "usb", "max_ma": 500},
  "parts": [
    {"part": "bme280", "reason": "temp + humidity"},
    {"part": "mpu6050", "i2c_address": "0x69"},
    {"part": "sg90", "qty": 2, "rail": "external"},
    {"part": "ws2812b", "units": 30},
    {"part": "relay_5v", "level_shifter": true},
    {"part": "lm35", "override": {"supply_v": [4.0, 30.0]}},
    {"id": "flow", "name": "YF-S201 flow sensor", "spec": {
       "supply_v": [4.5, 18], "io": "supply", "signals": {"OUT": "interrupt_in"},
       "current_ma": 15, "libs": {"*": "builtin"}}}
  ],
  "pins": {"bme280.SDA": 21, "flow.OUT": "GPIO27"}
}
```

- `board`: `--boards` lists keys and aliases (esp32dev, esp32-s3-devkitc-1, esp32-c3-devkitm-1,
  d1_mini, uno, nanoatmega328, megaatmega2560, pico, rpipicow). Unknown board: pick the closest
  and tell the user.
- `power.source`: `usb` (500 mA default), `adapter` (give `max_ma`), `battery` (give `v`,
  `max_ma`). `"battery": true` also flags dev-board sleep current.
- Per part: `qty` (separate instances, ids get `#1`, `#2`), `units` (LEDs in a strip, modules
  in a chain), `rail` (`3V3`, `5V`, `external` + `supply_v`), `i2c_address`, `i2c_bus`,
  `level_shifter`, `override` (change catalog fields for a different variant), `reason`.
- **Unknown part:** don't guess. Read its datasheet or listing (web search), then describe it
  with `spec` using the catalog's fields (documented at the top of `PARTS` in
  `scripts/catalog.py`): `supply_v`, `io` ("supply" or a fixed volt), `out_v`, `in_max_v`,
  `vih_v`, `signals`, `i2c`, `current_ma`, `peak_ma`, `external`, `libs`. Say which values came
  from where.
- `pins`: optional `"<id>.<SIGNAL>": pin`. Given pins are checked; missing ones are
  auto-assigned from the safest free pins and marked `auto` in the wiring table.

## What the checker knows, and what it doesn't

Checked: supply range per rail; part outputs above the board's max input; board HIGH below the
part's VIH (relay modules, WS2812, MAX7219); module I2C pull-ups to 5 V on 3.3 V boards and
5 V AVR pull-ups on 3.3 V parts; 3V3 regulator load and source budget (typical and peak);
external-supply parts; dev-board sleep current; I2C addresses incl. secondary ones (DS3231
EEPROM, PCA9685 All-Call), re-addressing, second bus, mux; SPI MISO that never tristates;
UART count; ADC count and ADC2 + Wi-Fi; forbidden/console/strapping/input-only/PWM/interrupt
pins; AVR hardware I2C pins and Servo PWM loss; library per platform; display RAM; radio
needs; parts best avoided; parts made redundant by the board.

Not checked: signal timing and blocking libraries (DHT, `pulseIn`), cable length, I2C bus
capacitance with many modules, thermal limits, mains safety, battery chemistry/charging.
Mention these yourself when they apply. **Mains or Li-ion charging in the project: say clearly
what must not be done before giving any wiring.**

Numbers are typical module values for go/no-go decisions. When the user has the exact module,
its datasheet wins: use `override`.

## After the check

- Wiring (Phase 3): the `## Wiring` rows are the start of the wiring table. Check them against
  the `arduino-iot-debug` skill's `references/esp32_pinout_safety.md`, add dividers/shifters as
  their own rows, and keep `include/config.h` identical.
- A part changes later: re-run with the new BOM, then add the affected Compatibility, Wiring
  and Firmware sections to `Stale` in `maker-project.md`.
- Evidence from debugging contradicts the check (brownout, I2C not found, wrong readings):
  update the BOM with what is actually on the bench (variant, address, supply), re-run, and
  log the mismatch.
