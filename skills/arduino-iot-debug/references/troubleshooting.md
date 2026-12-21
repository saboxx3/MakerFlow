# Symptom → Cause → Next Step

Read the section that matches the **first** fault in the capture summary. Fix one cause at a
time and re-run the cycle. `[ASK USER]` = the agent cannot observe this; ask a concrete question.

## Contents
1. Build errors
2. Upload errors
3. No / garbled serial output
4. Crashes and resets (ESP32 / ESP8266 / AVR)
5. Peripherals: I2C, SPI, sensors, Wi-Fi
6. Power problems
7. ESP32 reset-reason table, ESP8266 exception table

---

## 1. Build errors

| Symptom | Likely cause | Next step |
|---|---|---|
| `fatal error: X.h: No such file` | Library not in `lib_deps` | Add with pinned version (`owner/name@^x.y.z`); find with `pio pkg search "X"`. Don't vendor random copies. |
| `'foo' was not declared in this scope` in a `.cpp` | Converted `.ino` lacks prototypes / missing include | Add prototypes above first use, add the `#include`. |
| `undefined reference to 'foo'` | Declared not defined; library not linked; C/C++ name mangling | Implement it, add lib, or `extern "C"` for C headers. |
| `multiple definition of 'x'` | Variable defined in a header | `extern` in header, define once in a `.cpp`. |
| `ledcSetup was not declared` (ESP32) | Arduino-ESP32 **3.x** API | `ledcAttach(pin, freq, bits)` + `ledcWrite(pin, duty)`. |
| `ledcAttach was not declared` (ESP32) | You are on core **2.x** (official `espressif32`) | Use 2.x API or switch to pioarduino platform. |
| `region ... overflowed` / `Sketch too big` | Out of flash/RAM | `F()`/`PROGMEM`, smaller buffers, fewer libs; ESP32: `board_build.partitions = huge_app.csv`. |
| Errors deep inside a library | Library version incompatible with core | Pin an older/newer library version; check its changelog. |

Rule: fix the **first** error only, rebuild; later errors are often consequences.

## 2. Upload errors

| Symptom | Cause | Next step |
|---|---|---|
| `Failed to connect to ESP32: No serial data received` / `Wrong boot mode` | Auto-reset circuit not entering download mode | `[ASK USER]` hold BOOT, tap EN, release BOOT at "Connecting…". Check GPIO0/2/12 aren't pulled by wiring. `upload_speed = 115200`. |
| `could not open port` / `Access is denied` / `Resource busy` | Port held by another program | Close Arduino IDE Serial Monitor / other monitors / other capture. Never run two captures at once. |
| `stk500_getsync(): not in sync` / `programmer is not responding` | AVR bootloader mismatch or wrong port | Nano clone: `board = nanoatmega328` (old bootloader). Disconnect anything on D0/D1. Verify port. |
| `The chip stopped responding` / `MD5 ... does not match` | Unstable USB link or power | Shorter data cable, powered hub, lower `upload_speed`. |
| Upload OK but board no longer appears (RP2040 / native USB) | Firmware crashed before USB CDC started, or Serial not initialised | `[ASK USER]` hold BOOTSEL (RP2040) / double-tap RESET (SAMD/32U4) and re-upload a minimal sketch. |
| `No ST-LINK detected` / `No DFU capable USB device` | Probe/DFU driver or wiring | Check `upload_protocol`, SWD wiring, Zadig/WinUSB driver on Windows. |

Upload errors are **never** fixed by editing firmware logic.

## 3. No output / garbled output

| Symptom | Cause | Next step |
|---|---|---|
| Garbage characters throughout | Baud mismatch | Compare `Serial.begin(...)` with `monitor_speed`. Pro Mini 8 MHz built as 16 MHz = 2× baud error → fix `board`. |
| One garbage line at boot only (ESP8266) | ROM prints at 74880 | Normal. Ignore. |
| Nothing at all, ESP32-S3/C3/C6 via native USB port | USB CDC not enabled | `build_flags = -DARDUINO_USB_CDC_ON_BOOT=1` (and `-DARDUINO_USB_MODE=1`). |
| Nothing at all, Leonardo/Micro/RP2040/SAMD | Boot messages printed before host opened port | Add `while (!Serial && millis() < 3000) {}` after `Serial.begin`. |
| Nothing, classic board | Wrong port; board in bootloader; crash before `Serial.begin` | `list_boards.py`; capture with `--reset`; put `Serial.begin` + `[BOOT]` print first in `setup()`. |
| `waiting for download` / `boot:0x3 (DOWNLOAD_BOOT...)` | GPIO0 held LOW at reset | `[ASK USER]` release BOOT; check strapping-pin wiring. |
| Output stops mid-way, no crash text | Hard hang (I2C wait, infinite loop, ISR deadlock) or AVR stack collision | Add numbered checkpoints `[CP1]…`; last checkpoint seen = hang location. Enable watchdog to convert hang into a visible reset. |

## 4. Crashes and resets

**ESP32 (`Guru Meditation Error`)** — always decode first (`decode_backtrace.py` or `--decode`).

