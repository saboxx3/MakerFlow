"""
Boards and parts known to check_parts.py.

Numbers are typical values for the common hobby module (not the bare chip) and are meant
for go/no-go decisions, not for final power-supply design. When a part is not listed, or the
user has a different module variant, describe it inline in the BOM (see SKILL.md) instead of
editing this file.

Pin names are canonical strings: "GPIO21" (ESP), "D2"/"A0" (AVR), "GP26" (RP2040).
"""

from __future__ import annotations


def gpio(prefix: str, *items) -> list[str]:
    """gpio("GPIO", 4, (12, 15)) -> ["GPIO4", "GPIO12", ..., "GPIO15"]"""
    out = []
    for it in items:
        if isinstance(it, tuple):
            out += [f"{prefix}{n}" for n in range(it[0], it[1] + 1)]
        else:
            out.append(f"{prefix}{it}")
    return out


# ---------------------------------------------------------------------------
# Boards
# ---------------------------------------------------------------------------
# rails: max mA you may draw from the board's own pins for that rail (incl. the MCU itself
# for the rail it runs on). "5V" on USB-powered boards is USB passthrough: the source limits it.
# mcu_ma / mcu_peak_ma: the board itself (MCU + USB-UART + LEDs), peak with radio TX.
# order_*: preferred pins for auto-assignment, safest first.

