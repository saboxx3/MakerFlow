#!/usr/bin/env python3
"""
Read a project's maker-project.md and report where it stands: which gates pass, what blocks
the next one, and which simulations the plan still needs. Every skill in the tree can run it
before talking to the maker, so nobody asks what the file already answers.

  python check_plan.py maker-project.md                 # status of every gate
  python check_plan.py maker-project.md --gate P0       # check one gate (P0, P2S, P5, ...)
  python check_plan.py maker-project.md --suggest-sims [--bom bom.json]
  python check_plan.py maker-project.md --json

Exit codes: 0 the asked gate passes (or status printed), 4 the asked gate is blocked,
2 usage problem.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PHASE_ORDER = ["P0", "P1", "P2", "P2S", "P3", "P4", "P5"]


# ---------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------

def strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def sections(text: str) -> dict[str, str]:
    out, name, buf = {}, "_head", []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m and not line.startswith("###"):
            out[name] = "\n".join(buf)
            name, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    out[name] = "\n".join(buf)
    return out


def table(body: str) -> list[dict]:
    rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []
    head = [c.strip() for c in rows[0].strip("|").split("|")]
    out = []
    for ln in rows[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        cells += [""] * (len(head) - len(cells))
        row = dict(zip(head, cells))
        if any(v for k, v in row.items() if k != "Status"):
            out.append(row)
    return out


def bullets(body: str) -> dict[str, str]:
    out = {}
    for ln in body.splitlines():
        m = re.match(r"^\s*-\s+([^:]+):\s*(.*)$", ln)
        if m:
            out[m.group(1).strip()] = m.group(2).strip()
    return out


def mismatches(body: str) -> list[dict]:
    out = []
    for block in re.split(r"(?m)^###\s+", body)[1:]:
        title = block.splitlines()[0].strip()
        fields = {}
        for m in re.finditer(r"\*\*(.+?):\*\*\s*(.*)", block):
            fields[m.group(1).strip().lower()] = m.group(2).strip()
        sev = fields.get("severity", "")
        status = fields.get("status", "")
        if "/" in sev and "/" in status:      # untouched template block
            continue
        out.append({"title": title, "severity": sev.split()[0].upper() if sev else "",
                    "status": status.split()[0].lower() if status else "",
                    "kind": fields.get("kind", "")})
    return out


class Project:
    def __init__(self, text: str):
        self.raw = text
        t = strip_comments(text)
        self.sec = sections(t)
        head = self.sec.get("_head", "")
        m = re.search(r"(?m)^Phase:\s*(.+)$", head)
        self.phase = m.group(1).strip() if m else "unknown"
        m = re.search(r"(?m)^Stale:\s*(.+)$", head)
        stale = m.group(1).strip() if m else "none"
        self.stale = [] if stale.lower() in ("none", "") else [s.strip() for s in stale.split(",")]
        self.checkpoints = table(self.sec.get("Checkpoints", ""))
        self.requirements = [r for r in table(self.sec.get("Requirements", ""))
                             if r.get("Requirement")]
        self.constraints = bullets(self.sec.get("Constraints", ""))
        self.plan = [r for r in table(self.sec.get("Plan", "")) if r.get("Milestone")]
        self.risks = [r for r in table(self.sec.get("Risks", "")) if r.get("Risk")]
        self.sims = [r for r in table(self.sec.get("Simulations", "")) if r.get("What")]
        self.parts = [r for r in table(self.sec.get("Parts", "")) if r.get("Exact identity")]
        self.assumptions = [r for r in table(self.sec.get("Assumptions", ""))
                            if r.get("Assumption")]
        self.mismatch = mismatches(self.sec.get("Mismatch log", ""))
        enc = self.sec.get("Enclosure", "")
        self.fit_ok = bool(re.search(r"Fit check with the lid closed:\s*yes", enc, re.I))
        self.box_accept_ok = bool(re.search(r"Acceptance re-run inside the enclosure:\s*yes",
                                            enc, re.I))
        wiring = self.sec.get("Wiring", "")
        self.wired_ok = bool(re.search(r"Wired and confirmed by maker:\s*yes", wiring, re.I))

    def gate_status(self, prefix: str) -> list[tuple[str, str]]:
        return [(r.get("Gate", ""), r.get("Status", "").lower()) for r in self.checkpoints
                if r.get("Gate", "").split()[0:1] == [prefix]]

    @property
    def open_high(self):
        return [m for m in self.mismatch if m["severity"] == "HIGH" and m["status"] == "open"]


# ---------------------------------------------------------------------------
# gates
# ---------------------------------------------------------------------------

MEASURABLE = re.compile(r"\d|[<>≤≥=±]|\b(pass|fail|within|every|each|at least|at most|"
                        r"less|more|under|over|no |zero|on|off)\b", re.I)


def check_p0(p: Project) -> list[tuple[str, str]]:
    f = []
    if not p.requirements:
        f.append(("FAIL", "no requirements: write R1.. with a measurable check each"))
    for r in p.requirements:
        rid = r.get("#", "?")
        chk = r.get("Check", "")
        if not chk:
            f.append(("FAIL", f"{rid} has no check: how will we know it works?"))
        elif not MEASURABLE.search(chk):
            f.append(("WARN", f"{rid} check '{chk}' has no number or pass condition"))
    for key in ("Power source", "Environment"):
        val = p.constraints.get(key, "unknown")
        if val.lower().startswith("unknown") and not any(
                key.lower().split()[0] in a.get("Assumption", "").lower() for a in p.assumptions):
            f.append(("FAIL", f"Constraint '{key}' is unknown: ask, or assume and log it in "
                              "Assumptions"))
    for key, val in p.constraints.items():
        if key not in ("Power source", "Environment") and val.lower().startswith("unknown"):
            f.append(("WARN", f"Constraint '{key}' is unknown (fine if it doesn't change parts)"))
    if (p.constraints.get("Power source", "").lower().startswith("batter")
            and p.constraints.get("Battery life", "n/a").lower() in ("n/a", "unknown", "")):
        f.append(("FAIL", "battery powered but no battery-life requirement: how long must it run?"))
    if not p.plan:
        f.append(("WARN", "no milestones in Plan: write the build order and buying waves"))
    if not p.risks:
        f.append(("WARN", "no risks listed: name what could make this fail and how it's checked"))
    for r in p.risks:
        if not r.get("Check"):
            f.append(("WARN", f"risk {r.get('#', '?')} '{r.get('Risk')}' has no check"))
    safety = p.constraints.get("Safety", "none").lower()
    if any(w in safety for w in ("mains", "230", "120 v", "li-ion", "lipo", "18650")):
        if not any("safety" in (r.get("Kind", "") + r.get("Risk", "")).lower() for r in p.risks):
            f.append(("FAIL", f"safety constraint '{safety}' has no Risks row with its handling"))
    return f


def check_p2s(p: Project) -> list[tuple[str, str]]:
    f = []
    if not p.sims:
        st = dict(p.gate_status("P2S"))
        if any(s == "n/a" for s in st.values()):
            return [("OK", "P2S marked n/a")]
        f.append(("FAIL", "no Simulations rows: list the required ones (circuit-simulation "
                          "skill), or mark P2S n/a with the reason"))
    for s in p.sims:
        st = s.get("Status", "").lower()
        if st not in ("pass", "accepted risk", "n/a"):
            f.append(("FAIL", f"{s.get('#', '?')} {s.get('What')}: status '{st or 'todo'}'"))
        if not s.get("Pass criterion"):
            f.append(("WARN", f"{s.get('#', '?')} has no pass criterion"))
    for r in p.risks:
        refs = re.findall(r"\bS\d+\b", r.get("Check", ""))
        known = {s.get("#") for s in p.sims}
        for ref in refs:
            if ref not in known:
                f.append(("FAIL", f"risk {r.get('#')} points to {ref}, which is not in Simulations"))
    return f


def check_p3(p: Project):
    return [] if p.wired_ok else [("FAIL", "wiring not confirmed by the maker")]


def check_p5(p: Project):
    st = p.gate_status("P5")
    if st and all(s == "n/a" for _, s in st):
        return [("OK", "P5 marked n/a (no enclosure, see Decisions)")]
    f = []
    if not p.fit_ok:
        f.append(("FAIL", "fit check with the lid closed not done"))
    if not p.box_accept_ok:
        f.append(("FAIL", "acceptance not re-run inside the enclosure"))
    return f


def check_generic(p: Project, prefix: str):
    st = p.gate_status(prefix)
    if not st:
        return [("WARN", f"no {prefix} rows in Checkpoints")]
    bad = [g for g, s in st if s not in ("pass", "n/a")]
    return [("FAIL", f"checkpoint '{g}' not passed") for g in bad]


GATES = {"P0": check_p0, "P2S": check_p2s, "P3": check_p3, "P5": check_p5}


def check_gate(p: Project, gate: str) -> list[tuple[str, str]]:
    gate = gate.upper()
    f = []
    if gate in GATES:
        f += GATES[gate](p)
    else:
        f += check_generic(p, gate)
    for m in p.open_high:
        f.append(("FAIL", f"open HIGH mismatch: {m['title']}"))
    stale_hits = [s for s in p.stale if s]
    if stale_hits and gate not in ("P0", "P1"):
        f.append(("WARN", f"stale sections must be redone first: {', '.join(stale_hits)}"))
    return f


# ---------------------------------------------------------------------------
# simulation suggestions
# ---------------------------------------------------------------------------

INDUCTIVE = ("relay", "motor", "pump", "solenoid", "valve", "servo", "stepper", "l298n",
             "tb6612", "drv8833", "mg996r", "sg90", "28byj")


def suggest_sims(p: Project, bom: dict | None) -> list[tuple[str, str, str]]:
    text = (p.sec.get("Parts", "") + p.sec.get("Constraints", "") +
            p.sec.get("Requirements", "") + p.sec.get("Wiring", "")).lower()
    parts = [e.get("part", e.get("id", "")).lower() for e in (bom or {}).get("parts", [])]
    blob = text + " " + " ".join(parts)
    out = []
    power = ((bom or {}).get("power", {}).get("source", "") + " "
             + p.constraints.get("Power source", "")).lower()
    if "batter" in power or "18650" in blob or "lipo" in blob:
        out.append(("battery life vs. requirement", "sim_calc.py battery … --target-days <R>",
                    "required"))
    if any(w in blob for w in ("divider", "hc_sr04 ", "hc-sr04 ", "hc_sr04\"", "5 v echo",
                               "level shift")) or re.search(r"\bhc[_-]sr04\b(?!p)", blob):
        out.append(("5 V → 3.3 V divider worst case", "sim_calc.py divider --vmax 3.6 --vih …",
                    "required"))
    if any(w in blob for w in INDUCTIVE):
        out.append(("switching transistor/MOSFET + flyback for inductive loads",
                    "sim_calc.py mosfet|bjt … --inductive", "required"))
    if any(w in blob for w in ("ams1117", "7805", "lm7805", "ldo", "linear regulator", "lm317")):
        out.append(("linear regulator heat at the box's inside temperature",
                    "sim_calc.py ldo --ambient <room max + box rise>", "required"))
    i2c_count = len(re.findall(r"\b0x[0-9a-f]{2}\b", text))
    if i2c_count > 3 or "400 khz" in blob:
        out.append(("I2C pull-ups / rise time", "sim_calc.py pullup --r … --cbus-pf …",
                    "required"))
    if any(w in blob for w in ("op-amp", "opamp", "lm358", "discrete h-bridge", "inductor",
                               "ne555", "555 timer", "transistor amplifier")):
        out.append(("analog/power stage", "ngspice or Falstad (simulation_guide.md §3-4)",
                    "required"))
    if len(p.requirements) >= 3 or any(w in blob for w in ("state machine", "menu", "threshold")):
        out.append(("firmware logic against the pin map", "wokwi_project.py bom.json --out .",
                    "recommended"))
    env = p.constraints.get("Environment", "indoor").lower()
    if not env.startswith("indoor") or "size" in p.constraints and not p.constraints.get(
            "Size / enclosure", "unknown").lower().startswith("unknown"):
        out.append(("enclosure envelope (size, heat, radio, IP)", "enclosure.py bom.json",
                    "required"))
    done = " ".join(" ".join(r.values()) for r in p.sims).lower()
    return [row for row in out if not any(tool in done for tool in _tools(row[1]))]


def _tools(how: str) -> list[str]:
    """'sim_calc.py mosfet|bjt …' -> ['mosfet', 'bjt']; 'enclosure.py …' -> ['enclosure.py']"""
    m = re.match(r"sim_calc\.py ([a-z|]+)", how)
    if m:
        return m.group(1).split("|")
    return [how.split()[0].lower()]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def status(p: Project) -> dict:
    gates = {}
    for g in PHASE_ORDER:
        f = check_gate(p, g)
        gates[g] = "pass" if not any(l == "FAIL" for l, _ in f) else "blocked"
    nxt = next((g for g in PHASE_ORDER if gates[g] != "pass"), None)
    return {"phase": p.phase, "stale": p.stale, "gates": gates, "next_gate": nxt,
            "open_high": [m["title"] for m in p.open_high],
            "unconfirmed_assumptions": [a.get("#") for a in p.assumptions
                                        if a.get("Confirmed?", "").lower() != "yes"],
            "requirements": len(p.requirements), "parts": len(p.parts),
            "simulations": len(p.sims)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="maker-project.md")
    ap.add_argument("--gate", help="P0, P1, P2, P2S, P3, P4, P5")
    ap.add_argument("--suggest-sims", action="store_true")
    ap.add_argument("--bom", help="bom.json for --suggest-sims")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        p = Project(Path(a.file).read_text(encoding="utf-8"))
        bom = json.loads(Path(a.bom).read_text(encoding="utf-8")) if a.bom else None
    except (OSError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if a.suggest_sims:
        rows = suggest_sims(p, bom)
        if a.json:
            print(json.dumps([{"what": w, "how": h, "level": l} for w, h, l in rows], indent=2))
        else:
            print("| # | What | Tool / command | Pass criterion | Result | Status |")
            print("|---|---|---|---|---|---|")
            for i, (w, h, l) in enumerate(rows, len(p.sims) + 1):
                print(f"| S{i} | {w} ({l}) | `{h}` | | | todo |")
            if not rows:
                print("(no simulation triggers: mark P2S n/a with the reason)")
        return 0

    if a.gate:
        f = check_gate(p, a.gate)
        blocked = any(l == "FAIL" for l, _ in f)
        if a.json:
            print(json.dumps({"gate": a.gate.upper(), "pass": not blocked,
                              "findings": [{"level": l, "msg": m} for l, m in f]}, indent=2))
        else:
            for l, m in f:
                print(f"[{l}] {m}")
            print(f"[GATE {a.gate.upper()}] {'✓ pass' if not blocked else '✗ blocked'}")
        return 4 if blocked else 0

    st = status(p)
    if a.json:
        print(json.dumps(st, indent=2))
        return 0
    print(f"Phase: {st['phase']}   next gate: {st['next_gate'] or 'none, all pass'}")
    print("Gates: " + "  ".join(f"{g} {'✓' if s == 'pass' else '·'}" for g, s in st["gates"].items()))
    if st["stale"]:
        print(f"Stale: {', '.join(st['stale'])}")
    if st["open_high"]:
        print(f"Open HIGH mismatches: {'; '.join(st['open_high'])}")
    if st["unconfirmed_assumptions"]:
        print(f"Unconfirmed assumptions: {', '.join(x or '?' for x in st['unconfirmed_assumptions'])}")
    if st["next_gate"]:
        for l, m in check_gate(p, st["next_gate"]):
            print(f"  [{l}] {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
