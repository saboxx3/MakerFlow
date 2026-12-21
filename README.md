# Agent Skill for Makers

A skill tree for AI coding agents (**Claude Code**, **Antigravity**, **Cursor**, …) that helps
makers take a microcontroller project (Arduino, ESP32, ESP8266, RP2040, STM32) from an idea to a
verified, boxed device, without the usual mismatches between phases: a 5 V part on a 3.3 V
board, a battery that lasts 70 days instead of a year, a pin map that differs between the
wiring and the code, a motor added after the power budget, a humidity sensor that reads the
regulator's heat once it is in the case.

## The tree

```
maker-project-router            root: finds the phase, keeps maker-project.md, guards the gates, flow rules
├── project-planning            P0: requirements, constraints, risks, milestones, buying waves (check_plan.py)
├── part-selection              P1: exact boards and parts
├── compatibility-check         P2: levels, power, buses, libraries (check_parts.py)
├── circuit-simulation          P2S: required simulations before buying/wiring (sim_calc.py, wokwi_project.py)
├── wiring-plan                 P3: pin map the maker can wire from (planned, fallback in router)
├── arduino-iot-debug           P4: power-up, build, flash, capture, debug, acceptance
└── enclosure-design            P5: case size, heat, sensors, radio, IP, OpenSCAD box (enclosure.py)
```

Every phase reads and writes one file in the project folder, `maker-project.md`
(template: `skills/maker-project-router/assets/maker-project.template.md`). When a part changes,
the router marks the affected compatibility, simulation, wiring, firmware and enclosure sections
stale. When debugging shows an earlier decision was wrong (brownouts, address clash, strapping
pin, a bench value that contradicts a simulation, a sensor that only reads wrong in the box),
the router walks back to that phase instead of patching around it in code.

The tools all read the same `bom.json`, so the pins in the wiring table, the Wokwi
`diagram.json` and the enclosure layout come from one source:

| Tool | Does |
|---|---|
| `project-planning/scripts/check_plan.py` | Where the project stands, what blocks the next gate, which simulations the plan needs |
| `compatibility-check/scripts/check_parts.py` | Logic levels, power budget, buses, pins, libraries; writes the Parts/Compatibility/Wiring tables |
| `circuit-simulation/scripts/sim_calc.py` | Divider, LED, LDO heat, battery life, RC, MOSFET, BJT, I2C pull-up checks with worst case |
| `circuit-simulation/scripts/wokwi_project.py` | `diagram.json` + `wokwi.toml` from the checked BOM, with a coverage report |
| `enclosure-design/scripts/enclosure.py` | Box size, heat rise and vents, sensor/radio/IP checks, parametric OpenSCAD box + lid, and `--geometry model.json` for modelling in any CAD/MCP tool (`references/modelleme-kılavuzu.md`) |

`skills/maker-project-router/references/flow_rules.md` holds the rules every skill follows to
keep the maker building: decide / assume / ask (at most 3 questions, each with a default), one
`Next / Expect / Tell me` step at the end of every reply, evidence-based gates, and mismatch
entries with HIGH / MED / LOW severity where an open HIGH blocks the next gate.

## Layout
```
.claude-plugin/plugin.json        plugin manifest (agent-skill-for-makers)
.claude-plugin/marketplace.json   lets this repo be added as a marketplace
skills/maker-project-router/      root router skill, flow rules, project file template
skills/project-planning/          phase 0: planning stages, check_plan.py, example project file, tests
skills/part-selection/            phase 1: board and part choice, avoid list
skills/compatibility-check/       phase 2: check_parts.py, parts/boards catalog, tests
skills/circuit-simulation/        phase 2S: sim_calc.py, wokwi_project.py, simulation guide, tests
skills/arduino-iot-debug/         phase 4: closed-loop firmware/debug skill (scripts, references, tests)
skills/enclosure-design/          phase 5: enclosure.py, enclosure guide, example, tests
```

## Installation
**Claude Code (plugin, recommended):**
```
/plugin marketplace add saboxx3/agent-skill-for-makers
/plugin install agent-skill-for-makers@saboxx3-maker
```

**Single skills / other agents:** copy each folder under `skills/` into the agent's skills
directory (e.g. `~/.claude/skills/<name>` or `~/.gemini/config/skills/<name>`). Install the
router together with `arduino-iot-debug`; the router refers to it for Phase 3 pin rules and
Phase 4. `circuit-simulation`, `enclosure-design` and `project-planning`'s tools import
`compatibility-check/scripts/check_parts.py`, so keep the `skills/` folders side by side.

## Tests
```
python -m unittest discover -s skills/arduino-iot-debug/tests -v
python -m unittest discover -s skills/compatibility-check/tests -v
python -m unittest discover -s skills/project-planning/tests -v
python -m unittest discover -s skills/circuit-simulation/tests -v
python -m unittest discover -s skills/enclosure-design/tests -v
```

## License
MIT
