"""Offline tests for check_parts.py.  Run: python -m unittest discover -s skills/compatibility-check/tests -v"""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))

import check_parts as CP  # noqa: E402
from catalog import BOARDS, PARTS  # noqa: E402


def run(bom):
    return CP.Checker(bom).run()


def levels(c, level, area=None, part=None):
    return [f for f in c.findings if f["level"] == level
            and (area is None or f["area"] == area)
            and (part is None or part in f["part"])]


def cli(*argv):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = CP.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestCatalog(unittest.TestCase):
    def test_parts_well_formed(self):
        kinds = CP.DRIVES_MCU | CP.MCU_DRIVES | CP.OPEN_DRAIN
        for key, s in PARTS.items():
            lo, hi = s["supply_v"]
            self.assertLessEqual(lo, hi, key)
            for sig, kind in s["signals"].items():
                self.assertIn(kind, kinds, f"{key}.{sig}")
            if "i2c_sda" in s["signals"].values():
                self.assertIn("default", s["i2c"], key)
            self.assertTrue(s.get("libs"), key)

    def test_boards_well_formed(self):
        for key, b in BOARDS.items():
            for p in b["order_out"] + b["order_in"]:
                self.assertIn(p, b["pins"], f"{key}: {p}")
            for p in b["i2c"].values():
                self.assertIn(p, b["pins"], key)
            self.assertIn("3V3", b["rails"])

    def test_alias_and_pin_names(self):
        self.assertEqual(CP.find_board("esp32")[0], "esp32dev")
        self.assertEqual(CP.find_part("HC-SR04")[0], "hc_sr04")
        d1 = BOARDS["d1_mini"]
        self.assertEqual(CP.norm_pin(d1, "D1"), "GPIO5")
        self.assertEqual(CP.norm_pin(BOARDS["esp32dev"], 21), "GPIO21")
        self.assertEqual(CP.norm_pin(BOARDS["pico"], "gpio26"), "GP26")
        self.assertEqual(CP.norm_pin(BOARDS["uno"], 7), "D7")


