---
name: arduino-iot-debug
description: >-
  Closed-loop firmware development and hardware debugging for Arduino, ESP32
  (S2/S3/C3/C6), ESP8266, RP2040, STM32 and other microcontrollers with PlatformIO:
  write code, compile, flash, capture serial output, detect crashes/boot loops/
  watchdog/brownout, decode backtraces, and verify on real hardware. Use whenever the
  task involves starting a new Arduino/ESP/IoT project (requirements, wiring, scaffold,
  staged bring-up, acceptance test), an existing sketch or platformio.ini, wiring or GPIO choice,
  sensors (I2C/SPI), upload failures, "board not detected", garbled or missing serial
  output, Guru Meditation errors, resets, or Wi-Fi/MQTT on a microcontroller.
---

# Arduino & IoT Closed-Loop Debug

You cannot see the board, LEDs or wiring. **Serial output is your only eye** — so make the
firmware print evidence, capture it with bounded tools, and ask the user about anything
physical. Never claim "fixed" without a captured run that shows the expected behaviour.

If the project folder has a `maker-project.md` (written by the `maker-project-router` skill),
read it first: it holds the exact parts, the pin map and earlier decisions. When the evidence
points at a part, power or wiring decision rather than code, follow that skill's
"Walking back" table instead of patching around it in firmware.

`<SKILL>` below = the directory containing this file. Run every script **from the project
root** (the folder with `platformio.ini`); they read `platformio.ini`, `src/` and `.pio/`.

## Golden rules
1. **Never run unbounded monitors** (`pio device monitor`, `arduino-cli monitor`, `screen`) —
   they hang the agent. Use `serial_capture.py` / `debug_cycle.py` (always bounded, always
   release the port).
2. **One iteration = one call:** `debug_cycle.py` builds, uploads, captures, analyses and
   decodes crashes, printing a compact digest. Don't run `pio run` + `pio run -t upload` +
   capture separately unless isolating a step.
3. **Never guess the port or env when there are several.** The scripts refuse; pass `--port` /
   `--env`. Flashing the wrong board is worse than asking.
4. **Check pins and electrical limits** in `references/esp32_pinout_safety.md` before
   assigning GPIOs or describing wiring. Wrong strapping pins = boot failures that look like code bugs.
5. **Verify with evidence:** a fix is done only when a capture shows the success marker
   (`--until "\[READY\]"` or a specific value) and no faults.
6. **Ask before destructive or irreversible actions:** `pio run -t erase` (wipes NVS/Wi-Fi
   credentials/SPIFFS), burning eFuses, `-t bootloader`/AVR fuses, disabling the brownout
   detector, OTA to a deployed device.

## Keeping the maker in flow
Rules shared by every skill in this tree live in the `maker-project-router` skill:
`references/flow_rules.md` (read it at the start of any project or long debugging session) and
the project file `maker-project.md`. In short:
- **Decide** what is reversible or checkable by you; **assume** cheap unknowns and log them in
  `Assumptions`; **ask** (≤ 3 questions, each with a default) only for physical facts, damage
  risk, irreversible steps, credentials and requirement changes.
- End every reply with one `Next / Expect / Tell me` block: one action, what to expect, what to report.
- This skill owns phase P4: power-up, then bring-up stages 0–6. Pass each with evidence, print
  `[GATE <id>] <what> ✓ <evidence>` and update `Checkpoints` in `maker-project.md`.
- Log every mismatch (part↔board, part↔library, plan↔evidence…) in the `Mismatch log` of
  `maker-project.md`; open `HIGH` entries block the next gate. Read the file before asking.
  Without the router installed, keep the same sections in a `maker-project.md` you create.

## Environment setup (first time on a machine, or preflight FAIL)
```powershell
python <SKILL>/scripts/setup_env.py                      # read-only diagnosis with [FIX] lines
python <SKILL>/scripts/setup_env.py --install --board esp32dev   # only after the user agrees
```
`--install` does user-space installs only (pyserial, PlatformIO venv, toolchain prefetch — tell
the user the download size first: ESP32 ≈ 1–3 GB). Drivers, PATH, groups, udev, registry and
moving projects out of OneDrive are the user's steps: relay the `[FIX]` lines. A board that is
plugged in but not listed → `list_boards.py` shows `DRIVER!` rows (driver vs. cable).
Details per OS: `references/environment_setup.md`.

## Fast path
```powershell
python <SKILL>/scripts/preflight.py                      # once per session: tools, envs, bauds, ports
python <SKILL>/scripts/debug_cycle.py --build-only       # compile check, no hardware needed
python <SKILL>/scripts/debug_cycle.py --until "\[READY\]" --duration 15   # full iteration
```
`debug_cycle.py` options: `--env`, `--port COM5`, `--send "status"` (repeatable), `--send-delay`,
`--no-upload` (capture only), `--no-reset`, `--clean`, `--max-print N`, `--wait-port S`,
`--expect`, `--check`, `--soak N` (acceptance, see "Starting a new project").
Full logs: `.pio/skill-logs/{build,upload,serial_last}.log` — read them only when the digest
is not enough.

| Exit | Meaning | Do next |
|---|---|---|
| 0 | Clean run (and `--until` matched) | Confirm the printed values are actually correct. |
| 2 | Usage/env problem (no ini, ambiguous env/port, tools missing) | Follow the message. |
| 3 | Port could not be opened after upload | Port busy / re-enumerated: see message. |
| 4 | Runtime faults, success marker not seen, or `[CHECK] FAIL` | Read the `[FAULT]`/`[CHECK]` lines + decoded frames. |
| 10 | Compile failed | Fix the **first** error line (prefix `E`); use the `hint:` lines. |
| 11 | Upload failed | Hardware/driver/port issue — do not edit firmware logic. |

