# Project: Greenhouse monitor

Kept by the agent, readable by the maker. Every skill in the tree reads this file before
asking the maker anything or starting a gate. Rules: the router's `references/flow_rules.md`.

Phase: P2S Simulations
Stale: none
Updated: 2026-12-21

## Checkpoints
| Gate | Status | Evidence / date |
|---|---|---|
| P0 Plan (requirements, constraints, risks, milestones) | pass | check_plan --gate P0, 2026-12-20 |
| P1 Parts | pass | 2026-12-20 |
| P2 Compatibility | pass | check_parts exit 0, 2026-12-21 |
| P2S Simulations | in progress | |
| P3 Wiring confirmed by maker | todo | |
| P4 PU Power-up, board detected | todo | |
| P4 0 Skeleton `[READY]` | todo | |
| P4 1 Bus check | todo | |
| P4 2 Each part | todo | |
| P4 3 Actuators | todo | |
| P4 4 Network | todo | |
| P4 5 Logic | todo | |
| P4 6 Soak / acceptance | todo | |
| P5 Fit check, lid closed | todo | |
| P5 Acceptance inside the enclosure | todo | |

Status: `todo` · `in progress` · `pass` · `fail` · `n/a`.

## Requirements
<!-- Numbered, each with a measurable check. -->
| # | Requirement | Check |
|---|---|---|
| R1 | Air temperature and humidity every 10 min | Within ±0.5 °C / ±3 %RH of a reference thermometer, in the closed box |
| R2 | Pump on when soil is dry | Pump on within 5 s when soil < 30 %, off at 45 % |
| R3 | Runs a season on battery | ≥ 180 days on one 18650 between charges |

## Constraints
- Power source: battery, 1× 18650 3000 mAh, pump from a separate 12 V supply
- Battery life: ≥ 180 days (R3)
- Environment: outdoor_sheltered           <!-- indoor / outdoor_sheltered / outdoor / wet -->
- Size / enclosure: ≤ 150×100×60 mm     <!-- max L×W×H mm, a box the maker owns, mounting -->
- Budget: 40 EUR
- Network: Wi-Fi, 2.4 GHz, 15 m to the router
- Tools / skills: soldering, PETG printer       <!-- soldering, 3D printer, laser cutter, multimeter -->
- Safety: Li-ion 18650                  <!-- mains, Li-ion charging, heat, moving parts -->

## Plan
<!-- Milestones in build order. Each ends at a gate; buy only what that milestone needs. -->
| # | Milestone | Ends at gate | Buy before it | Status |
|---|---|---|---|---|
| 1 | Plan, parts and simulations on paper | P2S | nothing | todo |
| 2 | Breadboard prototype, firmware bring-up | P4 | board + parts for the riskiest requirement | todo |
| 3 | Enclosure and final assembly | P5 | box material, glands, connectors | todo |

## Risks
<!-- What could make the project fail, and how it is checked before money or time is spent. -->
| # | Risk | Kind | Check | Status |
|---|---|---|---|---|
| RS1 | Battery life below 180 days | requirement↔physics | S1 | open |
| RS2 | 12 V pump switched from a 3.3 V pin | part↔board | S2 | open |
| RS3 | Sensor reads the box, not the air | part↔enclosure | enclosure.py envelope | open |
| RS4 | 18650 charging and protection | safety | protected cell + TP4056 with DW01 module, charge outside the box | open |

## Parts
<!-- Exact part numbers and module variants. Reason in a few words. -->
| Part | Exact identity | Supply V | Logic V | Interface / address | Peak mA | Library@version | Reason |
|---|---|---|---|---|---|---|---|
| Board | FireBeetle ESP32-E (DFR0654) | 3.3 | 3.3 | - | 350 | espressif32@6.9 | low sleep current, LiPo charger |
| T/H | SHT31-D breakout | 3.3 | 3.3 | I2C 0x44 | 2 | adafruit/Adafruit SHT31 Library@2.2.2 | accurate, 5 V tolerant |
| Soil | Capacitive soil sensor v1.2 | 3.3 | analog | ADC1 GPIO36 | 5 | builtin | no corrosion |
| Pump switch | AO3400 N-MOSFET + 1N5819 | - | 3.3 | GPIO25 | 800 | builtin | logic-level at 2.5 V |

## Compatibility
<!-- One row per part. Any ✗ needs a fix before wiring. -->
| Part | Logic level | Supply | Power budget | Bus / pins | Library vs core | Fix |
|---|---|---|---|---|---|---|

Power budget: sum of peak currents = ? mA, source can give ? mA → OK / ✗

## Wiring
<!-- Must match include/config.h. Every GND, rail, divider and shifter is its own row. -->
| Part pin | Board pin | Voltage | Note |
|---|---|---|---|

Wired and confirmed by maker: no

## Simulations
<!-- One row per required simulation (circuit-simulation skill). FAIL rows link a mismatch. -->
| # | What | Tool / command | Pass criterion | Result | Status |
|---|---|---|---|---|---|
| S1 | Battery life | `sim_calc.py battery --mah 3000 --active-ma 110 --active-s 4 --period-s 600 --sleep-ma 0.02 --target-days 180` | ≥ 180 d | | todo |
| S2 | Pump MOSFET (AO3400) | `sim_calc.py mosfet --vgs 3.3 --rds-on 33m --rds-spec-vgs 4.5 --vgs-th-max 1.45 --ma 800 --inductive` | Tj < 90 °C, flyback present | 30 °C | PASS |

## Firmware
- Project folder / env:
- Bring-up stage: see Checkpoints
- Acceptance command:
- Last acceptance result:

## Enclosure
<!-- enclosure-design skill; paste enclosure.py --markdown here. -->
- Environment / IP: see Constraints
- Inner / outer size: unknown

Fit check with the lid closed: no
Acceptance re-run inside the enclosure: no

## Assumptions
<!-- Unconfirmed values chosen to keep moving. Confirm or replace at the next checkpoint. -->
| # | Assumption | Why this default | Confirmed? |
|---|---|---|---|
| A1 | Pump draws 800 mA at 12 V | typical 12 V mini diaphragm pump | no |

## Decisions
<!-- Answers from the maker that must not be asked again. -->
| Date | Question | Answer |
|---|---|---|

## Mismatch log
<!-- Severity: HIGH damage risk / blocks the goal (ask before powering) · MED unreliable · LOW note.
     Open HIGH entries block the next gate. Copy the block below per mismatch. -->

### M1 — DHT22 swapped for SHT31
- **Severity:** LOW
- **Kind:** part↔board
- **Found at:** gate P2, 2026-12-21
- **What disagrees:** DHT22 blocking read vs. 4 s wake window
- **Evidence:** check_parts.py WARN timing
- **Options:** 1) SHT31-D (recommended) 2) keep DHT22
- **Decision:** 1, agent, 2026-12-21
- **Status:** fixed (evidence: check_parts exit 0)
- **Stale:** none
