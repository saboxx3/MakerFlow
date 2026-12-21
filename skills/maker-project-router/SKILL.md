---
name: maker-project-router
description: >-
  Entry point for building a microcontroller project (Arduino, ESP32, ESP8266, RP2040, STM32)
  from an idea to a working, boxed device. Finds which phase the maker is in (planning, part
  selection, compatibility check, simulation, wiring, firmware/debug, enclosure), keeps one
  shared project file so plan, parts, simulations, wiring, code and case never disagree, and
  hands off to the right branch skill. Use when the user wants to build, plan or continue a
  maker/electronics project, asks "which parts do I need", "will these work together", "do I
  need to simulate this", "how do I wire this", "what case should I make", changes a part
  mid-project, or when it is unclear which phase a microcontroller task belongs to.
---

# Maker Project Router

Most failed maker projects are not code bugs. They are **decisions made in one phase that
the next phase never heard about**: a 5 V sensor picked for a 3.3 V board, a pin chosen in the
wiring that the firmware does not use, a servo added after the power budget was done.
This skill prevents that. It does three things:

1. **Finds the phase** the maker is in and sends the work to the right branch skill.
2. **Keeps one source of truth**, `maker-project.md` in the project folder, that every phase
   reads before it acts and writes when it decides something.
3. **Guards the gates** between phases, and walks back when evidence shows an earlier
   decision was wrong, so the maker stays in flow instead of debugging the wrong layer.

## The tree

| Phase | Goal | Branch skill | Gate to leave the phase |
|---|---|---|---|
| P0 Plan | What the device must do, measurably; constraints, risks, milestones, buying waves | `project-planning` | `check_plan.py --gate P0` passes: every requirement has a check, power and environment known, every risk has a check |
| P1 Part selection | Exact board and part numbers | `part-selection` | Every requirement covered by a named part |
| P2 Compatibility | Prove the parts work together | `compatibility-check` | Every row of the compatibility matrix is OK or has a fix |
| P2S Simulations | Prove the risky circuits and logic before buying or wiring | `circuit-simulation` | Every required simulation PASS (or `n/a` with a reason) |
| P3 Wiring | Pin map the maker can wire from | `wiring-plan` *(planned)* | Wiring table checked against pin safety, maker confirms wired |
| P4 Firmware & debug | Code proven on real hardware | `arduino-iot-debug` | Power-up, bring-up stages 0–6, acceptance run passes every requirement |
| P5 Enclosure & assembly | A case that fits, breathes, seals and doesn't fool the sensors | `enclosure-design` | Fit check done, acceptance passes again inside the closed box |

`project-planning/scripts/check_plan.py maker-project.md` prints the phase, every gate's state
and what blocks the next one; any skill can run it before asking the maker anything.

Installed as a plugin, the branch skills are named `agent-skill-for-makers:<name>`.
If a planned branch skill is not installed, use the **fallback checklist** for that phase
below. Do not skip the phase.

## Step 1: Load or create the project file

Before anything else, look for `maker-project.md` in the project folder (or the folder the
user named).

- **Found:** read it, or run `check_plan.py` on it. The `Phase` line, the `Stale` list and
  the Checkpoints table tell you where to resume.
- **Not found, new project:** copy `<SKILL>/assets/maker-project.template.md` to
  `maker-project.md` and fill in what the user already said.
- **Not found, project already exists** (a `platformio.ini`, a sketch, a parts list): build the
  file from what exists, mark every section you inferred with `(inferred)`, and ask the user to
  confirm only the inferred lines that matter for the current task.

`<SKILL>` = the directory containing this file.

## Step 2: Route

Decide the phase from the **user's message first**, then from the **file's state**.

| The user says or shows | Route to |
|---|---|
| An idea, "I want to build…", "how should I plan this", "what do I buy first", no parts yet | P0 (`project-planning`), then P1 |
| "Where are we?", returning after a break | `check_plan.py`, then the next gate it names |
| "Which sensor/board/motor should I use?", comparing parts | P1 |
| "Will X work with Y?", a parts list to review, a new part added | P2 |
| "Do I need to simulate…", divider/transistor/regulator/battery-life questions, Wokwi, Tinkercad, Falstad, LTspice | P2S (`circuit-simulation`) |
| "How do I connect…", pin questions, a schematic | P3 (after the gate check below) |
| Code, compile/upload errors, serial output, crashes, "it doesn't work" | P4 (`arduino-iot-debug`) |
| Case, box, housing, 3D print/laser cut a case, mounting outdoors, readings wrong once boxed | P5 (`enclosure-design`); early envelope check if still in P0/P1 |
| Changing or replacing a part at any time | P2 for that part, P2S if a required simulation used it, then mark downstream stale |

