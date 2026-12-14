# Development Environment Setup

Use when: first session on a machine, `preflight.py` reports FAIL, "pio not found", a board
is not detected, or the first build times out.

## Contents
1. Setup order
2. What the agent may install vs. what the user does
3. Windows
4. Linux
5. macOS
6. Editors and alternatives
7. Common setup errors

---

## 1. Setup order

```powershell
python <SKILL>/scripts/setup_env.py                               # read-only diagnosis
python <SKILL>/scripts/setup_env.py --install [--board esp32dev]  # after the user agrees
```
1. **Diagnose** (`setup_env.py`): Python, pyserial, PlatformIO, host pitfalls, USB drivers,
   connected boards, whether the toolchain is downloaded.
2. **User-space installs** (`--install`, only after the user agrees): pyserial, PlatformIO
   in `<core>/penv`, toolchain prefetch (`pio pkg install`). Tell the user the size first:
   ESP32 ≈ 1–3 GB / 5–20 min, AVR ≈ 100–300 MB.
3. **System steps** — give the user the exact `[FIX]` lines (drivers, groups, udev, PATH).
4. **Verify**: `new_project.py` (or the user's project) → `debug_cycle.py --build-only` →
   with a board: `debug_cycle.py --until "\[READY\]"`.

`<core>` = `%USERPROFILE%\.platformio` / `~/.platformio`, or `PLATFORMIO_CORE_DIR` if set.
The VS Code PlatformIO extension uses the same `<core>/penv`, so the scripts find it.

## 2. Agent vs. user

| Agent may do (with the user's OK) | User does (agent prints the command) |
|---|---|
| `pip install pyserial` / PlatformIO into a venv | USB driver installation |
| `pio pkg install` (toolchains into `<core>`) | Adding PATH / `PLATFORMIO_CORE_DIR` variables |
| Create projects in the workspace | `usermod -aG dialout`, udev rules, `apt remove brltty` |
| | Registry (`LongPathsEnabled`), antivirus exclusions |
| | Moving a project out of OneDrive |

Never run `sudo`, admin PowerShell, registry edits or driver installers on the user's behalf.

## 3. Windows

- **Drivers** (Device Manager → Ports (COM & LPT); without a driver the device shows under
  "Other devices" with a yellow mark):
  - CH340/CH341/CH9102 (most clones, many ESP32 boards): WCH "CH341SER" driver.
  - CP210x (ESP32 DevKit, NodeMCU): Silicon Labs VCP driver.
  - FTDI: FTDI VCP driver (usually automatic via Windows Update).
  - Espressif native USB (VID 303A), Arduino official, RP2040: built-in Windows 10/11 drivers.
- **Device Manager codes** (shown by `list_boards.py` as `DRIVER!`): 28/1 = driver missing;
  10 = wrong driver (classic with counterfeit PL2303/old CH340 driver); 43 or "Device
  Descriptor Request Failed" = cable/port/power — not a driver.
- **Charge-only cables** are the #1 cause of "nothing happens": no new device at all when
  plugged in → different cable.
- **OneDrive/Dropbox folders**: `.pio/` sync slows builds and locks files → keep projects in
  `C:\dev\...` or exclude `.pio`.
- **Long paths**: ESP32 builds can exceed 260 chars → short project path, or the user enables
  `LongPathsEnabled`.
- **Non-ASCII user name** (e.g. `C:\Users\Şükrü`): toolchains fail → user sets
  `PLATFORMIO_CORE_DIR=C:\.platformio` (user environment variable), then `--install` again.
- **Antivirus** can make builds several times slower; an exclusion for `<core>` and the
  project is the user's decision.
- Port busy (`Access is denied`): close Arduino IDE Serial Monitor / other monitors / Cura etc.

## 4. Linux

- Serial permission: `sudo usermod -aG dialout $USER` (Arch: `uucp`), then log out/in.
- PlatformIO udev rules (needed for many boards/probes):
  `curl -fsSL https://raw.githubusercontent.com/platformio/platformio-core/develop/platformio/assets/system/99-platformio-udev.rules | sudo tee /etc/udev/rules.d/99-platformio-udev.rules`
  then `sudo udevadm control --reload-rules && sudo udevadm trigger`.
- **brltty** (Ubuntu) grabs CH340/CH341 adapters: port appears then disappears →
  `sudo apt remove brltty` if no braille display is used.
- Ports: `/dev/ttyUSB*` (USB-UART bridges), `/dev/ttyACM*` (native USB CDC).
- `python3-venv` may be missing on Debian/Ubuntu: `sudo apt install python3-venv`.

## 5. macOS

- Use `/dev/cu.*` ports (not `/dev/tty.*`, which block on open).
- macOS 11+ includes CH34x and CP210x drivers; very old WCH drivers installed earlier can
  conflict — remove them if the port is unstable.
- Xcode Command Line Tools may be required: `xcode-select --install`.

## 6. Editors and alternatives

- **VS Code + PlatformIO IDE extension**: same core and penv; the user can build/upload from
  the GUI and the agent's scripts still work. Don't run both upload paths at the same time.
- **Arduino IDE 2 / arduino-cli**: fine for simple sketches; the skill's capture/decoder tools
  work with them (see SKILL.md "Without PlatformIO"). Prefer PlatformIO for reproducible
  builds (pinned platforms and libraries).
- Corporate proxy: set `HTTPS_PROXY`/`HTTP_PROXY` for the user session before `--install`.

## 7. Common setup errors

| Message | Cause | Fix |
|---|---|---|
| `'pio' is not recognized` | Not on PATH | Scripts find `<core>/penv` anyway; for terminals add `<core>\penv\Scripts` to PATH (user). |
| First build ends with TIMEOUT / `HTTPClientError` | Toolchain download slow/blocked | `setup_env.py --install` prefetch; check proxy/disk. Not a code bug. |
| `Tool Manager: Error ... ioerror` but build OK | Transient download retry | Ignore if exit code 0. |
| `UnicodeDecodeError` / odd path errors | Non-ASCII or spaces in core path | `PLATFORMIO_CORE_DIR=C:\.platformio`. |
| `Permission denied: '/dev/ttyUSB0'` | Not in dialout | §4. |
| Port appears and vanishes (Linux) | brltty | §4. |
| `DRIVER!` code 10 with PL2303 | Counterfeit chip vs. new driver | Use a CH340/CP210x adapter or an older Prolific driver (user). |
| No device appears at all | Charge-only cable, dead port, unpowered board | Other cable/port; check the board's power LED `[ASK USER]`. |
