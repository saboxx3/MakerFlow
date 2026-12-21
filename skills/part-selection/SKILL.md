---
name: part-selection
description: >-
  Picks the board and exact parts (module variants, not just chip names) for a
  microcontroller project from its requirements, before anything is bought: which sensor,
  display, motor driver, relay or board to use for Arduino, ESP32, ESP8266 or Raspberry Pi
  Pico, with supply voltage, logic level, interface, current and library recorded for each,
  and safer alternatives to common trap parts (DHT11, HC-SR04 on 3.3 V, 5 V relay modules,
  L298N, LCD1602 on ESP32). Use when the user asks "which sensor/board/motor should I use",
  compares parts, has an idea but no parts list, or a requirement has no part yet.
---

# Part Selection

Goal: every requirement is covered by one **exactly identified** part that fits the chosen
board, so the compatibility check finds little and nothing is bought twice.
"Temperature sensor" is not a choice; "SHT31-D breakout (2.4-5.5 V, I2C 0x44)" is.

`<SKILL>` = the directory containing this file. The tools live in the sibling skill:
`<SKILL>/../compatibility-check/scripts/check_parts.py` (called `check_parts.py` below).

## Workflow

1. **Read** `maker-project.md` in the project folder if it exists: Requirements, Constraints,
   Parts already chosen, Stale. Otherwise work from the user's message.
2. **Fill the gaps in one message** (only what's unknown, each with a default):
   what it must measure/do with ranges, where it runs (indoor/outdoor/water), power (USB,
   adapter, battery and how long), network (Wi-Fi, BLE, none), budget, parts the user
   already owns. Parts they already own are fixed inputs; check them, don't replace them
   without a reason.
3. **Choose the board first** (table below): it fixes the logic level, radio, ADC and pin
   budget every other choice depends on.
4. **For each requirement**, list candidates on that board:
   `python check_parts.py --find <capability> --board <board> [--needs wifi]`
   (`humidity`, `temperature`, `distance`, `motion`, `display`, `switch`, `motor_driver`,
   `soil_moisture`, `light`, `clock`, `location`, `rfid`, `storage`, `analog_channels`,
   `gpio_expander`, …; an unknown word lists all capabilities). Results are ranked OK → WARN →
   FAIL for that board. `--show <part>` gives the full record (traps, libraries, addresses).
   Pick by the rules below; if the best part isn't in the catalog, research it (datasheet,
   current listings via web search) and record it as a custom `spec` (see the
   compatibility-check skill).
5. **Offer a choice only when it changes cost, difficulty or capability**, at most two
   options with one line each. Otherwise decide, and give the reason in a few words.
6. **Record** each part in the Parts table of `maker-project.md`: exact identity (module and
   variant), supply V, logic V, interface/address, peak mA, `owner/library@version`, reason.
   Look up the current library version with `pio pkg search "<name>"` or its registry page;
   write `@?` if you couldn't check. Variants you assumed (e.g. "3.3 V BME280 board") go in
   Assumptions, the maker's answers in Decisions. If a part replaces an earlier choice, add
   the affected sections to `Stale` and a Mismatch log entry (kind requirement↔part or
   part↔board).
7. **Gate:** every requirement maps to a named part. Then hand over to the
   `compatibility-check` skill with the same parts as a `bom.json` (it is the check for this
   phase's output; don't skip it even if every part came up OK in `--find`, because clashes
   between parts only show up together).

## Choosing the board

| Need | Default pick | Why |
|---|---|---|
| Wi-Fi, general | ESP32-WROOM-32 DevKit (`esp32dev`) | Most examples, 2 I2C buses, many pins, BT classic |
| Wi-Fi, small / low cost / native USB | ESP32-C3 (`esp32-c3-devkitm-1`) | Tiny, but few pins and one ADC unit usable with Wi-Fi |
| Camera, lots of RAM, USB device | ESP32-S3 (`esp32-s3-devkitc-1`, N8R8/N16R8) | PSRAM, native USB; check which pins PSRAM takes |
| Battery, months | Bare ESP32-C3/S3 module or a low-quiescent board (FireBeetle, LOLIN D32, XIAO) | Dev boards waste 5-30 mA in sleep |
| No network, 5 V parts, beginners | Arduino Uno/Nano (`uno`, `nanoatmega328`) | 5 V logic, huge tutorial base; only 2 KB RAM |
| Many pins / several serial parts | Arduino Mega 2560 | 3 free hardware UARTs, 54 pins |
| Precise timing, PIO, cheap | Raspberry Pi Pico / Pico W | 3 ADC pins only |
| Existing ESP8266 project | D1 mini (`d1_mini`) | Only one ADC, few safe pins; prefer ESP32 for new work |

## Selection rules (apply in order)

1. **Match the logic level.** On 3.3 V boards (ESP32/ESP8266/Pico) prefer parts that run at
   3.3 V or whose module powers its logic from VCC (most I2C breakouts). Every 5 V-only part
   costs a level shifter or divider. On 5 V boards, 3.3 V-only parts (RC522, ILI9341 logic,
   GPS RX) cost the same.
2. **Digital bus over analog.** I2C sensors beat analog ones (ADC noise, ESP32 ADC2 vs Wi-Fi,
   ESP8266 has one ADC). Plan I2C addresses as you pick: prefer parts with a selectable address.
3. **Non-blocking over blocking** when the device also does networking or motion
   (SHT31/AHT20 over DHT, VL53L0X over HC-SR04 when timing matters).
4. **Power is part of the choice.** Servos, motors, LED strips, MQ gas heaters and relays have
   current numbers that decide the supply. Write the peak mA with the part, and plan the
   supply now, not after the first brownout.
5. **Maintained library for this core.** Check the library supports the board's platform and
   core version (ESP32 core 2.x vs 3.x). A part without a library is a firmware project of its own.
6. **Common beats clever.** Pick modules with many tutorials and multiple sellers, unless a
   requirement rules them out.
7. **Avoid list** (the catalog flags these; say why when the user proposes one):

| Instead of | Prefer | Because |
|---|---|---|
| DHT11 | AHT20, SHT31 (DHT22 if code exists) | ±2 °C, integer values, blocking reads |
| HC-SR04 on 3.3 V | HC-SR04P / RCWL-1601, VL53L0X | 5 V echo needs a divider |
| Blue 5 V relay module on 3.3 V | Relay module with 3.3 V / H-L trigger, or a transistor | Often never switches off |
| L298N | TB6612FNG, DRV8833 | 2-3 V drop, heat, weak small motors |
| LCD1602 I2C on 3.3 V | SSD1306 OLED | 5 V pull-ups on SDA/SCL |
| Resistive soil probe | Capacitive soil sensor v1.2 | Corrodes in weeks |
| LM35 | DS18B20, TMP117/SHT31 | Needs ≥ 4 V, analog |
| HC-05 on ESP32 | The ESP32's own Bluetooth | Redundant module |
| Catalex microSD module on a shared SPI bus | Bufferless 3.3 V microSD breakout | MISO never released |

## Output to the user

Short: the board with its reason, then one line per requirement → part → reason, the
estimated power supply, and anything they must still decide. Then run the compatibility check
and report its verdict in the same reply if you can, so the maker gets one answer instead of two.
