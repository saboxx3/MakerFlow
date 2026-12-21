# Maker project skills

A skill tree for AI coding agents (**Claude Code**, **Antigravity**, **Cursor**, …) that helps
makers take a microcontroller project (Arduino, ESP32, ESP8266, RP2040, STM32) from an idea to a
verified device, without the usual mismatches between phases: a 5 V part on a 3.3 V board, a
pin map that differs between the wiring and the code, a motor added after the power budget.

## The tree

```
maker-project-router            root: finds the phase, keeps maker-project.md, guards the gates
├── part-selection              phase 1: exact boards and parts          (planned, fallback in router)
├── compatibility-check         phase 2: levels, power, buses, libraries (planned, fallback in router)
├── wiring-plan                 phase 3: pin map the maker can wire from (planned, fallback in router)
└── arduino-iot-debug           phase 4: build, flash, capture, debug, acceptance
```

Every phase reads and writes one file in the project folder, `maker-project.md`
(template: `skills/maker-project-router/assets/maker-project.template.md`). When a part changes,
the router marks the affected compatibility, wiring and firmware sections stale. When debugging
shows an earlier decision was wrong (brownouts, address clash, strapping pin), the router walks
back to that phase instead of patching around it in code.

## Layout
```
.claude-plugin/plugin.json        plugin manifest (maker-project-skills)
.claude-plugin/marketplace.json   lets this repo be added as a marketplace
skills/maker-project-router/      root router skill + project file template
skills/arduino-iot-debug/         closed-loop firmware/debug skill (scripts, references, tests)
```

## Installation
**Claude Code (plugin, recommended):**
```
/plugin marketplace add saboxx3/arduino-iot-debug-skill
/plugin install maker-project-skills@saboxx3-maker
```

**Single skills / other agents:** copy each folder under `skills/` into the agent's skills
directory (e.g. `~/.claude/skills/<name>` or `~/.gemini/config/skills/<name>`). Install the
router together with `arduino-iot-debug`; the router refers to it for Phase 3 pin rules and
Phase 4.

## Tests
```
cd skills/arduino-iot-debug
python -m unittest discover -s tests -v
```

## License
MIT
