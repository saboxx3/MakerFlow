# New Project Development (from scratch)

Goal: a device that is **proven** to meet its requirements on real hardware, built in small
verified stages so every failure points at one new thing.

## Contents
1. Requirements interview (before any code)
2. Wiring table
3. Scaffold
4. Staged bring-up
5. Architecture rules
6. Common parts: libraries and traps
7. Acceptance test (definition of done)

---

## 1. Requirements interview

Ask only what is unknown; batch the questions in one message (how to ask, and what to decide
or assume instead: the router skill's `references/flow_rules.md` §1–2). Without these answers the
agent guesses, and guesses here become "mystery" bugs later.

| Topic | Ask | Why |
|---|---|---|
| Board | Exact board/module (e.g. "ESP32-WROOM DevKit 30-pin", "ESP32-S3 N16R8", "Nano clone CH340") | Pins, flash/PSRAM, USB port type, bootloader |
| Parts | Exact part numbers of sensors/actuators/modules (BME280 vs BMP280, DHT11 vs DHT22, relay module voltage) | Library, I2C address, voltage |
| Power | What powers board and loads (USB, adapter V/A, battery)? Motors/servos/LED strips? | Brownouts, need for separate supply |
| Levels | Are all modules 3.3 V or 5 V? | Level shifting, damage risk |
| Behaviour | What should happen, how often, what values are "correct" (ranges)? | Acceptance criteria |
| Network | Wi-Fi/MQTT/HTTP? Broker/server address? | Which stages exist |
| Constraints | Battery life, deep sleep, response time, offline behaviour | Architecture |

Turn the answers into numbered requirements with measurable checks, e.g.
`R1 temperature printed every 2 s, 15..35 °C indoors -> --check "temp=([-\d.]+) in 15..35"`.

## 2. Wiring table

Give the user a table **before** they wire anything, after checking each pin in
`esp32_pinout_safety.md`:

| Part pin | Board pin | Voltage | Note |
|---|---|---|---|
| BME280 VIN | 3V3 | 3.3 V | |
| BME280 GND | GND | | |
| BME280 SDA | GPIO21 | 3.3 V | default I2C SDA |
| BME280 SCL | GPIO22 | 3.3 V | default I2C SCL |
| Relay IN | GPIO26 | 3.3 V logic | relay module powered from 5 V, common GND |

Put the same pins in `include/config.h`. Mention anything that must not be done (e.g. "do not
power the servo from the 3V3 pin").

## 3. Scaffold

```powershell
python <SKILL>/scripts/new_project.py --board esp32dev --dir <project> [--wifi] [--usb-cdc]
```
Produces `platformio.ini`, `src/main.cpp` (serial protocol + command shell + memory reports),
`include/config.h`, optional `src/net.cpp` + `include/secrets.h` (git-ignored). Unknown board:
find the id with `pio boards <keyword>` and pass `--platform`. Existing project: don't
scaffold; adapt it toward the same serial protocol instead.

Serial protocol used by the tools: `[BOOT]` once per boot, `[INIT] <part> ok` / `[ERR] ...`,
`[READY]` after setup, `[DATA] key=value ...` periodically, `[MEM] heap=<n>` periodically.

## 4. Staged bring-up

One stage per cycle. Don't start a stage until the previous one passes. Phase gates P1–P3 (parts,
compatibility, wiring) and the power-up check come first; the checkpoint table lives in the
project's `maker-project.md` (router skill's `references/flow_rules.md` §4). Keep earlier checks
in later runs so regressions show up.

| Stage | Add | Pass criteria (debug_cycle flags) |
|---|---|---|
| 0 Skeleton | scaffold only | `--build-only`, then `--until "\[READY\]"` |
| 1 Bus check | `Wire.begin` + I2C scan (temporary) | `--expect "\[I2C\] found 0x76"` |
| 2 Each part | one driver + `[INIT] x ok` + values in `[DATA]` | `--expect "\[INIT\] bme280 ok" --check "temp=([-\d.]+) in 15..35"` |
| 3 Actuators | outputs with safe default state at boot | command via `--send` + `--expect` on the confirmation line |
| 4 Network | `--wifi` code, then MQTT/HTTP | `--expect "\[NET\] connected" --duration 30` |
| 5 Logic | state machine, thresholds, timing | requirement-specific `--expect/--check` |
| 6 Soak | nothing new | `--soak 300` (+ all earlier checks) |