**Gate check before routing forward.** If the user jumps ahead (asks for wiring with no
compatibility check, or for code with no wiring table), do not refuse and do not lecture.
Run the missing gate quickly yourself, for the parts involved only, and say in one line what
you checked: "Quick check first: the HC-SR04 echo pin outputs 5 V, so it needs a divider on the
ESP32. Here is the wiring with that included." Flow over ceremony.

**Debug requests skip the gate**, because the hardware already exists. But open the project file
first: if the symptom matches a known mismatch (see "Walking back"), say so before touching code.

## Step 3: Hand off

When handing to a branch skill, pass the relevant slice of `maker-project.md`, not the whole
conversation: requirements, parts with exact part numbers, the pin map, and open issues.
When the branch finishes, write its decisions back to the file **before** answering the user.

## Writing to the project file

The file is the contract between phases. Rules:

- **Exact identities only.** "ESP32-WROOM-32 DevKit V1 30-pin", "BME280 (purple 6-pin, 3.3 V)",
  not "ESP32" and "temperature sensor". If the user does not know, write `unknown` and ask.
- **Every decision gets a reason** in a few words ("GPIO25: not a strapping pin, has DAC").
- **One pin map.** The wiring table in the file and `include/config.h` must match. When either
  changes, update the other in the same step.
- **Changing a part invalidates downstream work.** When a part changes, add every affected
  section to the `Stale` list (compatibility rows, simulations that used the part, wiring
  rows, firmware driver, enclosure size/openings, acceptance checks). A stale section must be redone before its phase gate counts as passed.
- **Log mismatches.** When any two things the plan relies on disagree (part↔part, part↔board,
  part↔library, plan↔evidence, plan↔simulation, part↔enclosure, requirement↔physics,
  maker↔agent), add an entry to
  `Mismatch log` in the template's format: severity, where it was found, what disagrees,
  evidence, options with one recommended, the decision and who made it, status. Procedure:
  `references/flow_rules.md` §5.
- **Keep the checkpoints current.** Update the `Checkpoints` table when a gate passes or fails;
  it is where a later session resumes.

## Walking back

Evidence from a later phase can prove an earlier decision wrong. Route back instead of
patching around it in code.

| Evidence (usually from P4) | Likely wrong decision | Walk back to |
|---|---|---|
| Brownout resets, reboots when a motor/relay/LED strip turns on | Power budget | P2 (power rows) |
| I2C device not found, address clash | Part variant or address | P2, then P3 |
| Readings stuck, 0, or 85 °C/NaN | Wrong part variant or library | P1 or P2 |
| Board won't boot with a part connected | Strapping pin in wiring | P3 |
| Part gets hot, magic smoke, erratic logic levels | Voltage level mismatch | P2 (stop, tell the user to unplug first) |
| Library won't compile for this board/core | Part/library choice vs. platform | P1 or P2 |
| Bench measurement contradicts a simulation (battery drains faster, regulator hotter, divider level wrong) | Simulation inputs (datasheet "typical" vs. real module) | P2S with measured values, then P1 if the fix is a part |
| Simulation FAIL that only a different part fixes (MOSFET not logic-level, battery life impossible) | Part choice or requirement | P1, or P0 if the requirement must change (maker decides) |
| Sensor reads wrong only inside the box, Wi-Fi weaker in the box | Enclosure layout or material | P5; P1 if the board/sensor must change |
| Parts don't fit the box the maker owns | Size constraint ignored at planning | P0 constraint → P1 smaller parts, or P5 bigger box |

Tell the user in one sentence why you are going back, fix the decision in the file, mark
downstream stale, then continue forward.

## Keeping the maker in flow

Full rules, shared by every skill in the tree: `references/flow_rules.md`. Read it at the start
of any project or long session. In short:

