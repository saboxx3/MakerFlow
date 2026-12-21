"""Offline tests for check_plan.py.  Run: python -m unittest discover -s skills/project-planning/tests -v"""

import contextlib
import io
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))

import check_plan as CPL  # noqa: E402

TEMPLATE = (HERE.parent / "maker-project-router" / "assets" / "maker-project.template.md").read_text()
EXAMPLE_PATH = HERE / "examples" / "maker-project.example.md"
EXAMPLE = EXAMPLE_PATH.read_text()


def levels(findings, level):
    return [m for lv, m in findings if lv == level]


def cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = CPL.main(list(argv))
    return code, out.getvalue()


class TestParse(unittest.TestCase):
    def test_template_parses_empty(self):
        p = CPL.Project(TEMPLATE)
        self.assertEqual(p.phase, "P0 Plan")
        self.assertEqual(p.requirements, [])
        self.assertEqual(p.mismatch, [])          # the template block is not an entry
        self.assertEqual(len(p.checkpoints), 15)

    def test_example_parses(self):
        p = CPL.Project(EXAMPLE)
        self.assertEqual(len(p.requirements), 3)
        self.assertEqual(len(p.risks), 4)
        self.assertEqual(len(p.sims), 2)
        self.assertEqual(p.mismatch[0]["severity"], "LOW")
        self.assertEqual(p.mismatch[0]["status"], "fixed")


class TestGates(unittest.TestCase):
    def test_template_blocks_p0(self):
        f = CPL.check_gate(CPL.Project(TEMPLATE), "P0")
        self.assertTrue(levels(f, "FAIL"))

    def test_example_p0_passes(self):
        self.assertFalse(levels(CPL.check_gate(CPL.Project(EXAMPLE), "P0"), "FAIL"))

    def test_unmeasurable_requirement_warns(self):
        text = EXAMPLE.replace("| ≥ 180 days on one 18650 between charges |", "| long |")
        f = CPL.check_gate(CPL.Project(text), "P0")
        self.assertTrue(any("R3" in m for m in levels(f, "WARN")))

    def test_battery_without_life_fails(self):
        text = EXAMPLE.replace("- Battery life: ≥ 180 days (R3)", "- Battery life: n/a")
        f = CPL.check_gate(CPL.Project(text), "P0")
        self.assertTrue(any("battery" in m for m in levels(f, "FAIL")))

    def test_assumed_power_source_is_ok(self):
        text = TEMPLATE.replace("| A1 | | | no |", "| A1 | Power source: USB 5 V 1 A | default | no |")
        f = CPL.check_gate(CPL.Project(text), "P0")
        self.assertFalse(any("Power source" in m for m in levels(f, "FAIL")))

    def test_safety_needs_risk(self):
        text = EXAMPLE.replace("| RS4 | 18650 charging and protection | safety |",
                               "| RS4 | 18650 charging and protection | other |")
        f = CPL.check_gate(CPL.Project(text), "P0")
        self.assertTrue(any("safety" in m for m in levels(f, "FAIL")))

    def test_p2s(self):
        p = CPL.Project(EXAMPLE)
        self.assertTrue(levels(CPL.check_gate(p, "P2S"), "FAIL"))   # S1 todo
        done = EXAMPLE.replace("| ≥ 180 d | | todo |", "| ≥ 180 d | 214 d | PASS |")
        self.assertFalse(levels(CPL.check_gate(CPL.Project(done), "P2S"), "FAIL"))

    def test_open_high_blocks_any_gate(self):
        text = EXAMPLE.replace("- **Severity:** LOW", "- **Severity:** HIGH").replace(
            "- **Status:** fixed (evidence: check_parts exit 0)", "- **Status:** open")
        f = CPL.check_gate(CPL.Project(text), "P0")
        self.assertTrue(any("HIGH" in m for m in levels(f, "FAIL")))

    def test_p5(self):
        self.assertTrue(levels(CPL.check_gate(CPL.Project(EXAMPLE), "P5"), "FAIL"))
        text = EXAMPLE.replace("Fit check with the lid closed: no", "Fit check with the lid closed: yes")
        text = text.replace("Acceptance re-run inside the enclosure: no",
                            "Acceptance re-run inside the enclosure: yes")
        self.assertFalse(levels(CPL.check_gate(CPL.Project(text), "P5"), "FAIL"))
        na = EXAMPLE.replace("| P5 Fit check, lid closed | todo | |", "| P5 Fit check, lid closed | n/a | |")
        na = na.replace("| P5 Acceptance inside the enclosure | todo | |",
                        "| P5 Acceptance inside the enclosure | n/a | |")
        self.assertFalse(levels(CPL.check_gate(CPL.Project(na), "P5"), "FAIL"))


class TestCli(unittest.TestCase):
    def test_status(self):
        code, out = cli(str(EXAMPLE_PATH))
        self.assertEqual(code, 0)
        self.assertIn("next gate: P2S", out)

    def test_gate_exit(self):
        self.assertEqual(cli(str(EXAMPLE_PATH), "--gate", "P0")[0], 0)
        self.assertEqual(cli(str(EXAMPLE_PATH), "--gate", "P2S")[0], 4)

    def test_suggest_skips_done(self):
        code, out = cli(str(EXAMPLE_PATH), "--suggest-sims")
        self.assertEqual(code, 0)
        self.assertNotIn("battery life", out)       # S1 already covers it
        self.assertIn("enclosure.py", out)          # outdoor -> envelope check

    def test_suggest_from_bom(self):
        p = CPL.Project(TEMPLATE)
        rows = CPL.suggest_sims(p, {"power": {"source": "battery"},
                                    "parts": [{"part": "relay_5v"}, {"part": "hc_sr04"}]})
        what = " ".join(r[0] for r in rows)
        self.assertIn("battery", what)
        self.assertIn("MOSFET", what)
        self.assertIn("divider", what)


if __name__ == "__main__":
    unittest.main()