If a stage fails, the bug is in what that stage added (or in the wiring for it). Ask the user
to confirm the wiring of that part before changing code a second time.

## 5. Architecture rules

- **Non-blocking loop:** `loop()` runs often (ms), polls serial/network, and does work when a
  `millis()` timer expires. No `delay()` > ~10 ms, no `while` without a timeout.
- **State machine** for anything with modes (connecting / running / error / sleeping), not
  nested flags. Print state changes: `[STATE] RUN -> FAULT reason=...`.
- **Every external call can fail:** check `begin()`, reads (NaN), connects; print `[ERR]` and
  recover (retry with backoff) instead of hanging.
- **Safe outputs:** set actuator pins to the safe state at the very start of `setup()`
  (relays off, motors stopped) before anything that might fail.
- **Modules:** one `.cpp/.h` per subsystem (`sensors`, `net`, `actuators`) once `main.cpp`
  passes ~200 lines. Globals `static` in their file.
- **Config in one place:** pins and intervals in `config.h`; credentials only in `secrets.h`.
- **Memory:** fixed-size buffers, no `String` growth in loops (AVR especially), `F()` on AVR.
- **ESP32 tasks:** only when truly concurrent work is needed; give stacks headroom (check
  `uxTaskGetStackHighWaterMark`), protect shared data with a mutex/queue, `vTaskDelay` in loops.
- **Timing math:** `if (millis() - last >= interval)` (rollover-safe), never `millis() > next`.
- **Deep sleep:** print the wake reason; everything not in RTC memory is lost; Serial must be
  re-initialised; on ESP8266 GPIO16 → RST.
- **OTA / remote devices:** only with the user's agreement; keep a serial-flashable fallback.

## 6. Common parts: libraries and traps

Pin versions you actually built with (`lib_deps = owner/name@^x.y.z`); look up the current
version with `pio pkg search`.

| Part | Library (owner/name) | Traps |
|---|---|---|
| BME280 / BMP280 | `adafruit/Adafruit BME280 Library` / `adafruit/Adafruit BMP280 Library` | Address 0x76 or 0x77; BMP280 has no humidity; chip id tells which part. |
| DHT11/DHT22 | `adafruit/DHT sensor library` (+ `adafruit/Adafruit Unified Sensor`) | Read ≤ every 2 s; NaN = timing/pull-up; DHT11 is integer-only. |
| DS18B20 | `paulstoffregen/OneWire` + `milesburton/DallasTemperature` | 4.7 kΩ pull-up; 85.0 = no conversion; -127 = disconnected. |
| SSD1306 OLED | `adafruit/Adafruit SSD1306` (+ GFX) | 0x3C vs 0x3D; 128×64 buffer = 1 KB RAM (half of an Uno). |
| MPU6050 | `adafruit/Adafruit MPU6050` | 0x68/0x69 (AD0); needs settle time. |
| HC-SR04 | (no lib needed) | 5 V echo → divider on 3.3 V boards; `pulseIn` timeout. |
| Servo | `Servo` (AVR) / `madhephaestus/ESP32Servo` (ESP32) | Separate 5 V supply; AVR Servo disables PWM on 9/10. |
| WS2812 | `fastled/FastLED` or `adafruit/Adafruit NeoPixel` | 5 V data level from 3.3 V MCU is marginal; 60 mA/LED at full white; resistor + capacitor. |
| MQTT | `knolleary/PubSubClient` | Default packet size 256 B (`setBufferSize`); call `loop()` often; unique client id. |
| JSON | `bblanchon/ArduinoJson` | v6 vs v7 API differ; size buffers on AVR. |
| HTTP (ESP32) | built-in `HTTPClient` | `https` needs `WiFiClientSecure` (+ cert or `setInsecure()` only for tests). |

## 7. Acceptance test (definition of done)

The project is done when **one** run proves every requirement:
```powershell
python <SKILL>/scripts/debug_cycle.py --soak 300 `
  --expect "\[READY\]" --expect "\[INIT\] bme280 ok" --expect "\[NET\] connected" `
  --check "temp=([-\d.]+) in 15..35" --check "hum=([-\d.]+) in 10..90"
```
Pass = exit 0: no faults, no reboot, heap not declining, every `[CHECK] PASS`. Report the
summary lines to the user together with the wiring table and any `[ASK USER]` assumptions
that were never confirmed.
