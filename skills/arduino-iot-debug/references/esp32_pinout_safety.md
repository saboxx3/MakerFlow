# Pinout & Electrical Safety Reference

Check this **before** assigning a GPIO or telling the user how to wire something. When the
exact module/board variant is unknown (e.g. WROOM vs WROVER, S3 N8 vs N8R8), ask or pick pins
that are safe on all variants.

## Contents
- Universal electrical rules
- ESP32 (classic WROOM/WROVER)
- ESP32-S3
- ESP32-C3
- ESP8266 (NodeMCU / Wemos D1 mini)
- Arduino Uno / Nano (ATmega328P)
- Arduino Mega 2560
- Raspberry Pi Pico (RP2040)

## Universal electrical rules
- **Logic levels:** ESP32/ESP8266/RP2040/STM32 are 3.3 V and **not 5 V tolerant** (STM32 has some
  FT pins). Uno/Nano/Mega are 5 V. Mixing needs a level shifter or divider (for 5 V → 3.3 V RX).
- **GPIO current:** drive LEDs through a resistor; never drive motors, relays coils, solenoids or
  servos directly from a pin. Relays/motors need a transistor/MOSFET/driver + **flyback diode**.
  Rough per-pin limits: AVR 20 mA recommended (40 mA abs. max), ESP32 ~20 mA recommended,
  RP2040 default drive 4 mA (configurable to 12 mA).
- **Power:** servos/motors/LED strips get their own supply; **common GND** with the board.
  Don't feed loads from the board's 3V3 pin.
- **Pull-ups:** I2C needs pull-ups on SDA/SCL (modules often include them; 4.7 kΩ typical).
- **Inputs:** floating inputs read random values → `INPUT_PULLUP` or an external resistor.

## ESP32 (classic WROOM / WROVER)
- **Never use:** GPIO 6–11 (internal SPI flash) → crashes/boot loops.
- **WROVER (PSRAM):** GPIO 16 and 17 are used by PSRAM — do not use.
- **Strapping pins** (state at reset matters): GPIO 0 (LOW = download mode), GPIO 2 (must be
  LOW/floating for download), GPIO 5, GPIO 12 (**HIGH at boot selects 1.8 V flash → boot failure**
  on most modules), GPIO 15 (LOW silences boot log). Avoid external pull-ups/loads on these.
- **Input-only (no output, no internal pulls):** GPIO 34, 35, 36 (VP), 39 (VN).
- **ADC2 + Wi-Fi:** ADC2 pins (GPIO 0, 2, 4, 12–15, 25–27) do not work with `analogRead()` while
  Wi-Fi is on. Use ADC1 (GPIO 32–39).
- **UART0:** GPIO 1 (TX) / 3 (RX) = USB serial console; don't attach peripherals.
- **Defaults:** I2C SDA 21 / SCL 22; VSPI SCK 18, MISO 19, MOSI 23, SS 5.
- **Safe general-purpose:** 4, 13, 14, 16*, 17*, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33
  (*not on WROVER). DAC: 25, 26. Touch: 0, 2, 4, 12–15, 27, 32, 33.

## ESP32-S3
- **Native USB:** GPIO 19 (D−), 20 (D+) — leave free when using USB CDC/JTAG.
- **Strapping:** GPIO 0, 3, 45, 46.
- **Flash/PSRAM:** GPIO 26–32 used by SPI flash/PSRAM; on Octal-PSRAM variants (e.g. N8R8,
  N16R8) GPIO 35, 36, 37 are also unavailable.
- **USB serial console:** with the native USB port, add
  `build_flags = -DARDUINO_USB_MODE=1 -DARDUINO_USB_CDC_ON_BOOT=1`.
- ADC2 (GPIO 11–20) conflicts with Wi-Fi; prefer ADC1 (GPIO 1–10).

## ESP32-C3
- **Native USB:** GPIO 18 (D−), 19 (D+).
- **Strapping:** GPIO 2, 8, 9 (9 = BOOT button; LOW at reset = download mode).
- **Flash:** GPIO 12–17 (do not use).
- ADC1 = GPIO 0–4; ADC2 (GPIO 5) unreliable with Wi-Fi.
- Single core RISC-V: crash dumps show `MEPC`/`RA`, not Xtensa `Backtrace:`.

## ESP8266 (NodeMCU / Wemos D1 mini) — labels Dx ≠ GPIO numbers
| Label | GPIO | Notes |
|---|---|---|
| D0 | 16 | No interrupt/PWM/I2C; wire to RST for deep-sleep wake. |
| D1 | 5 | Safe. Default I2C SCL. |
| D2 | 4 | Safe. Default I2C SDA. |
| D3 | 0 | Strapping: must be HIGH at boot (FLASH button). |
| D4 | 2 | Strapping: must be HIGH at boot; onboard LED (active LOW). |
| D5–D7 | 14, 12, 13 | Safe (SPI SCK/MISO/MOSI). |
| D8 | 15 | Strapping: must be LOW at boot (has pull-down). |
| RX/TX | 3 / 1 | Serial console. |
| A0 | ADC | Single ADC. Bare chip 0–1.0 V; NodeMCU/D1 mini boards divide 0–3.3 V. |
- GPIO 6–11: flash, never use. Use `D1`, `D2` constants or GPIO numbers consistently.

## Arduino Uno / Nano (ATmega328P)
- **D0/D1:** USB serial — connecting peripherals breaks upload and `Serial`.
- **SRAM 2 KB:** `F("...")` for strings, no `String` concatenation in loops, keep buffers small.
  Build digest RAM > ~75 % → expect instability.
- **5 V logic**; 3.3 V sensors/ESP modules need level shifting.
- **I2C:** A4 SDA, A5 SCL. **SPI:** D10 SS, D11 MOSI, D12 MISO, D13 SCK (D13 also LED).
- **External interrupts:** D2, D3 only.
- **PWM:** 3, 5, 6, 9, 10, 11. The **Servo** library disables PWM on 9/10; `tone()` interferes
  with PWM on 3/11. Nano A6/A7 are analog input only.

## Arduino Mega 2560
- Serial0 D0/D1 (USB), Serial1 18/19, Serial2 16/17, Serial3 14/15.
- **I2C:** D20 SDA, D21 SCL (not A4/A5). **SPI:** 50 MISO, 51 MOSI, 52 SCK, 53 SS.
- External interrupts: 2, 3, 18, 19, 20, 21. SRAM 8 KB.

## Raspberry Pi Pico (RP2040)
- 3.3 V only. ADC: GP26–GP28 (A0–A2). GP23–25 and GP29 are internal on Pico
  (GP25 = LED on Pico; on Pico W the LED is on the Wi-Fi chip — use `LED_BUILTIN`).
- `Serial` = USB CDC (re-enumerates on reset); `Serial1` = GP0 TX / GP1 RX.
- arduino-pico core default I2C: GP4 SDA / GP5 SCL.
- Stuck/unflashable → `[ASK USER]` hold BOOTSEL while plugging in (appears as USB drive).
