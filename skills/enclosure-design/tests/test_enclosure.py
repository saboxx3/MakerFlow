"""Offline tests for enclosure.py.  Run: python -m unittest discover -s skills/enclosure-design/tests -v"""

import contextlib
import copy
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))

import enclosure as EN  # noqa: E402

EXAMPLE = json.loads((HERE / "examples" / "weather_station_enclosure.json").read_text())


def run(bom):
    return EN.Enclosure(copy.deepcopy(bom)).run()


def msgs(enc, level, area=None):
    return [f.msg for f in enc.findings if f.level == level and (area is None or f.area == area)]


class TestEnclosure(unittest.TestCase):
    def test_example(self):
        e = run(EXAMPLE)
        self.assertFalse(e.failed)
        L, W, H = e.inner
        # every inside part fits within the floor
        for iid, (x, y, l, w) in e.positions.items():
            self.assertLessEqual(x + l, L + 0.01, iid)
            self.assertLessEqual(y + w, W + 0.01, iid)
        self.assertIn("board", e.positions)
        self.assertNotIn("sg90", e.positions)                 # external servo is outside
        self.assertTrue(msgs(e, "WARN", "sensor"))            # BME280 next to heat sources

    def test_separate_chamber_clears_sensor_warning(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["separate_chamber"] = True
        self.assertFalse(msgs(run(bom), "WARN", "sensor"))

    def test_metal_box_blocks_wifi(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["material"] = "aluminium"
        e = run(bom)
        self.assertTrue(e.failed)
        self.assertTrue(msgs(e, "FAIL", "radio"))

    def test_pla_too_hot(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"].update({"material": "PLA", "ambient_max_c": 40})
        self.assertTrue(msgs(run(bom), "FAIL", "material"))

    def test_heat_needs_vents(self):
        bom = {"board": "esp32dev", "parts": [{"part": "bme280"}],
               "enclosure": {"extra": [{"id": "led_driver", "size_mm": [40, 30, 20], "heat_w": 4}]}}
        e = run(bom)
        self.assertGreater(e.vent_mm2, 0)
        self.assertTrue(msgs(e, "WARN", "heat"))

    def test_outdoor_outside_parts_need_gland(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["connectors"] = [{"type": "usb"}]
        bom["enclosure"]["environment"] = "outdoor"
        e = run(bom)
        self.assertTrue(msgs(e, "WARN", "cable"))

    def test_measured_size_overrides(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["sizes"] = {"board": [60, 30, 12]}
        e = run(bom)
        self.assertEqual(e.positions["board"][2:], (60.0, 30.0))
        self.assertTrue(e.items[0]["measured"])

    def test_bad_environment(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["environment"] = "space"
        with self.assertRaises(EN.CP.UsageError):
            run(bom)

    def test_uno_standoffs_at_holes(self):
        scad = run({"board": "uno", "parts": [{"part": "dht22"}]}).scad()
        self.assertEqual(scad.count("// board hole"), 4)

    def test_stock_box(self):
        bom = copy.deepcopy(EXAMPLE)
        bom["enclosure"]["process"] = "stock"
        e = run(bom)
        self.assertIsNotNone(e.stock)
        self.assertGreaterEqual(max(e.stock[:2]), max(e.inner[:2]))

    def test_markdown(self):
        md = run(EXAMPLE).markdown()
        self.assertIn("## Enclosure", md)
        self.assertIn("Fit check with the lid closed: no", md)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bom.json"
            f.write_text(json.dumps(EXAMPLE))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = EN.main([str(f), "--scad", str(Path(d) / "box.scad")])
            self.assertEqual(code, 0)
            self.assertIn("Verdict: OK", out.getvalue())
            self.assertTrue((Path(d) / "box.scad").exists())

    @unittest.skipUnless(shutil.which("openscad"), "openscad not installed")
    def test_scad_renders(self):
        with tempfile.TemporaryDirectory() as d:
            scad = Path(d) / "box.scad"
            scad.write_text(run(EXAMPLE).scad())
            r = subprocess.run(["openscad", "-o", str(Path(d) / "box.stl"), str(scad)],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            self.assertNotIn("WARNING", r.stderr)


if __name__ == "__main__":
    unittest.main()
