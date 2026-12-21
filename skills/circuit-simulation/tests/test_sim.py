"""Offline tests for sim_calc.py and wokwi_project.py.
Run: python -m unittest discover -s skills/circuit-simulation/tests -v"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))

import sim_calc as SC  # noqa: E402
import wokwi_project as WP  # noqa: E402

EXAMPLES = HERE.parent / "compatibility-check" / "examples"


def run(mod, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = mod.main(list(argv))
    return code, out.getvalue()


def calc(*argv):
    code, out = run(SC, "--json", *argv)
    return code, (json.loads(out) if code in (0, 4) else None)


class TestParse(unittest.TestCase):
    def test_si(self):
        self.assertEqual(SC.parse_si("4k7"), 4700)
        self.assertAlmostEqual(SC.parse_si("100n"), 1e-7)
        self.assertAlmostEqual(SC.parse_si("2.2u"), 2.2e-6)
        self.assertEqual(SC.parse_si("10k"), 10000)
        self.assertAlmostEqual(SC.parse_si("22m"), 0.022)
        self.assertEqual(SC.parse_si("1M"), 1e6)

    def test_nearest_up(self):
        self.assertEqual(SC.nearest_up(162), 180)
        self.assertEqual(SC.nearest_up(4700), 4700)


class TestCalc(unittest.TestCase):
    def test_divider_fails_on_worst_case(self):
        code, r = calc("divider", "--vin", "5", "--r1", "10k", "--r2", "20k", "--vmax", "3.6")
        self.assertEqual(code, 4)
        self.assertAlmostEqual(r["values"]["vout"], 3.333, places=2)
        self.assertGreater(r["values"]["vout_worst_high"], 3.6)

    def test_divider_suggestion_passes(self):
        code, r = calc("divider", "--vin", "5", "--vout", "3.2", "--vmax", "3.6", "--vih", "2.5")
        self.assertEqual(code, 0)
        self.assertLessEqual(r["values"]["vout_worst_high"], 3.6)

    def test_divider_needs_values(self):
        code, _ = run(SC, "divider", "--vin", "5")
        self.assertEqual(code, 2)

    def test_led(self):
        code, r = calc("led", "--vsupply", "3.3", "--vf", "2.0", "--ma", "8")
        self.assertEqual(code, 0)
        self.assertEqual(r["values"]["r_ohm"], 180)
        code, r = calc("led", "--vsupply", "5", "--vf", "2.0", "--ma", "30", "--pin-max-ma", "20")
        self.assertEqual(code, 4)

    def test_ldo(self):
        code, r = calc("ldo", "--vin", "5", "--vout", "3.3", "--ma", "450", "--ambient", "40")
        self.assertEqual(code, 0)
        self.assertEqual(r["verdict"], "WARN")
        code, r = calc("ldo", "--vin", "12", "--vout", "3.3", "--ma", "300")
        self.assertEqual(code, 4)                       # 2.6 W in SOT-223
        code, r = calc("ldo", "--vin", "3.7", "--vout", "3.3", "--ma", "100")
        self.assertEqual(code, 4)                       # below AMS1117 dropout

    def test_battery(self):
        code, r = calc("battery", "--mah", "2000", "--active-ma", "120", "--active-s", "4",
                       "--period-s", "600", "--sleep-ma", "0.15", "--target-days", "365")
        self.assertEqual(code, 4)
        self.assertAlmostEqual(r["values"]["avg_ma"], 0.949, places=2)
        code, r = calc("battery", "--mah", "3000", "--active-ma", "80", "--active-s", "2",
                       "--period-s", "1800", "--sleep-ma", "0.01", "--target-days", "180")
        self.assertEqual(code, 0)

    def test_mosfet(self):
        code, r = calc("mosfet", "--vgs", "3.3", "--rds-on", "40m", "--rds-spec-vgs", "10",
                       "--vgs-th-max", "4", "--ma", "2000")
        self.assertEqual(code, 4)                       # IRFZ44N-like: not logic level
        code, r = calc("mosfet", "--vgs", "3.3", "--rds-on", "33m", "--rds-spec-vgs", "2.5",
                       "--ma", "800")
        self.assertEqual(code, 0)

    def test_bjt(self):
        code, r = calc("bjt", "--vdrive", "3.3", "--ic-ma", "75")
        self.assertEqual(code, 0)
        self.assertEqual(r["values"]["rb_ohm"], 680)

    def test_pullup(self):
        code, r = calc("pullup", "--vcc", "3.3", "--r", "10k", "--r", "10k", "--r", "4k7",
                       "--cbus-pf", "150", "--mode", "fast")
        self.assertEqual(code, 4)
        code, r = calc("pullup", "--vcc", "3.3", "--r", "4k7", "--cbus-pf", "100")
        self.assertEqual(code, 0)
        code, r = calc("pullup", "--vcc", "3.3", "--r", "10k", "--pull-to-v", "5")
        self.assertEqual(code, 4)

    def test_rc(self):
        code, r = calc("rc", "--r", "10k", "--c", "1u", "--debounce-ms", "5")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(r["values"]["tau_s"], 0.01)


class TestWokwi(unittest.TestCase):
    def bom(self, name):
        return json.loads((EXAMPLES / name).read_text())

    def test_fixed_example(self):
        diagram, rep, code = WP.build(self.bom("weather_station_fixed.json"))
        self.assertEqual(code, 0)
        self.assertEqual(diagram["parts"][0]["type"], "board-esp32-devkit-c-v4")
        ids = {p["id"] for p in diagram["parts"]}
        self.assertIn("soil_capacitive_1", ids)         # '#' sanitised
        self.assertIn("bme280", rep["not_simulated"])
        self.assertIn("ds3231", rep["substituted"])
        conns = {(a, b) for a, b, *_ in diagram["connections"]}
        # same pins as the compatibility check: I2C on 21/22, soil on GPIO35/36 -> 35 / VP
        self.assertIn(("mpu6050:SDA", "mcu:21"), conns)
        self.assertIn(("mpu6050:SCL", "mcu:22"), conns)
        self.assertIn(("soil_capacitive_2:SIG", "mcu:VP"), conns)
        self.assertIn(("sg90:V+", "mcu:5V"), conns)     # external supply simulated from 5V

    def test_fail_bom_refused(self):
        _, rep, code = WP.build(self.bom("weather_station_bad.json"))
        self.assertEqual(code, 4)
        self.assertTrue(rep["fails"])

    def test_unsupported_board(self):
        _, _, code = WP.build({"board": "d1_mini", "parts": [{"part": "aht20"}]})
        self.assertEqual(code, 3)

    def test_uno_pins_and_units(self):
        bom = {"board": "uno", "parts": [{"part": "dht22"}, {"part": "ws2812b", "units": 12}],
               "pins": {"dht22.DATA": "D2", "ws2812b.DIN": "D6"}}
        diagram, rep, code = WP.build(bom, allow_fail=True)
        conns = {(a, b) for a, b, *_ in diagram["connections"]}
        self.assertIn(("dht22:SDA", "mcu:2"), conns)
        self.assertIn(("ws2812b:DIN", "mcu:6"), conns)
        strip = next(p for p in diagram["parts"] if p["id"] == "ws2812b")
        self.assertEqual(strip["attrs"]["pixels"], "12")

    def test_writes_files(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = run(WP, str(EXAMPLES / "weather_station_fixed.json"), "--out", d,
                            "--env", "esp32dev_sim")
            self.assertEqual(code, 0)
            toml = (Path(d) / "wokwi.toml").read_text()
            self.assertIn(".pio/build/esp32dev_sim/firmware.bin", toml)
            json.loads((Path(d) / "diagram.json").read_text())
            code, out = run(WP, str(EXAMPLES / "weather_station_fixed.json"), "--out", d)
            self.assertIn("kept existing", out)

    def test_every_mapped_part_exists_in_catalog(self):
        for key in WP.PARTS:
            self.assertIn(key, WP.CP.PARTS, key)
            sigs = set(WP.CP.PARTS[key]["signals"])
            self.assertTrue(set(WP.PARTS[key]["pins"]) <= sigs, key)


if __name__ == "__main__":
    unittest.main()