## Individual tools
- `list_boards.py [--json]` — ports with family (esp/avr/native/stm32), Bluetooth ignored.
- `serial_capture.py --duration 10 [--reset] [--until RE] [--send CMD] [--decode]` — capture only.
  Baud defaults to the env's `monitor_speed`, else the `Serial.begin()` value in `src/`.
  `--reset` picks the right method per board (ESP RTS→EN, AVR DTR pulse, none for native USB).
- `decode_backtrace.py [--log F] [--env E]` — decodes the **last** crash in
  `.pio/skill-logs/serial_last.log` by default; checks the ELF matches the crashing firmware
  (`ELF file SHA256`) and marks `<-- YOUR CODE` frames.

## Debugging discipline
1. **Reproduce first.** Get a capture that shows the problem before changing code.
2. **Read the first fault**, not the last: a panic causes the reboot that causes the boot loop.
3. **One hypothesis → one minimal change → one cycle.** Write the hypothesis in one sentence
   before editing. If the evidence contradicts it, revert that change.
4. **Add evidence when blind:** boot banner with build time, checkpoints `[CP1]..`, `[MEM]`
   lines, I2C scan (snippets: `references/firmware_debug_patterns.md`). The build time in the
   banner proves the new firmware is running.
5. **Separate layers:** compile error ≠ upload error ≠ runtime fault ≠ hardware fault. Power,
   wiring and strapping problems are not fixed in code (`references/troubleshooting.md` §6).
6. **Budget:** after 3 cycles without new information, stop changing code. Summarise the evidence
   and ask the user targeted hardware questions (what powers it, exact wiring per pin, module
   variant, what LEDs do).

## Starting a new project
Follow `references/project_development.md`. In short:
1. **Requirements interview** — one message asking only what's unknown: exact board/module, exact
   part numbers, power source and loads, 3.3 V/5 V, expected behaviour with value ranges,
   network. Turn answers into numbered requirements, each with a measurable check.
2. **Wiring table** (part pin → board pin → voltage → note), every pin checked against
   `esp32_pinout_safety.md`, given to the user **before** they wire.
3. **Scaffold:** `python <SKILL>/scripts/new_project.py --board <id> --dir <path> [--wifi] [--usb-cdc]`
   → ini, `main.cpp` with the serial protocol (`[BOOT] [INIT] [READY] [DATA] [MEM]`) and a
   command shell, `config.h` pin map, optional non-blocking Wi-Fi + git-ignored `secrets.h`.
4. **Staged bring-up:** skeleton → bus scan → one part at a time → actuators → network → logic.
   One stage per cycle, each with its own pass criteria; never add two untested things at once.
5. **Acceptance:** done only when one run passes every requirement:
   `debug_cycle.py --soak 300 --expect "\[INIT\] x ok" --check "temp=([-\d.]+) in 15..35"`.

Acceptance flags (also on `serial_capture.py`): `--expect RE` must appear; `--check "RE in A..B"`
every captured number in range (NaN fails); `--soak N` runs N s — any reboot or falling
`[MEM] heap=` trend fails.

## Writing firmware that works the first time
- Identify board, core and platform from `platformio.ini` (ESP32 core 2.x vs 3.x APIs differ —
  see `references/platformio_templates.md`). Never write peripheral code for the wrong core.
- `monitor_speed` == `Serial.begin()` baud; pin `lib_deps` versions.
- Keep the serial protocol: `[BOOT]` first, `[READY]` last in `setup()`, `[ERR]` on every failure.
- Actuator pins to their safe state at the very start of `setup()`.
- Non-blocking `loop()` (`millis()` timers), timeouts on every wait, no `delay()` in ISRs,
  `IRAM_ATTR` on ESP ISRs, `volatile` for ISR-shared variables.
- Check return values of `begin()`/connect calls; retry with backoff instead of hanging.
- AVR: `F("...")`, no `String` building in loops; watch the RAM % in the build digest.
- Credentials only in `include/secrets.h` (git-ignored) — ask the user, never invent or commit them.

## References (load only what the current problem needs)
- `references/environment_setup.md` — setup order, agent-vs-user steps, Windows/Linux/macOS
  drivers and permissions, synced/long/non-ASCII paths, common setup errors.
- `references/project_development.md` — requirements interview, wiring table, staged bring-up,
  architecture rules, common sensor libraries and traps, acceptance test.
- `references/troubleshooting.md` — symptom → cause → next step (build, upload, silent/garbled
  serial, panics, resets, I2C/sensors/Wi-Fi, power), reset-reason and exception tables.
- `references/firmware_debug_patterns.md` — boot banner, debug macros, checkpoints, memory
  monitor, I2C scanner, serial command shell for `--send`, ISR rules.
- `references/esp32_pinout_safety.md` — ESP32/S3/C3, ESP8266, Uno/Nano, Mega, Pico pins and
  electrical limits.
- `references/platformio_templates.md` — tested `platformio.ini` templates and platform choice.

## Without PlatformIO (Arduino CLI projects)
Build/upload with `arduino-cli compile -b <fqbn> --output-dir build` and
`arduino-cli upload -b <fqbn> -p <port>`; then use `serial_capture.py --port <port> --reset` and
`decode_backtrace.py --elf build/<sketch>.ino.elf --log <log>`.
