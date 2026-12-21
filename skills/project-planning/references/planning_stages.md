# Planning stages

The whole life of a maker project, what each phase produces in `maker-project.md`, and how
to fill the planning sections well. Phases P1–P5 have their own skills; this file is the
map.

## Contents
1. The project lifecycle
2. Stage 1: requirements
3. Stage 2: constraints
4. Stage 3: risks and required checks
5. Stage 4: milestones and buying waves
6. Worked example
7. Re-planning

---

## 1. The project lifecycle

| Phase | Skill | Produces | Gate (evidence) | Typical buy |
|---|---|---|---|---|
| P0 Plan | `project-planning` | Requirements, Constraints, Risks, Plan | `check_plan.py --gate P0` exit 0 | nothing |
| P1 Parts | `part-selection` | Parts with exact identities | every requirement → named part | nothing yet |
| P2 Compatibility | `compatibility-check` | Compatibility, power budget, pin map draft | `check_parts.py` exit 0, no open HIGH | nothing yet |
| P2S Simulations | `circuit-simulation` | Simulations table, values for dividers/transistors | every required row PASS | **wave 1**: board + parts for the riskiest requirement |
| P3 Wiring | router fallback / `arduino-iot-debug` pin rules | Wiring table = `config.h` | maker confirms wired | wave 2: rest of the parts |
| P4 Firmware & debug | `arduino-iot-debug` | Firmware, bring-up stages, acceptance | acceptance run passes | – |
| P5 Enclosure & assembly | `enclosure-design` | Enclosure section, SCAD/cut files | fit check + acceptance in the closed box | wave 3: box material, glands, connectors |
| Field test | router | Notes, Mismatch log entries from real use | requirements hold for the agreed time | spares |

An early **envelope check** (`enclosure.py`) belongs in P0/P1 whenever environment, size or
battery life constrain the parts.

## 2. Stage 1: requirements

A requirement says what the device does; its check says how we'll know.

| Vague | Usable requirement | Check |
|---|---|---|
| Measures temperature | R1 Air temperature every 10 min | ±0.5 °C vs. a reference, in the closed box |
| Long battery life | R3 Runs on one 18650 | ≥ 180 days between charges (simulated S1, then logged for 7 days) |
| Waters the plants | R2 Pump on when soil is dry | On within 5 s below 30 %, off at 45 % |
| Shows the data | R4 Values on a display | Readable at 1 m, updates ≤ 2 s after a reading |
| Sends to phone | R5 Values on the phone | Visible in the app ≤ 30 s after the reading, retries after Wi-Fi loss |

Keep 3–7. The acceptance run in P4 (and again in P5 inside the box) executes exactly these
checks, so write them so a serial log or a measurement can prove them.

## 3. Stage 2: constraints

| Constraint | Why it changes parts | Default if the maker doesn't know |
|---|---|---|
| Power source | 3.3 V vs 5 V parts, regulator, sleep current, board choice | USB 5 V 1 A adapter |
| Battery life | Board with low sleep current, sleep strategy, battery size | n/a unless on battery |
| Environment | Sensor type, enclosure material, IP rating, glands | indoor |
| Size / enclosure | Board size, display, battery format | none |
| Budget | Module choice | moderate hobby budget, common modules |
| Network | Board radio, antenna, range | none, or Wi-Fi at home |
| Tools / skills | Soldering vs. Dupont, printing vs. stock box | breadboard + Dupont, no printer |
| Safety | Mains, Li-ion, heat, moving parts | none |

Log every default in Assumptions with `[ASSUME]` and confirm it at the next checkpoint.

## 4. Stage 3: risks and required checks

Typical risks and how they are checked **before** buying:

| Risk | Kind | Check |
|---|---|---|
| Battery doesn't last | requirement↔physics | `sim_calc.py battery` (S-row) |
| 5 V module on a 3.3 V board | part↔board | `check_parts.py` (P2) + `sim_calc.py divider` if a divider is the fix |
| Motor/pump/relay resets the board | part↔board | power budget in P2, `sim_calc.py mosfet/bjt`, separate supply |
| Regulator overheats | requirement↔physics | `sim_calc.py ldo --ambient <box temp>` |
| Library doesn't support the board | part↔library | `check_parts.py` library column |
| Sensor reads the box, not the air | part↔enclosure | `enclosure.py` envelope check |
| Wi-Fi too weak at the install spot | requirement↔physics | ask: RSSI with a phone at the spot; plan an external antenna if < −75 dBm |
| Logic/thresholds wrong | plan↔simulation | Wokwi run of the firmware (`wokwi_project.py`) |
| Mains / Li-ion | safety | certified module / protected cell + proper charger, stated plainly |

`check_plan.py --suggest-sims` reads Parts, Constraints, Requirements (and `bom.json`) and
prints the simulation rows these imply, skipping ones already in the table.

## 5. Stage 4: milestones and buying waves

- **Riskiest first**: the first breadboard milestone proves the requirement with the biggest
  unknown (the pump switching, the battery life measurement, the radio range), not the easy
  display.
- **Buy in waves** matched to milestones; parts for later milestones wait until earlier gates
  pass (a failed simulation often changes them).
- **Each milestone ends at a gate** from the lifecycle table; a milestone without a gate
  can't be called done.
- **Order spares** of cheap fragile parts (sensors, MOSFETs) in wave 1 if shipping is slow.

## 6. Worked example

`examples/maker-project.example.md` is a greenhouse monitor at P2S: three requirements with
checks, constraints filled (battery + outdoor sheltered), four risks each pointing to its
check, two simulations (one still todo), and a closed mismatch. Run:

```
python scripts/check_plan.py examples/maker-project.example.md
python scripts/check_plan.py examples/maker-project.example.md --gate P2S
python scripts/check_plan.py examples/maker-project.example.md --suggest-sims
```

## 7. Re-planning

The plan changes only when evidence or the maker says so:
- **A gate fails in a way that changes a requirement** (battery life impossible with Wi-Fi
  every minute): Mismatch log entry `requirement↔physics`, offer options (longer interval,
  bigger battery, solar, mains power), the maker decides, record in Decisions, mark dependent
  sections `Stale`.
- **The maker adds a feature**: it becomes `R<n>` with a check; run P1–P2S for the new parts
  only; the earlier passed gates stay passed unless the power budget or pins change.
