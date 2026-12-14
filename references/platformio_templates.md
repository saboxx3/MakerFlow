# PlatformIO `platformio.ini` Templates

Rules that prevent most "works on my machine" failures:
- **Always set `monitor_speed`** equal to `Serial.begin(...)` (PlatformIO's default is 9600;
  the skill scripts read this value).
- **Pin library versions** in `lib_deps` (`owner/name@^1.2.3`). Unpinned libraries silently
  change between builds.
- One project = one board family per env. With several envs, set `default_envs` or always pass
  `-e <env>` (otherwise `pio run -t upload` builds/uploads **every** env).
- Sources live in `src/` (`main.cpp`). A `.ino` must be renamed to `.cpp` **and** given
  `#include <Arduino.h>` + function prototypes.
- Unknown board id → `pio boards <keyword>`.

## ESP32 — which platform?
| Need | `platform =` | Arduino core |
|---|---|---|
| Stable, most tutorials | `espressif32` (official; pin the version you tested, e.g. `espressif32@^6.9.0`) | 2.0.x |
| Core 3.x APIs, ESP32-C6/H2/P4 | `https://github.com/pioarduino/platform-espressif32/releases/download/stable/platform-espressif32.zip` | 3.x |

Core 3.x breaking changes the agent must respect: LEDC (`ledcAttach`/`ledcWrite(pin, …)`),
timers (`timerBegin(freq)`), some Wi-Fi event names. Check which core the project uses
**before** writing peripheral code.

## ESP32 DevKit (classic)
```ini
[env:esp32dev]
platform = espressif32
board = esp32dev
framework = arduino
monitor_speed = 115200
upload_speed = 921600          ; drop to 115200 if uploads are flaky
build_type = debug             ; better backtraces (-Og); remove for release
build_flags = -DCORE_DEBUG_LEVEL=3   ; 0 none .. 5 verbose core/driver logs
                                     ; ('CORE_DEBUG_LEVEL redefined' warning is harmless)
lib_deps =
    ; bblanchon/ArduinoJson@^7.0.0
; board_build.partitions = huge_app.csv   ; when flash is full (no OTA)
```

## ESP32-S3 (native USB CDC console)
```ini
[env:esp32-s3]
platform = espressif32
board = esp32-s3-devkitc-1
framework = arduino
monitor_speed = 115200
build_type = debug
build_flags =
    -DARDUINO_USB_MODE=1
    -DARDUINO_USB_CDC_ON_BOOT=1
    -DCORE_DEBUG_LEVEL=3
; N8R8 / N16R8 modules with octal PSRAM:
;   board_build.arduino.memory_type = qio_opi
;   and add -DBOARD_HAS_PSRAM to build_flags above
```
If the board is connected through its **USB-UART** port instead (CP210x/CH343), drop the two
USB flags — `Serial` then goes to UART0. (The DevKitC-1 has both connectors; `list_boards.py`
shows which one is plugged in: VID 303A = native USB.)

## ESP32-C3
```ini
[env:esp32-c3]
platform = espressif32
board = esp32-c3-devkitm-1
framework = arduino
monitor_speed = 115200
build_type = debug
; Only if the console is the chip's native USB connector (e.g. C3 SuperMini, no USB-UART chip):
; build_flags =
;     -DARDUINO_USB_MODE=1
;     -DARDUINO_USB_CDC_ON_BOOT=1
```
The official DevKitM-1 has a USB-UART bridge: with the CDC flags set, `Serial` goes to the
unconnected native USB pins and the console is **silent**. Decide by the board's USB VID in
`list_boards.py` (303A = native USB, 10C4/1A86 = bridge).

## ESP8266 (NodeMCU v2 / Wemos D1 mini)
```ini
[env:nodemcuv2]
platform = espressif8266
board = nodemcuv2          ; Wemos D1 mini: d1_mini
framework = arduino
monitor_speed = 115200
upload_speed = 460800
build_flags = -DDEBUG_ESP_PORT=Serial   ; optional core debug output
```

## Arduino Uno / Nano
```ini
[env:uno]
platform = atmelavr
board = uno
framework = arduino
monitor_speed = 115200
; Nano (new bootloader): board = nanoatmega328new
; Nano clones that fail with stk500_getsync: board = nanoatmega328 (old bootloader)
; Pro Mini 3.3 V / 8 MHz: board = pro8MHzatmega328  (wrong F_CPU = garbled serial)
```

## Arduino Mega 2560
```ini
[env:megaatmega2560]
platform = atmelavr
board = megaatmega2560
framework = arduino
monitor_speed = 115200
```

## Arduino Leonardo / Micro (native USB)
```ini
[env:leonardo]
platform = atmelavr
board = leonardo
framework = arduino
monitor_speed = 115200
```
Needs `while (!Serial && millis() < 3000) {}` to see early prints; port re-enumerates on reset.

## Raspberry Pi Pico (RP2040)
```ini
; Earle Philhower arduino-pico core (recommended: richer API, Pico W support)
[env:pico]
platform = https://github.com/maxgerhardt/platform-raspberrypi.git
board = pico               ; Pico W: rpipicow
framework = arduino
board_build.core = earlephilhower
monitor_speed = 115200
```
The plain `platform = raspberrypi` uses the Arduino-mbed core (different APIs, slower builds).

## STM32 (Blue Pill / Nucleo)
```ini
[env:bluepill]
platform = ststm32
board = bluepill_f103c8
framework = arduino
upload_protocol = stlink    ; or serial (BOOT0=1), dfu
monitor_speed = 115200
```
Blue Pill has no USB-serial by default: the console is on a USB-UART adapter (PA9 TX / PA10 RX)
unless `build_flags = -D PIO_FRAMEWORK_ARDUINO_ENABLE_CDC -D USBCON` is used.

## Multi-env project
```ini
[platformio]
default_envs = esp32dev

[env]                       ; shared by all envs
framework = arduino
monitor_speed = 115200
lib_deps = bblanchon/ArduinoJson@^7.0.0

[env:esp32dev]
platform = espressif32
board = esp32dev

[env:uno]
platform = atmelavr
board = uno
```