BOARDS: dict[str, dict] = {
    "esp32dev": {
        "name": "ESP32-WROOM-32 DevKit (30/38-pin)",
        "aliases": ["esp32", "esp32-devkit", "nodemcu-32s", "esp32doit-devkit-v1"],
        "platform": "esp32", "pin_prefix": "GPIO",
        "logic_v": 3.3, "max_in_v": 3.6,
        "rails": {"3V3": 600, "5V": None},
        "mcu_ma": 80, "mcu_peak_ma": 350,
        "radio": ["wifi", "ble", "bt_classic"],
        "pins": gpio("GPIO", (0, 5), (12, 19), (21, 23), (25, 27), (32, 36), 39),
        "forbidden": {p: "internal SPI flash" for p in gpio("GPIO", (6, 11))},
        "console": {"GPIO1": "UART0 TX (USB serial)", "GPIO3": "UART0 RX (USB serial)"},
        "strapping": {
            "GPIO0": "LOW at reset = download mode", "GPIO2": "must be LOW/floating to flash",
            "GPIO5": "strapping (SDIO timing)",
            "GPIO12": "HIGH at reset selects 1.8 V flash -> boot failure",
            "GPIO15": "LOW at reset silences boot log",
        },
        "input_only": gpio("GPIO", 34, 35, 36, 39),
        "adc": gpio("GPIO", (32, 36), 39) + gpio("GPIO", 0, 2, 4, (12, 15), (25, 27)),
        "adc_wifi_blocked": gpio("GPIO", 0, 2, 4, (12, 15), (25, 27)),
        "pwm": "all_output", "interrupt": "all",
        "i2c": {"SDA": "GPIO21", "SCL": "GPIO22"}, "i2c_buses": 2,
        "spi": {"SCK": "GPIO18", "MISO": "GPIO19", "MOSI": "GPIO23", "CS": "GPIO5"},
        "uarts_free": 2, "uart_pins": [{"RX": "GPIO16", "TX": "GPIO17"},
                                       {"RX": "GPIO32", "TX": "GPIO33"}],
        "variant_notes": ["WROVER/PSRAM modules: GPIO16 and GPIO17 are taken by PSRAM."],
        "order_out": gpio("GPIO", 25, 26, 27, 13, 14, 4, 16, 17, 18, 19, 23, 32, 33),
        "order_in": gpio("GPIO", 34, 35, 36, 39, 32, 33, 25, 26, 27, 13, 14, 4, 16, 17),
        "ram_kb": 320, "sleep_ma": 10,
    },
    "esp32-s3-devkitc-1": {
        "name": "ESP32-S3-DevKitC-1",
        "aliases": ["esp32s3", "esp32-s3"],
        "platform": "esp32", "pin_prefix": "GPIO",
        "logic_v": 3.3, "max_in_v": 3.6,
        "rails": {"3V3": 600, "5V": None},
        "mcu_ma": 90, "mcu_peak_ma": 350,
        "radio": ["wifi", "ble"],
        "pins": gpio("GPIO", (0, 21), (35, 48)),
        "forbidden": {p: "SPI flash/PSRAM" for p in gpio("GPIO", (26, 32))},
        "console": {"GPIO43": "UART0 TX", "GPIO44": "UART0 RX",
                    "GPIO19": "native USB D-", "GPIO20": "native USB D+"},
        "strapping": {"GPIO0": "boot mode", "GPIO3": "JTAG source", "GPIO45": "flash voltage",
                      "GPIO46": "boot mode / ROM log"},
        "input_only": [],
        "adc": gpio("GPIO", (1, 20)),
        "adc_wifi_blocked": gpio("GPIO", (11, 20)),
        "pwm": "all_output", "interrupt": "all",
        "i2c": {"SDA": "GPIO8", "SCL": "GPIO9"}, "i2c_buses": 2,
        "spi": {"SCK": "GPIO12", "MISO": "GPIO13", "MOSI": "GPIO11", "CS": "GPIO10"},
        "uarts_free": 2, "uart_pins": {"RX": "GPIO18", "TX": "GPIO17"},
        "variant_notes": ["Octal-PSRAM variants (N8R8, N16R8): GPIO35-37 are also unavailable."],
        "order_out": gpio("GPIO", 4, 5, 6, 7, 15, 16, 17, 18, 21, 38, 39, 40, 41, 42, 47, 48),
        "order_in": gpio("GPIO", 1, 2, 4, 5, 6, 7, 15, 16, 21, 38, 39, 40, 41, 42),
        "ram_kb": 512, "sleep_ma": 10,
    },
    "esp32-c3-devkitm-1": {
        "name": "ESP32-C3 DevKitM-1 / C3 SuperMini",
        "aliases": ["esp32c3", "esp32-c3", "c3-supermini", "seeed_xiao_esp32c3"],
        "platform": "esp32", "pin_prefix": "GPIO",
        "logic_v": 3.3, "max_in_v": 3.6,
        "rails": {"3V3": 500, "5V": None},
        "mcu_ma": 60, "mcu_peak_ma": 350,
        "radio": ["wifi", "ble"],
        "pins": gpio("GPIO", (0, 21)),
        "forbidden": {p: "SPI flash" for p in gpio("GPIO", (12, 17))},
        "console": {"GPIO18": "native USB D-", "GPIO19": "native USB D+",
                    "GPIO20": "UART0 RX", "GPIO21": "UART0 TX"},
        "strapping": {"GPIO2": "boot strap (keep floating/HIGH)",
                      "GPIO8": "must be HIGH to flash; onboard LED on some boards",
                      "GPIO9": "BOOT button; LOW at reset = download mode"},
        "input_only": [],
        "adc": gpio("GPIO", (0, 5)),
        "adc_wifi_blocked": ["GPIO5"],
        "pwm": "all_output", "interrupt": "all",
        "i2c": {"SDA": "GPIO8", "SCL": "GPIO9"}, "i2c_buses": 1,
        "spi": {"SCK": "GPIO4", "MISO": "GPIO5", "MOSI": "GPIO6", "CS": "GPIO7"},
        "uarts_free": 1, "uart_pins": {"RX": "GPIO20", "TX": "GPIO21"},
        "variant_notes": ["Default I2C (GPIO8/9) sits on strapping pins; I2C pull-ups keep them "
                          "HIGH, which is the safe state, but don't pull them LOW at boot."],
        "order_out": gpio("GPIO", 10, 3, 4, 5, 6, 7, 1, 0),
        "order_in": gpio("GPIO", 0, 1, 3, 4, 10, 5, 6, 7),
        "ram_kb": 400, "sleep_ma": 8,
    },
    "d1_mini": {
        "name": "ESP8266 Wemos D1 mini / NodeMCU",
        "aliases": ["esp8266", "nodemcuv2", "nodemcu", "wemos-d1-mini"],
        "platform": "esp8266", "pin_prefix": "GPIO",
        "logic_v": 3.3, "max_in_v": 3.6,
        "rails": {"3V3": 500, "5V": None},
        "mcu_ma": 80, "mcu_peak_ma": 220,
        "radio": ["wifi"],
        "pins": gpio("GPIO", 0, 2, 4, 5, (12, 16)) + ["A0"],
        "label_map": {"D0": "GPIO16", "D1": "GPIO5", "D2": "GPIO4", "D3": "GPIO0", "D4": "GPIO2",
                      "D5": "GPIO14", "D6": "GPIO12", "D7": "GPIO13", "D8": "GPIO15",
                      "RX": "GPIO3", "TX": "GPIO1"},
        "forbidden": {p: "internal SPI flash" for p in gpio("GPIO", (6, 11))},
        "console": {"GPIO1": "UART TX (USB serial)", "GPIO3": "UART RX (USB serial)"},
        "strapping": {"GPIO0": "D3: must be HIGH at boot", "GPIO2": "D4: must be HIGH at boot",
                      "GPIO15": "D8: must be LOW at boot"},
        "input_only": ["A0"],
        "no_pwm_irq": ["GPIO16"],
        "adc": ["A0"], "adc_wifi_blocked": [],
        "pwm": "all_output", "interrupt": "all",
        "i2c": {"SDA": "GPIO4", "SCL": "GPIO5"}, "i2c_buses": 1,
        "spi": {"SCK": "GPIO14", "MISO": "GPIO12", "MOSI": "GPIO13", "CS": "GPIO15"},
        "uarts_free": 0, "uart_pins": {"RX": "GPIO14", "TX": "GPIO12"},
        "variant_notes": ["Only one ADC input (A0). Board labels D1.. are not GPIO numbers."],
        "order_out": gpio("GPIO", 14, 12, 13, 16, 5, 4),
        "order_in": gpio("GPIO", 14, 12, 13, 5, 4, 16),
        "ram_kb": 80, "sleep_ma": 1,
    },
    "uno": {
        "name": "Arduino Uno R3 (ATmega328P)",
        "aliases": ["arduino-uno", "uno-r3"],
        "platform": "avr", "pin_prefix": "D",
        "logic_v": 5.0, "max_in_v": 5.5,
        "rails": {"3V3": 50, "5V": None},
        "mcu_ma": 50, "mcu_peak_ma": 60,
        "radio": [],
        "pins": [f"D{n}" for n in range(14)] + [f"A{n}" for n in range(6)],
        "forbidden": {},
        "console": {"D0": "USB serial RX", "D1": "USB serial TX"},
        "strapping": {},
        "input_only": [],
        "adc": [f"A{n}" for n in range(6)], "adc_wifi_blocked": [],
        "pwm": ["D3", "D5", "D6", "D9", "D10", "D11"], "interrupt": ["D2", "D3"],
        "i2c": {"SDA": "A4", "SCL": "A5"}, "i2c_buses": 1,
        "spi": {"SCK": "D13", "MISO": "D12", "MOSI": "D11", "CS": "D10"},
        "uarts_free": 0, "uart_pins": {"RX": "D8", "TX": "D9"},
        "variant_notes": ["Servo library disables PWM on D9/D10. tone() disturbs PWM on D3/D11."],
        "order_out": ["D4", "D7", "D8", "D12", "D13", "A0", "A1", "A2", "A3", "D5", "D6", "D9",
                      "D10", "D11", "D3", "D2"],
        "order_in": ["D4", "D7", "D8", "D12", "A0", "A1", "A2", "A3", "D2", "D3"],
        "ram_kb": 2, "sleep_ma": 30,
    },
    "nanoatmega328": {
        "name": "Arduino Nano (ATmega328P, incl. CH340 clones)",
        "aliases": ["nano", "arduino-nano", "nanoatmega328new"],
        "inherit": "uno",
        "pins": [f"D{n}" for n in range(14)] + [f"A{n}" for n in range(8)],
        "input_only": ["A6", "A7"],
        "adc": [f"A{n}" for n in range(8)],
        "variant_notes": ["A6/A7 are analog-input only. Servo disables PWM on D9/D10."],
        "sleep_ma": 15,
    },
    "megaatmega2560": {
        "name": "Arduino Mega 2560",
        "aliases": ["mega", "mega2560", "arduino-mega"],
        "inherit": "uno",
        "pins": [f"D{n}" for n in range(54)] + [f"A{n}" for n in range(16)],
        "adc": [f"A{n}" for n in range(16)],
        "pwm": [f"D{n}" for n in range(2, 14)] + ["D44", "D45", "D46"],
        "interrupt": ["D2", "D3", "D18", "D19", "D20", "D21"],
        "i2c": {"SDA": "D20", "SCL": "D21"},
        "spi": {"SCK": "D52", "MISO": "D50", "MOSI": "D51", "CS": "D53"},
        "uarts_free": 3, "uart_pins": [{"RX": "D19", "TX": "D18"}, {"RX": "D17", "TX": "D16"},
                                       {"RX": "D15", "TX": "D14"}],
        "variant_notes": ["I2C is D20/D21, not A4/A5. Servo disables PWM on D11/D12."],
        "order_out": [f"D{n}" for n in (22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35,
                                         36, 37, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)],
        "order_in": [f"D{n}" for n in range(22, 50)] + ["D2", "D3"],
        "ram_kb": 8, "mcu_ma": 80,
    },
    "pico": {
        "name": "Raspberry Pi Pico (RP2040)",
        "aliases": ["rpipico", "rp2040", "raspberry-pi-pico"],
        "platform": "rp2040", "pin_prefix": "GP",
        "logic_v": 3.3, "max_in_v": 3.6,
        "rails": {"3V3": 300, "5V": None},
        "mcu_ma": 25, "mcu_peak_ma": 50,
        "radio": [],
        "pins": gpio("GP", (0, 22), (26, 28)),
        "forbidden": {},
        "console": {},
        "strapping": {},
        "input_only": [],
        "adc": gpio("GP", 26, 27, 28), "adc_wifi_blocked": [],
        "pwm": "all_output", "interrupt": "all",
        "i2c": {"SDA": "GP4", "SCL": "GP5"}, "i2c_buses": 2,
        "spi": {"SCK": "GP18", "MISO": "GP16", "MOSI": "GP19", "CS": "GP17"},
        "uarts_free": 2, "uart_pins": [{"RX": "GP1", "TX": "GP0"}, {"RX": "GP9", "TX": "GP8"}],
        "variant_notes": ["Serial is USB CDC, so GP0/GP1 (Serial1) are free for parts."],
        "order_out": gpio("GP", 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 20, 21, 22),
        "order_in": gpio("GP", 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 20, 21, 22),
        "ram_kb": 264, "sleep_ma": 2,
    },
    "rpipicow": {
        "name": "Raspberry Pi Pico W (RP2040 + CYW43439)",
        "aliases": ["picow", "pico-w"],
        "inherit": "pico",
        "mcu_ma": 50, "mcu_peak_ma": 200,
        "radio": ["wifi", "ble"],
        "variant_notes": ["Onboard LED is on the Wi-Fi chip: use LED_BUILTIN, not GP25."],
    },
}