| Panic type | Typical cause |
|---|---|
| `LoadProhibited` / `StoreProhibited`, `EXCVADDR: 0x00000000`–`0x00000fff` | NULL pointer: object not created, `begin()` failed and result ignored, array index from bad data. |
| `LoadProhibited` with random EXCVADDR | Dangling pointer, use-after-free, buffer overrun corrupting a pointer. |
| `InstrFetchProhibited` | Calling through a corrupt function pointer / smashed stack return address. |
| `IllegalInstruction` | Corrupt function pointer; ISR not marked `IRAM_ATTR` while flash cache disabled. |
| `Cache disabled but cached memory region accessed` | ISR or its callees/constants in flash: add `IRAM_ATTR`, `DRAM_ATTR`. |
| `Stack canary watchpoint triggered (taskname)` | Task stack too small: big local arrays, `String` building, recursion. Move to static or increase stack. |
| `Task watchdog got triggered` | `loop()` or a task never yields: `while(...)` busy waits, long blocking network/I2C calls. |
| `Interrupt wdt timeout` | ISR too long, `Serial.print`/`delay` in an ISR, spinlock deadlock. |
| `abort() was called` + `assert failed` | Read the line above: it names the failing check (e.g. mutex from ISR, double free). |
| `CORRUPT HEAP` | Buffer overrun on heap memory, double free. Check `memcpy`/`strcpy` lengths. |

**Boot loop** (several `rst:` lines in one capture): read each reset reason (table §7). The
lines just before each reboot are the evidence. Brownout reasons → §6, not code.

**ESP8266**: `Exception (N)` — table §7. `Soft WDT reset` = `loop()` blocked > ~3 s without
`yield()`/`delay()`. `rst cause:4` = hardware WDT (blocked > ~8 s or ISR stuck).

**AVR (Uno/Nano/Mega)**: no crash text. Symptoms of trouble are silent resets (repeated `[BOOT]`),
garbage variables, or hangs. Causes: RAM exhaustion (check `RAM:` % in build digest, print free
RAM — see `firmware_debug_patterns.md`), `String` fragmentation, array out of bounds, brownout
from motors/relays, interrupt-shared variables missing `volatile`.

## 5. Peripherals

| Symptom | Next step |
|---|---|
| I2C device not found | Run the I2C scanner (`firmware_debug_patterns.md`). Nothing found → wiring/pull-ups/power `[ASK USER]`. Found at other address → fix address (0x3C vs 0x3D, 0x76 vs 0x77). |
| I2C works then hangs | Long wires, missing pull-ups, slave holding SDA low; set `Wire.setTimeOut()`; on ESP32 use correct pins in `Wire.begin(SDA, SCL)`. |
| Sensor reads NaN / 0 / 85.0 (DS18B20) / -127 | NaN DHT: timing/pull-up (10k) or read too often (<2 s). DS18B20 85 = no conversion done; -127 = not connected / missing 4.7k pull-up. |
| `analogRead` always 0 or 4095 on ESP32 with Wi-Fi | Using an ADC2 pin. Move to ADC1 (GPIO32–39). |
| SPI device not responding | CS pin wrong/never driven HIGH when idle, SPI mode/speed, shared bus without proper CS. |
| Wi-Fi never connects | 2.4 GHz only, SSID/password, `WiFi.mode(WIFI_STA)`, print `WiFi.status()` and disconnect reason; check RSSI. |
| Wi-Fi connects, then device resets | Brownout during TX bursts → §6. |
| MQTT/HTTP disconnects | Call `client.loop()` often; don't block in loop; reconnect with backoff; check keep-alive. |

## 6. Power problems (most under-diagnosed category)

Evidence: `Brownout detector was triggered`, `RTCWDT_BROWN_OUT_RESET`, resets exactly when a
motor/relay/servo/Wi-Fi starts, works on one USB port but not another.

`[ASK USER]`, concretely:
- What powers the board and the load (USB port / power bank / adapter, voltage, current rating)?
- Are motors/servos/relays powered from the board's 5V/3V3 pin? (They must not be.)
- Is there a common GND between the external supply and the board?
- Is there a capacitor (≥100–470 µF) near the load / ESP32 3V3?

Fixes: separate supply for loads with common ground, bulk capacitor, flyback diode on relays /
motors, short thick USB cable. Disabling the brownout detector hides the problem — only do it
if the user explicitly accepts the risk.

## 7. Tables

**ESP32 reset reasons** (`rst:0x.. (NAME)` on boot):

| Name contains | Meaning |
|---|---|
| `POWERON` | Normal power-up. |
| `SW_CPU_RESET` / `SW_RESET` / `RTC_SW_*` | `ESP.restart()` / `esp_restart()` **or reboot after a panic** — look for the panic before it. |
| `TG0WDT` / `TG1WDT` / `RTCWDT` / `*WDT*` | Watchdog: something blocked the CPU. |
| `BROWN_OUT` | Supply voltage drop → §6. |
| `DEEPSLEEP` | Wake from deep sleep (expected if used). |
| `USB_UART_CHIP_RESET` / `USB_*` | Reset via USB (normal after upload / `--reset`). |
| `DOWNLOAD` in the `boot:` field (e.g. `boot:0x3 (DOWNLOAD_BOOT…)`) | Booted into ROM download mode → GPIO0 low at reset. Normal is `SPI_FAST_FLASH_BOOT`. |

**ESP8266 `rst cause`**: 1 power-on · 2 external reset / deep-sleep wake · 4 hardware watchdog.
`boot mode:(1,x)` = UART download mode (GPIO0 low); `(3,x)` = normal flash boot.

**ESP8266 `Exception (N)`**: 0 IllegalInstruction (ISR without `IRAM_ATTR`) · 2 InstructionFetchError ·
3 LoadStoreError · 6 IntegerDivideByZero · 9 LoadStoreAlignment (unaligned/packed access) ·
28 LoadProhibited (NULL read) · 29 StoreProhibited (NULL write).