class TestExamples(unittest.TestCase):
    def test_bad_example_catches_the_classics(self):
        bom = json.loads((HERE / "examples" / "weather_station_bad.json").read_text())
        c = run(bom)
        self.assertTrue(c.failed)
        fails = {(f["area"], f["part"]) for f in levels(c, CP.FAIL)}
        self.assertIn(("logic", "lcd1602_i2c"), fails)       # 5 V I2C pull-ups
        self.assertIn(("logic", "hc_sr04"), fails)           # 5 V echo
        self.assertIn(("logic", "relay_5v"), fails)          # 3.3 V can't turn it off
        self.assertIn(("pins", "soil_capacitive#1"), fails)  # ADC2 with Wi-Fi
        self.assertTrue(levels(c, CP.WARN, "i2c", "mpu6050"))   # moved off 0x68
        self.assertTrue(levels(c, CP.WARN, "pins", "hc_sr04"))  # GPIO12 strapping
        self.assertTrue(levels(c, CP.WARN, "supply", "sg90"))   # servo on board 5V

    def test_fixed_example_passes(self):
        code, out, _ = cli(str(HERE / "examples" / "weather_station_fixed.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("[RESULT] OK: 0 fail, 0 warn", out)


class TestChecks(unittest.TestCase):
    def test_radio_need(self):
        c = run({"board": "uno", "needs": ["wifi"], "parts": []})
        self.assertTrue(levels(c, CP.FAIL, "board"))

    def test_same_fixed_address_second_bus_or_fail(self):
        esp = run({"board": "esp32dev", "parts": [{"part": "aht20", "qty": 2}]})
        self.assertFalse(esp.failed)
        self.assertTrue(levels(esp, CP.WARN, "i2c", "aht20#2"))
        self.assertEqual({p.bus for p in esp.parts}, {0, 1})
        uno = run({"board": "uno", "parts": [{"part": "aht20", "qty": 2}]})
        self.assertTrue(levels(uno, CP.FAIL, "i2c"))
        self.assertIn("TCA9548A", levels(uno, CP.FAIL, "i2c")[0]["fix"])

    def test_readdress_when_possible(self):
        c = run({"board": "uno", "parts": [{"part": "bme280"}, {"part": "bmp280"}]})
        addrs = sorted(p.addr for p in c.parts)
        self.assertEqual(addrs, ["0x76", "0x77"])
        self.assertFalse(levels(c, CP.FAIL, "i2c"))

    def test_extra_address_clash(self):
        c = run({"board": "esp32dev", "parts": [{"part": "tca9548a"}, {"part": "pca9685"}]})
        self.assertTrue(levels(c, CP.WARN, "i2c", "pca9685"))

    def test_esp8266_single_adc(self):
        c = run({"board": "d1_mini", "parts": [{"part": "soil_capacitive", "qty": 2}]})
        self.assertTrue(levels(c, CP.FAIL, "analog"))
        self.assertIn("ADS1115", levels(c, CP.FAIL, "analog")[0]["fix"])

    def test_bad_pins(self):
        c = run({"board": "esp32dev", "parts": [{"part": "relay_3v3_trigger", "qty": 3}],
                 "pins": {"relay_3v3_trigger#1.IN": 6, "relay_3v3_trigger#2.IN": 1,
                          "relay_3v3_trigger#3.IN": 34}})
        msgs = " ".join(f["msg"] for f in levels(c, CP.FAIL, "pins"))
        self.assertIn("flash", msgs)
        self.assertIn("UART0", msgs)
        self.assertIn("input-only", msgs)

    def test_duplicate_pin_but_shared_bus_ok(self):
        c = run({"board": "esp32dev", "parts": [{"part": "bme280"}, {"part": "ssd1306"},
                                                 {"part": "dht22"}, {"part": "hc_sr04p"}],
                 "pins": {"dht22.DATA": 4, "hc_sr04p.TRIG": 4}})
        dup = levels(c, CP.FAIL, "pins")
        self.assertEqual(len(dup), 1)
        self.assertIn("already used", dup[0]["msg"])

    def test_avr_i2c_must_use_hw_pins(self):
        c = run({"board": "uno", "parts": [{"part": "aht20"}], "pins": {"aht20.SDA": 2}})
        self.assertTrue(levels(c, CP.FAIL, "pins", "aht20"))

    def test_5v_part_on_3v3_battery(self):
        c = run({"board": "esp32-c3-devkitm-1", "power": {"source": "battery", "v": 3.7,
                                                           "max_ma": 1000},
                 "parts": [{"part": "pir_hc_sr501"}]})
        self.assertTrue(levels(c, CP.FAIL, "supply", "pir_hc_sr501"))
        self.assertTrue(levels(c, CP.WARN, "power", "Board"))   # dev board sleep current

    def test_power_budget_and_external(self):
        c = run({"board": "esp32dev", "needs": ["wifi"],
                 "parts": [{"part": "ws2812b", "units": 60}, {"part": "mg996r", "qty": 2}]})
        self.assertTrue(all(p.rail == "external" for p in c.parts))
        self.assertEqual(c.power["ext_peak"], 60 * 60 + 2 * 2500)
        self.assertTrue(levels(c, CP.WARN, "logic", "ws2812b"))   # 3.3 V data marginal
        small = run({"board": "uno", "parts": [{"part": "mq2", "qty": 3}, {"part": "sg90"}]})
        self.assertTrue(levels(small, CP.FAIL, "power", "Board"))  # 480 + mcu > 500 typ

    def test_avr_level_into_3v3_part(self):
        c = run({"board": "uno", "parts": [{"part": "mfrc522"}]})
        self.assertTrue(levels(c, CP.FAIL, "logic", "mfrc522"))
        shifted = run({"board": "uno", "parts": [{"part": "mfrc522", "level_shifter": True}]})
        self.assertFalse(levels(shifted, CP.FAIL, "logic"))

    def test_sd_miso_sharing(self):
        c = run({"board": "esp32dev", "parts": [{"part": "sd_spi"}, {"part": "ili9341"}]})
        self.assertTrue(levels(c, CP.FAIL, "spi", "sd_spi"))
        ok = run({"board": "esp32dev", "parts": [{"part": "sd_spi_3v3"}, {"part": "ili9341"}]})
        self.assertFalse(levels(ok, CP.FAIL, "spi"))
        cs = {p.pins["CS" if "CS" in p.pins else "SDA(SS)"][0] for p in ok.parts}
        self.assertEqual(len(cs), 2)

    def test_redundant_bt_and_uart_count(self):
        c = run({"board": "esp32dev", "parts": [{"part": "hc05"}]})
        self.assertTrue(levels(c, CP.WARN, "part", "hc05"))
        c = run({"board": "esp32-c3-devkitm-1", "parts": [{"part": "neo6m"}, {"part": "hc05"}]})
        self.assertTrue(levels(c, CP.FAIL, "uart"))

    def test_hardware_uart_pins_per_part(self):
        c = run({"board": "mega", "parts": [{"part": "neo6m"}, {"part": "hc05", "level_shifter": True}]})
        pins = {p.id: p.pins for p in c.parts}
        self.assertEqual(pins["neo6m"]["TX"][0], "D19")
        self.assertEqual(pins["hc05"]["TXD"][0], "D17")

    def test_library_missing_for_platform(self):
        bom = {"board": "pico", "parts": [{"part": "thing", "spec": {
            "supply_v": [3.3, 5.0], "io": "supply", "signals": {"OUT": "digital_in"},
            "current_ma": 5, "libs": {"avr": "someone/AvrOnly"}}}]}
        c = run(bom)
        self.assertTrue(levels(c, CP.WARN, "library", "thing"))

    def test_avr_ram(self):
        c = run({"board": "uno", "parts": [{"part": "ssd1306"}]})
        self.assertTrue(levels(c, CP.WARN, "library", "ssd1306"))

    def test_avoided_part_suggests_alternatives(self):
        c = run({"board": "esp32dev", "parts": [{"part": "dht11"}]})
        w = levels(c, CP.WARN, "part", "dht11")
        self.assertTrue(w)
        self.assertIn("aht20", w[0]["fix"])

    def test_pin_exhaustion(self):
        c = run({"board": "esp32-c3-devkitm-1", "parts": [{"part": "relay_3v3_trigger", "qty": 12}]})
        self.assertTrue(levels(c, CP.FAIL, "pins"))


class TestCli(unittest.TestCase):
    def test_markdown_tables(self):
        code, out, _ = cli(str(HERE / "examples" / "weather_station_bad.json"), "--markdown")
        self.assertEqual(code, 4)
        for h in ("## Parts", "## Compatibility", "Power budget:", "## Wiring",
                  "| Part | Logic level | Supply | Power budget | Bus / pins | Library vs core | Fix |"):
            self.assertIn(h, out)
        self.assertIn("✗", out)

    def test_json(self):
        code, out, _ = cli(str(HERE / "examples" / "weather_station_fixed.json"), "--json")
        d = json.loads(out)
        self.assertTrue(d["ok"])
        self.assertEqual(code, 0)

    def test_find(self):
        code, out, _ = cli("--find", "display", "--board", "esp32dev")
        self.assertEqual(code, 0)
        self.assertTrue(out.splitlines()[0].startswith("[OK"))
        self.assertIn("[FAIL] lcd1602_i2c", out)

    def test_usage_errors(self):
        self.assertEqual(cli("--find", "x")[0], 2)
        code, _, err = cli("--show", "nope")
        self.assertEqual(code, 2)
        with self.subTest("unknown board"):
            import tempfile
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump({"board": "potato", "parts": []}, f)
            self.assertEqual(cli(f.name)[0], 2)


if __name__ == "__main__":
    unittest.main()