def _resolve_inherit():
    for key, b in BOARDS.items():
        if "inherit" in b:
            base = dict(BOARDS[b["inherit"]])
            base.update({k: v for k, v in b.items() if k != "inherit"})
            BOARDS[key] = base


_resolve_inherit()


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------
# supply_v: [min, max] for the MODULE's VCC pin.
# io: "supply"  -> logic HIGH equals the rail the module is powered from (most breakouts)
#     number    -> fixed logic level (module has its own regulator/pull-ups to that voltage)
# out_v:   highest voltage the part drives/pulls onto an MCU pin (default = io level)
# in_max_v: highest voltage the part's inputs tolerate (default = io level, 5.5 if io >= 5)
# vih_v:   minimum HIGH the part needs on its inputs (None = any 3.3 V/5 V logic works)
# signals: name -> kind (i2c_sda, i2c_scl, spi_sck, spi_mosi, spi_miso, spi_cs, uart_tx (part TX
#          -> MCU RX), uart_rx, digital_in (MCU reads), digital_out (MCU drives), pwm_out,
#          interrupt_in, analog_in, onewire)
# current_ma / peak_ma: per unit (per LED, per channel, per servo). units=True -> BOM "units".
# external: None | "recommended" | "required"  (own supply instead of the board's pins)
# libs: platform -> "owner/name" for PlatformIO lib_deps; "builtin" = ships with the core.
# provides: what the part measures/does, for part-selection searches.

