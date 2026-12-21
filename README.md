# arduino-iot-debug-skill

Closed-loop firmware development and hardware-debugging skill for AI coding agents
(**Claude Code**, **Antigravity**, **Cursor**, …) built on **PlatformIO Core** and **pyserial**.

Supports **Arduino (Uno/Nano/Mega/Leonardo)**, **ESP32 / S3 / C3 / C6**, **ESP8266**, **RP2040**,
**STM32** and the rest of PlatformIO's boards.

## Why
An agent cannot see the board. This skill gives it bounded, token-efficient tools that turn the
serial console into reliable evidence, plus the domain knowledge to interpret it:

* **One call per iteration** — `debug_cycle.py` builds, uploads, captures, analyses and decodes
  crashes, printing a compact digest (errors, project warnings, RAM/flash usage, targeted hints)
  instead of thousands of compiler lines. Exit codes tell the agent which layer failed.
* **Fault classification with next steps** — panics, watchdogs, brownouts, boot loops (counted
  from reset banners), ROM download mode, flash boot errors, heap/stack faults, garbled baud,
  silence, I2C/Wi-Fi errors — each with a concrete hint.
* **Accurate crash decoding** — last crash only, Xtensa / RISC-V / ESP8266 aware, ELF-vs-device
  SHA check, project frames marked `<-- YOUR CODE`.
* **Safe hardware handling** — board-aware reset (ESP RTS→EN, AVR DTR, none for native USB),
  never opens at 1200 baud, waits for re-enumerating ports, refuses to guess between several
  boards or envs, always releases the port.
* **Environment setup** — `setup_env.py` diagnoses Python/pyserial/PlatformIO, USB driver
  problems (Windows Device Manager codes), synced/long/non-ASCII paths, Linux dialout/udev/brltty,
  disk space and missing toolchains; `--install` (user-space only) installs PlatformIO in its
  own venv and prefetches toolchains so the first build doesn't time out.
* **From-scratch development** — requirements interview, wiring table, `new_project.py`
  scaffold (serial protocol `[BOOT] [INIT] [READY] [DATA] [MEM]`, command shell, pin map,
  non-blocking Wi-Fi, git-ignored secrets), staged bring-up, and machine-checked acceptance
  (`--expect`, `--check "temp=([-\d.]+) in 15..35"`, `--soak 300` with reboot/heap-leak detection).
* **References** — symptom→cause tables, instrumentation snippets, pinout/electrical safety for
  ESP32/S3/C3/ESP8266/Uno/Mega/Pico, `platformio.ini` templates (incl. ESP32 core 2.x vs 3.x).

## Layout
```
SKILL.md                          agent instructions (workflow, rules, exit codes)
scripts/setup_env.py              first-time setup: diagnose + user-space install/prefetch
scripts/new_project.py            scaffold a debuggable PlatformIO project
scripts/preflight.py              environment + project check in one call
scripts/debug_cycle.py            build -> upload -> capture -> analyse -> decode
scripts/serial_capture.py         bounded capture with fault analysis
scripts/decode_backtrace.py       ESP32/ESP8266 crash decoder
scripts/list_boards.py            board/port detection (--json)
scripts/_common.py                shared helpers
assets/project_template/          main.cpp / config.h / net.cpp / docs/MISMATCH_LOG.md templates
references/project_development.md requirements, wiring, bring-up, acceptance
references/flow_rules.md          ask vs decide, next-step block, gates, mismatch handling
references/environment_setup.md   per-OS setup, drivers, permissions, setup errors
references/troubleshooting.md     symptom -> cause -> next step
references/firmware_debug_patterns.md
references/esp32_pinout_safety.md
references/platformio_templates.md
tests/test_offline.py             hardware-free tests (python -m unittest discover tests)
```

## Requirements
* Python 3.9+
* Everything else: `python scripts/setup_env.py` (diagnose) then `--install` (pyserial,
  PlatformIO venv, toolchain prefetch). Manual alternative: `python -m pip install -U platformio pyserial`.

## Installation
**Claude Code** (personal skill):
```powershell
git clone https://github.com/saboxx3/arduino-iot-debug-skill.git "$HOME\.claude\skills\arduino-iot-debug"
```
or per project into `.claude/skills/arduino-iot-debug`.

**Antigravity**:
```powershell
git clone https://github.com/saboxx3/arduino-iot-debug-skill.git "$HOME\.gemini\config\skills\arduino-iot-debug"
```

**Other agents**: copy the folder into the agent's skills directory.

## Usage
```powershell
python <skill>/scripts/new_project.py --board esp32dev --dir weather-station --wifi
```
Then from the PlatformIO project root:
```powershell
python <skill>/scripts/preflight.py
python <skill>/scripts/debug_cycle.py --build-only
python <skill>/scripts/debug_cycle.py --until "\[READY\]" --duration 15
python <skill>/scripts/debug_cycle.py --no-upload --send status --until "\[STATUS\]"
python <skill>/scripts/debug_cycle.py --soak 300 --expect "\[NET\] connected" --check "temp=([-\d.]+) in 15..35"
python <skill>/scripts/serial_capture.py --port COM5 --reset --duration 10 --decode
python <skill>/scripts/decode_backtrace.py
```

## Tests
```powershell
python -m unittest discover -s tests -v
```
Runs without hardware (uses pyserial's `loop://` when pyserial is installed).

## License
MIT