- **Decide** what is reversible or checkable by you; **assume** cheap unknowns and log them in
  `Assumptions`; **ask** (at most 3 questions in one message, each with a default, e.g. "if you
  don't know, I'll assume a 5 V 2 A USB adapter") only for physical facts, damage risk,
  irreversible steps, credentials and requirement changes. Never re-ask what `Decisions` holds.
- **End every reply with one next step:** `Next / Expect / Tell me`: one action, what should
  be seen, what to report back.
- **Mismatches** get a severity: open `HIGH` (damage risk or blocks the goal) blocks the next
  gate; `MED` gets a proposed fix while other work continues; `LOW` is noted for acceptance.
- **Show progress** with one `[GATE …] ✓ evidence` line per passed gate and, when the phase
  changes, the phase table, one line per phase with ✓ / current / next, when the
  phase changes. Not every message.
- **Safety stops are the only hard stops:** mains voltage, Li-ion charging, anything that
  can burn. For those, say clearly what must not be done before giving any wiring.
- **Never claim a phase is done without its gate.** P4 in particular is done only when
  `arduino-iot-debug` reports a passing acceptance run, and the project is done only when
  P5 repeats it inside the closed enclosure (or the maker decides there is no enclosure:
  record it in Decisions and mark P5 `n/a`).
- **Simulations are not bench evidence.** A green Wokwi run proves pin map and logic only;
  a calculated margin proves the design on paper. Both must be confirmed in P4.

## Fallback checklists (when a branch skill is not installed)

### P0: Plan
Numbered requirements with a measurable check each; Constraints (power source, battery life,
environment, size, budget, tools, safety) with nothing that changes parts left `unknown`;
Risks with how each is checked before buying; milestones in build order, riskiest requirement
first, buying in waves.

### P1: Part selection
For each requirement, pick one part and record in the file: exact part number and module
variant, supply voltage, logic level, interface (I2C/SPI/UART/analog/digital/PWM), I2C address,
typical and peak current, the Arduino/PlatformIO library you will use and that it supports the
chosen board's core. Prefer parts that are common, 3.3 V-native for 3.3 V boards, and have a
maintained library. Give at most two options when the choice affects cost or difficulty.

### P2: Compatibility check
Build a matrix, one row per part, and check each column. Any ✗ needs a fix (level shifter,
divider, separate supply, different pin, different part) before P3.

| Check | What goes wrong if skipped |
|---|---|
| Logic level: part output into a 3.3 V board is ≤ 3.3 V | Damaged GPIO (ESP32 is not 5 V tolerant) |
| Logic level: 3.3 V output is a valid HIGH for a 5 V part | Relay/driver does nothing |
| Supply: part's VCC range includes the rail you give it | Part dead or unreliable |
| Power budget: sum of peak currents vs. the source and the board's regulator | Brownouts, resets |
| Inductive loads (motors, relays, solenoids) have a driver and flyback diode | Resets, damaged pins |
| Bus conflicts: duplicate I2C addresses, SPI CS pins, one hardware UART used by USB | Devices not found, garbled data |
| Pin count and pin types (ADC, PWM, interrupts, ADC2 vs Wi-Fi on ESP32) | No free pin, readings fail when Wi-Fi on |
| Library supports the board and core version | Compile errors, runtime crashes |
| Timing: blocking libraries (DHT, some displays) vs. the loop's timing needs | Missed events, watchdog resets |

### P2S: Simulations
Required before buying or wiring when the project has: a resistor divider into a 3.3 V pin
(worst case with 5 % resistors ≤ max input), a transistor/MOSFET switching a load (logic-level
gate drive, heat, flyback diode), a linear regulator over ~150 mA (P = ΔV × I, Tj < 100 °C),
battery power (average current × time vs. the battery-life requirement, 0.8 derating), more
than 3 I2C modules or long wires (pull-up rise time). Firmware logic can be tried in Wokwi
before parts arrive; it does not prove anything electrical.

### P3: Wiring
Use the wiring table format and pin rules from the `arduino-iot-debug` skill
(`references/project_development.md` §2 and `references/esp32_pinout_safety.md`). Include
every GND, every supply rail, and any divider/level shifter as its own row. Ask the user to
confirm when it is wired, then hand to P4.

### P5: Enclosure
Size from the measured modules plus 4 mm gaps and room for cables; heat inside vs. the
material (PLA ≤ 50 °C); temperature/humidity sensors in their own vented chamber or outside;
antenna at a plastic wall; outdoor: glands at the bottom, drip loops, membrane vent; USB
reachable for reflashing. Gate: fit check, then the acceptance run again with the lid closed.