PARTS: dict[str, dict] = {
    # ---- environment sensors -------------------------------------------------
    "bme280": {
        "name": "BME280 module (purple GY-BME280, 3.3 V)",
        "provides": ["temperature", "humidity", "pressure"],
        "supply_v": [3.0, 3.6], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x76", "options": ["0x76", "0x77"], "how": "SDO to VCC -> 0x77"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/Adafruit BME280 Library"},
        "traps": ["Many 'BME280' listings ship a BMP280 (no humidity): chip id 0x60 = BME, "
                  "0x58 = BMP.", "5 V-ready variants exist (with regulator); this entry is the "
                  "3.3 V-only board."],
        "alternatives": [{"part": "sht31", "why": "5 V tolerant module, better humidity"},
                         {"part": "aht20", "why": "cheaper, temperature + humidity only"}],
    },
    "bmp280": {
        "name": "BMP280 module (3.3 V)",
        "provides": ["temperature", "pressure"],
        "supply_v": [3.0, 3.6], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x76", "options": ["0x76", "0x77"], "how": "SDO to VCC -> 0x77"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/Adafruit BMP280 Library"},
        "traps": ["No humidity sensor. If humidity is needed choose BME280/SHT31/AHT20."],
        "alternatives": [{"part": "bme280", "why": "adds humidity"}],
    },
    "aht20": {
        "name": "AHT20 module", "provides": ["temperature", "humidity"],
        "supply_v": [2.2, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x38", "options": ["0x38"]},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/Adafruit AHTX0"},
        "traps": ["Fixed address 0x38: two AHT20s need two buses or a TCA9548A."],
        "alternatives": [{"part": "sht31", "why": "selectable address, higher accuracy"}],
    },
    "sht31": {
        "name": "SHT31-D module", "provides": ["temperature", "humidity"],
        "supply_v": [2.4, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x44", "options": ["0x44", "0x45"], "how": "ADR to VCC -> 0x45"},
        "current_ma": 1, "peak_ma": 2,
        "libs": {"*": "adafruit/Adafruit SHT31 Library"},
        "alternatives": [],
    },
    "dht11": {
        "name": "DHT11 (blue)", "provides": ["temperature", "humidity"],
        "supply_v": [3.3, 5.5], "io": "supply",
        "signals": {"DATA": "digital_in"},
        "current_ma": 1, "peak_ma": 3,
        "libs": {"*": "adafruit/DHT sensor library"},
        "avoid": "±2 °C, 20-80 %RH, whole numbers only, blocking 1-wire timing",
        "traps": ["Read at most every 1-2 s; NaN = timing or missing pull-up."],
        "alternatives": [{"part": "aht20", "why": "I2C, accurate, non-blocking, same price"},
                         {"part": "sht31", "why": "most accurate, address selectable"},
                         {"part": "dht22", "why": "drop-in if the code already uses DHT"}],
    },
    "dht22": {
        "name": "DHT22 / AM2302", "provides": ["temperature", "humidity"],
        "supply_v": [3.3, 6.0], "io": "supply",
        "signals": {"DATA": "digital_in"},
        "current_ma": 1, "peak_ma": 2,
        "libs": {"*": "adafruit/DHT sensor library"},
        "traps": ["Minimum 2 s between reads; blocking read (~5 ms) with interrupts off.",
                  "Bare sensor needs 10 kΩ pull-up on DATA; modules include it."],
        "alternatives": [{"part": "sht31", "why": "I2C, faster, non-blocking"}],
    },
    "ds18b20": {
        "name": "DS18B20 (TO-92 or waterproof probe)", "provides": ["temperature"],
        "supply_v": [3.0, 5.5], "io": "supply",
        "signals": {"DQ": "onewire"},
        "current_ma": 1, "peak_ma": 2,
        "libs": {"*": "milesburton/DallasTemperature"},
        "extra_libs": ["paulstoffregen/OneWire"],
        "traps": ["4.7 kΩ pull-up DQ->VCC required. 85.0 = no conversion yet, -127 = not "
                  "connected.", "Many cheap probes are clones: check accuracy at 0 °C."],
        "alternatives": [],
    },
    "lm35": {
        "name": "LM35 analog temperature sensor", "provides": ["temperature"],
        "supply_v": [4.0, 30.0], "io": "supply", "out_v": 1.5,
        "signals": {"VOUT": "analog_in"},
        "current_ma": 0.1, "peak_ma": 0.1,
        "libs": {"*": "builtin"},
        "avoid": "needs ≥ 4 V supply and can't read below 0 °C without a negative rail; "
                 "ESP ADCs are noisy and nonlinear at 10 mV/°C",
        "alternatives": [{"part": "ds18b20", "why": "digital, 3.3 V, waterproof probe exists"},
                         {"part": "sht31", "why": "I2C, adds humidity"}],
    },
    "bh1750": {
        "name": "BH1750 light sensor (GY-302)", "provides": ["light"],
        "supply_v": [3.0, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x23", "options": ["0x23", "0x5C"], "how": "ADDR to VCC -> 0x5C"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "claws/BH1750"},
        "alternatives": [],
    },
    "mq2": {
        "name": "MQ-2 gas/smoke module", "provides": ["gas", "smoke"],
        "supply_v": [4.8, 5.2], "io": "supply",
        "signals": {"AOUT": "analog_in"},
        "current_ma": 160, "peak_ma": 180,
        "libs": {"*": "builtin"},
        "traps": ["Heater needs 24-48 h burn-in and ~1 min warm-up each power-on.",
                  "Analog output is uncalibrated: good for thresholds, not for ppm.",
                  "Heater current (~160 mA) kills battery projects."],
        "alternatives": [],
    },
    "soil_capacitive": {
        "name": "Capacitive soil moisture sensor v1.2", "provides": ["soil_moisture"],
        "supply_v": [3.3, 5.5], "io": 3.3, "out_v": 3.0,
        "signals": {"AOUT": "analog_in"},
        "current_ma": 5, "peak_ma": 5,
        "libs": {"*": "builtin"},
        "traps": ["Calibrate dry/wet raw values per sensor.", "Some batches have a wrong "
                  "regulator or missing resistor: output barely changes; test before mounting."],
        "alternatives": [],
    },
    "soil_resistive": {
        "name": "Resistive soil moisture probe (YL-69 / FC-28)", "provides": ["soil_moisture"],
        "supply_v": [3.3, 5.5], "io": "supply",
        "signals": {"AOUT": "analog_in"},
        "current_ma": 10, "peak_ma": 35,
        "libs": {"*": "builtin"},
        "avoid": "probes corrode within weeks when powered continuously",
        "alternatives": [{"part": "soil_capacitive", "why": "no exposed metal, lasts"}],
    },
    # ---- motion / distance -----------------------------------------------------
    "hc_sr04": {
        "name": "HC-SR04 ultrasonic (5 V)", "provides": ["distance"],
        "supply_v": [4.5, 5.5], "io": "supply",
        "signals": {"TRIG": "digital_out", "ECHO": "digital_in"},
        "current_ma": 15, "peak_ma": 15,
        "libs": {"*": "builtin"},
        "traps": ["ECHO outputs 5 V: on 3.3 V boards use a divider (1 kΩ / 2 kΩ) or HC-SR04P.",
                  "pulseIn() blocks up to its timeout; always pass a timeout (~30 ms)."],
        "alternatives": [{"part": "hc_sr04p", "why": "runs at 3.3 V, no divider needed"},
                         {"part": "vl53l0x", "why": "I2C laser ToF, small, 3.3 V"}],
    },
    "hc_sr04p": {
        "name": "HC-SR04P / RCWL-1601 ultrasonic (3-5.5 V)", "provides": ["distance"],
        "supply_v": [3.0, 5.5], "io": "supply",
        "signals": {"TRIG": "digital_out", "ECHO": "digital_in"},
        "current_ma": 5, "peak_ma": 10,
        "libs": {"*": "builtin"},
        "alternatives": [],
    },
    "vl53l0x": {
        "name": "VL53L0X ToF distance module (GY-VL53L0XV2)", "provides": ["distance"],
        "supply_v": [2.6, 5.5], "io": 2.8,
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x29", "options": ["0x29"],
                "how": "address changeable in software only (XSHUT per sensor at boot)"},
        "current_ma": 19, "peak_ma": 40,
        "libs": {"*": "pololu/VL53L0X"},
        "traps": ["Range ~1.2 m indoors; worse in sunlight.",
                  "Several sensors: hold others in reset via XSHUT and reassign addresses."],
        "alternatives": [],
    },
    "pir_hc_sr501": {
        "name": "HC-SR501 PIR motion", "provides": ["motion"],
        "supply_v": [4.5, 20.0], "io": 3.3,
        "signals": {"OUT": "digital_in"},
        "current_ma": 0.1, "peak_ma": 0.1,
        "libs": {"*": "builtin"},
        "traps": ["~1 min settle after power-on; jumper H = retrigger.",
                  "Needs ≥ 4.5 V supply: on 3.3 V boards feed it from 5V/VIN."],
        "alternatives": [{"part": "pir_am312", "why": "runs from 3.3 V, tiny"}],
    },
    "pir_am312": {
        "name": "AM312 mini PIR", "provides": ["motion"],
        "supply_v": [2.7, 12.0], "io": 3.0,
        "signals": {"OUT": "digital_in"},
        "current_ma": 0.02, "peak_ma": 0.02,
        "libs": {"*": "builtin"},
        "alternatives": [],
    },
    "mpu6050": {
        "name": "MPU-6050 IMU (GY-521)", "provides": ["acceleration", "gyro"],
        "supply_v": [3.3, 5.5], "io": 3.3,
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x68", "options": ["0x68", "0x69"], "how": "AD0 to VCC -> 0x69"},
        "current_ma": 4, "peak_ma": 4,
        "libs": {"*": "adafruit/Adafruit MPU6050"},
        "traps": ["Discontinued: most modules are clones; some report WHO_AM_I 0x70/0x98 and "
                  "fail the library's ID check.", "Same address as DS3231 RTC (0x68)."],
        "alternatives": [{"part": "mpu6500_bmi160", "why": "current parts, same use"}],
    },
    # ---- time ------------------------------------------------------------------
    "ds3231": {
        "name": "DS3231 RTC module (ZS-042)", "provides": ["clock"],
        "supply_v": [2.3, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x68", "options": ["0x68"], "extra": ["0x57"],
                "how": "RTC fixed at 0x68; onboard AT24C32 EEPROM at 0x57 (A0-A2 pads)"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/RTClib"},
        "traps": ["ZS-042 charges the coin cell through a diode: with a non-rechargeable "
                  "CR2032 remove the diode/resistor or use an LIR2032.",
                  "Fixed 0x68 = same as MPU6050 default."],
        "alternatives": [],
    },
    # ---- displays --------------------------------------------------------------
    "ssd1306": {
        "name": "SSD1306 0.96\" OLED 128x64 I2C", "provides": ["display"],
        "supply_v": [3.3, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x3C", "options": ["0x3C", "0x3D"], "how": "resistor on back"},
        "current_ma": 15, "peak_ma": 30,
        "ram_bytes": 1024,
        "libs": {"*": "adafruit/Adafruit SSD1306"}, "extra_libs": ["adafruit/Adafruit GFX Library"],
        "traps": ["Pull-ups on the module go to VCC: power it from the board's logic voltage.",
                  "Some '0.96 OLED' modules are SH1106 (1.3\"): use U8g2 instead."],
        "alternatives": [{"part": "ssd1306", "why": "on AVR use greiman/SSD1306Ascii or "
                          "olikraus/U8g2 page mode to avoid the 1 KB buffer"}],
    },
    "lcd1602_i2c": {
        "name": "LCD 1602 with PCF8574 I2C backpack", "provides": ["display"],
        "supply_v": [4.5, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x27", "options": [f"0x{a:02X}" for a in range(0x20, 0x28)],
                "how": "A0-A2 pads; PCF8574A backpacks use 0x38-0x3F (often 0x3F)"},
        "current_ma": 25, "peak_ma": 30,
        "libs": {"*": "marcoschwartz/LiquidCrystal_I2C"},
        "traps": ["Needs 5 V for contrast; the backpack's pull-ups then pull SDA/SCL to 5 V.",
                  "Blank screen with backlight on = turn the contrast pot."],
        "alternatives": [{"part": "ssd1306", "why": "runs at 3.3 V, no level shifter"}],
    },
    "ili9341": {
        "name": "ILI9341 2.4-2.8\" SPI TFT (red board)", "provides": ["display", "touch"],
        "supply_v": [3.3, 5.5], "io": 3.3, "in_max_v": 3.6,
        "signals": {"SCK": "spi_sck", "MOSI": "spi_mosi", "MISO": "spi_miso", "CS": "spi_cs",
                    "DC": "digital_out", "RST": "digital_out"},
        "current_ma": 80, "peak_ma": 100,
        "ram_bytes": 1500,
        "libs": {"esp32": "bodmer/TFT_eSPI", "rp2040": "bodmer/TFT_eSPI",
                 "esp8266": "bodmer/TFT_eSPI", "avr": "adafruit/Adafruit ILI9341"},
        "traps": ["VCC may be 5 V (onboard regulator) but the logic pins are 3.3 V only.",
                  "TFT_eSPI is configured in User_Setup.h / build_flags, not in code."],
        "alternatives": [],
    },
    "max7219_matrix": {
        "name": "MAX7219 8x8 LED matrix module (chainable)", "provides": ["display"],
        "supply_v": [4.0, 5.5], "io": "supply", "vih_v": 3.5,
        "signals": {"DIN": "spi_mosi", "CLK": "spi_sck", "CS": "spi_cs"},
        "current_ma": 100, "peak_ma": 320, "units": True,
        "libs": {"*": "majicdesigns/MD_Parola"}, "extra_libs": ["majicdesigns/MD_MAX72XX"],
        "traps": ["VIH is 3.5 V at 5 V supply: from 3.3 V boards it is marginal, often works "
                  "for 1 module and glitches for chains."],
        "alternatives": [],
    },
    # ---- actuators -------------------------------------------------------------
    "sg90": {
        "name": "SG90 micro servo", "provides": ["motion"],
        "supply_v": [4.8, 6.0], "io": "supply",
        "signals": {"SIG": "digital_out"},  # Servo/ESP32Servo work on any output pin
        "current_ma": 100, "peak_ma": 650,
        "external": "recommended",
        "libs": {"avr": "builtin:Servo", "esp32": "madhephaestus/ESP32Servo",
                 "esp8266": "builtin:Servo", "rp2040": "builtin:Servo"},
        "traps": ["Stall current ~650 mA: on USB-powered ESP32 this causes brownout resets. "
                  "Use a separate 5 V supply and a common GND."],
        "alternatives": [],
    },
    "mg996r": {
        "name": "MG996R metal-gear servo", "provides": ["motion"],
        "supply_v": [4.8, 7.2], "io": "supply",
        "signals": {"SIG": "digital_out"},  # Servo/ESP32Servo work on any output pin
        "current_ma": 500, "peak_ma": 2500,
        "external": "required",
        "libs": {"avr": "builtin:Servo", "esp32": "madhephaestus/ESP32Servo",
                 "esp8266": "builtin:Servo", "rp2040": "builtin:Servo"},
        "traps": ["2.5 A stall: needs a 5-6 V supply of ≥ 3 A per servo; never from the board."],
        "alternatives": [],
    },
    "pca9685": {
        "name": "PCA9685 16-ch PWM/servo driver", "provides": ["pwm_channels"],
        "supply_v": [2.3, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x40", "options": [f"0x{a:02X}" for a in range(0x40, 0x80)],
                "extra": ["0x70"], "how": "A0-A5 pads; 0x70 is the All-Call address"},
        "current_ma": 10, "peak_ma": 10,
        "libs": {"*": "adafruit/Adafruit PWM Servo Driver Library"},
        "traps": ["Servo power goes to the V+ terminal from its own supply, not VCC.",
                  "All-Call 0x70 collides with TCA9548A default: disable All-Call or move the mux."],
        "alternatives": [],
    },
    "relay_5v": {
        "name": "5 V relay module (SRD-05VDC, blue, low-level trigger)", "provides": ["switch"],
        "supply_v": [4.75, 5.25], "io": "supply", "vih_v": 4.0,
        "signals": {"IN": "digital_out"},
        "current_ma": 75, "peak_ma": 80, "inductive": True,
        "libs": {"*": "builtin"},
        "traps": ["From a 3.3 V board the relay often never turns OFF (active-LOW input needs "
                  "~5 V for HIGH). Use a 3.3 V-trigger module, an NPN transistor, or JD-VCC "
                  "jumper removed with VCC at 3.3 V.", "Mains wiring: enclosure and fuse, "
                  "never work on it live."],
        "alternatives": [{"part": "relay_3v3_trigger", "why": "works directly from 3.3 V pins"}],
    },
    "relay_3v3_trigger": {
        "name": "Relay module with 3.3 V-compatible trigger (H/L jumper, 5 V coil)",
        "provides": ["switch"],
        "supply_v": [4.75, 5.25], "io": 5.0, "vih_v": 2.0, "in_max_v": 5.5,
        "signals": {"IN": "digital_out"},
        "current_ma": 75, "peak_ma": 80, "inductive": True,
        "libs": {"*": "builtin"},
        "alternatives": [],
    },
    "ws2812b": {
        "name": "WS2812B / NeoPixel LED (per LED)", "provides": ["light_output"],
        "supply_v": [3.5, 5.3], "io": "supply", "vih_v": 3.5,
        "signals": {"DIN": "digital_out"},
        "current_ma": 20, "peak_ma": 60, "units": True,
        "external_above_ma": 400,
        "libs": {"*": "fastled/FastLED"},
        "traps": ["Data HIGH must be ≥ 0.7×VDD: 3.3 V data into 5 V strips is marginal. Use a "
                  "74AHCT125/74HCT245 level shifter (or power the first LED via a diode).",
                  "330 Ω in series with DIN and 1000 µF across the strip's supply.",
                  "Full white = 60 mA per LED: set a brightness/current limit in code."],
        "alternatives": [],
    },
    "stepper_28byj48": {
        "name": "28BYJ-48 5 V stepper + ULN2003 board", "provides": ["motion"],
        "supply_v": [5.0, 5.0], "io": "supply",
        "signals": {"IN1": "digital_out", "IN2": "digital_out", "IN3": "digital_out",
                    "IN4": "digital_out"},
        "current_ma": 240, "peak_ma": 300, "external": "recommended", "inductive": True,
        "libs": {"*": "waspinator/AccelStepper"},
        "traps": ["ULN2003 inputs work from 3.3 V; motor power from 5 V supply, common GND."],
        "alternatives": [],
    },
    "l298n": {
        "name": "L298N dual H-bridge module", "provides": ["motor_driver"],
        "supply_v": [5.0, 35.0], "io": 5.0, "vih_v": 2.3, "in_max_v": 7.0,
        "signals": {"ENA": "pwm_out", "IN1": "digital_out", "IN2": "digital_out",
                    "IN3": "digital_out", "IN4": "digital_out", "ENB": "pwm_out"},
        "current_ma": 36, "peak_ma": 2000, "external": "required", "inductive": True,
        "libs": {"*": "builtin"},
        "avoid": "bipolar driver drops ~2-3 V and wastes it as heat; small motors run weak",
        "alternatives": [{"part": "tb6612fng", "why": "MOSFET, ~0.5 V drop, 3.3 V logic"},
                         {"part": "drv8833", "why": "MOSFET, 2.7-10.8 V motors, cheap"}],
    },
    "tb6612fng": {
        "name": "TB6612FNG dual motor driver", "provides": ["motor_driver"],
        "supply_v": [2.7, 5.5], "io": "supply",
        "signals": {"PWMA": "pwm_out", "AIN1": "digital_out", "AIN2": "digital_out",
                    "PWMB": "pwm_out", "BIN1": "digital_out", "BIN2": "digital_out",
                    "STBY": "digital_out"},
        "current_ma": 2, "peak_ma": 3200, "external": "required", "inductive": True,
        "libs": {"*": "builtin"},
        "traps": ["VM (motor, 4.5-13.5 V) is separate from VCC (logic). 1.2 A per channel."],
        "alternatives": [],
    },
    "drv8833": {
        "name": "DRV8833 dual motor driver", "provides": ["motor_driver"],
        "supply_v": [2.7, 10.8], "io": 3.3, "in_max_v": 5.75,
        "signals": {"AIN1": "pwm_out", "AIN2": "pwm_out", "BIN1": "pwm_out", "BIN2": "pwm_out"},
        "current_ma": 2, "peak_ma": 3000, "external": "required", "inductive": True,
        "libs": {"*": "builtin"},
        "alternatives": [],
    },
    # ---- communication / storage -------------------------------------------------
    "mfrc522": {
        "name": "RC522 13.56 MHz RFID reader (SPI)", "provides": ["rfid"],
        "supply_v": [3.0, 3.6], "io": "supply",
        "signals": {"SCK": "spi_sck", "MOSI": "spi_mosi", "MISO": "spi_miso", "SDA(SS)": "spi_cs",
                    "RST": "digital_out"},
        "current_ma": 15, "peak_ma": 100,
        "libs": {"*": "miguelbalboa/MFRC522"},
        "traps": ["3.3 V only, inputs not 5 V tolerant per datasheet.",
                  "Pin labelled SDA is the SPI chip select."],
        "alternatives": [{"part": "pn532", "why": "I2C/SPI, NFC phones too"}],
    },
    "pn532": {
        "name": "PN532 NFC module (I2C mode)", "provides": ["rfid", "nfc"],
        "supply_v": [3.3, 5.5], "io": 3.3, "in_max_v": 5.5,
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x24", "options": ["0x24"]},
        "current_ma": 60, "peak_ma": 150,
        "libs": {"*": "adafruit/Adafruit PN532"},
        "alternatives": [],
    },
    "sd_spi": {
        "name": "microSD SPI module (with AMS1117 + 74LVC125)", "provides": ["storage"],
        "supply_v": [4.5, 5.5], "io": 3.3, "in_max_v": 5.5,
        "signals": {"SCK": "spi_sck", "MOSI": "spi_mosi", "MISO": "spi_miso", "CS": "spi_cs"},
        "current_ma": 30, "peak_ma": 150, "miso_not_tristate": True,
        "libs": {"*": "builtin:SD"},
        "traps": ["Needs 5 V on VCC (regulator drops out at 3.3 V).",
                  "MISO is not released when CS is HIGH: it can't share the SPI bus with "
                  "other devices. Give it its own bus or use a 3.3 V module without buffer."],
        "alternatives": [{"part": "sd_spi_3v3", "why": "no buffer, shares the bus, 3.3 V"}],
    },
    "sd_spi_3v3": {
        "name": "microSD breakout without regulator (3.3 V, e.g. Adafruit 254 / plain)",
        "provides": ["storage"],
        "supply_v": [3.0, 3.6], "io": "supply",
        "signals": {"SCK": "spi_sck", "MOSI": "spi_mosi", "MISO": "spi_miso", "CS": "spi_cs"},
        "current_ma": 30, "peak_ma": 150,
        "libs": {"*": "builtin:SD"},
        "alternatives": [],
    },
    "neo6m": {
        "name": "u-blox NEO-6M GPS (GY-NEO6MV2)", "provides": ["location", "time"],
        "supply_v": [3.0, 5.5], "io": 3.3, "in_max_v": 3.6,
        "signals": {"TX": "uart_tx", "RX": "uart_rx"},
        "current_ma": 45, "peak_ma": 70,
        "libs": {"*": "mikalhart/TinyGPSPlus"},
        "traps": ["First fix outdoors can take minutes; indoors often never.",
                  "Module RX is 3.3 V: from a 5 V board use a divider on the board's TX."],
        "alternatives": [],
    },
    "hc05": {
        "name": "HC-05 Bluetooth Classic SPP module", "provides": ["bt_classic"],
        "supply_v": [3.6, 6.0], "io": 3.3, "in_max_v": 3.6,
        "signals": {"TXD": "uart_tx", "RXD": "uart_rx"},
        "current_ma": 30, "peak_ma": 40,
        "libs": {"*": "builtin"},
        "redundant_with": "bt_classic",
        "traps": ["RXD is 3.3 V: from a 5 V board use a 1 kΩ/2 kΩ divider."],
        "alternatives": [],
    },
    # ---- helpers -----------------------------------------------------------------
    "tca9548a": {
        "name": "TCA9548A 8-channel I2C multiplexer", "provides": ["i2c_mux"],
        "supply_v": [1.65, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x70", "options": [f"0x{a:02X}" for a in range(0x70, 0x78)],
                "how": "A0-A2 pads"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "builtin"},
        "alternatives": [],
    },
    "ads1115": {
        "name": "ADS1115 16-bit 4-channel ADC", "provides": ["analog_channels"],
        "supply_v": [2.0, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x48", "options": ["0x48", "0x49", "0x4A", "0x4B"],
                "how": "ADDR to GND/VDD/SDA/SCL"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/Adafruit ADS1X15"},
        "alternatives": [],
    },
    "ina219": {
        "name": "INA219 current/voltage monitor", "provides": ["current", "voltage"],
        "supply_v": [3.0, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x40", "options": ["0x40", "0x41", "0x44", "0x45"],
                "how": "A0/A1 solder bridges"},
        "current_ma": 1, "peak_ma": 1,
        "libs": {"*": "adafruit/Adafruit INA219"},
        "traps": ["Default 0x40 = PCA9685 default."],
        "alternatives": [],
    },
    "mcp23017": {
        "name": "MCP23017 16-bit I/O expander", "provides": ["gpio_expander"],
        "supply_v": [1.8, 5.5], "io": "supply",
        "signals": {"SDA": "i2c_sda", "SCL": "i2c_scl"},
        "i2c": {"default": "0x20", "options": [f"0x{a:02X}" for a in range(0x20, 0x28)],
                "how": "A0-A2 pins"},
        "current_ma": 1, "peak_ma": 25,
        "libs": {"*": "adafruit/Adafruit MCP23017 Arduino Library"},
        "traps": ["0x20-0x27 overlaps PCF8574 LCD backpacks."],
        "alternatives": [],
    },
}

# Simple alias names users type.
PART_ALIASES = {
    "gy-bme280": "bme280", "bme-280": "bme280", "bmp-280": "bmp280", "am2302": "dht22",
    "sht30": "sht31", "sht3x": "sht31", "hc-sr04": "hc_sr04", "hcsr04": "hc_sr04",
    "hc-sr04p": "hc_sr04p", "rcwl-1601": "hc_sr04p", "hc-sr501": "pir_hc_sr501", "pir": "pir_hc_sr501",
    "am312": "pir_am312", "gy-521": "mpu6050", "mpu-6050": "mpu6050", "rtc": "ds3231",
    "oled": "ssd1306", "lcd1602": "lcd1602_i2c", "lcd": "lcd1602_i2c", "neopixel": "ws2812b",
    "ws2812": "ws2812b", "28byj-48": "stepper_28byj48", "uln2003": "stepper_28byj48",
    "rc522": "mfrc522", "rfid": "mfrc522", "gps": "neo6m", "neo-6m": "neo6m", "hc-05": "hc05",
    "relay": "relay_5v", "servo": "sg90", "sd": "sd_spi", "microsd": "sd_spi",
    "max7219": "max7219_matrix", "mq-2": "mq2", "gy-302": "bh1750",
}
