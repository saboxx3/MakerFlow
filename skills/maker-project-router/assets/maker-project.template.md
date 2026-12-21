# Project: <name>

Kept by the agent, readable by the maker. Every skill in the tree reads this file before
asking the maker anything or starting a gate. Rules: the router's `references/flow_rules.md`.

Phase: P0 Plan
Stale: none
Updated: <date>

## Checkpoints
| Gate | Status | Evidence / date |
|---|---|---|
| P0 Plan (requirements, constraints, risks, milestones) | todo | |
| P1 Parts | todo | |
| P2 Compatibility | todo | |
| P2S Simulations | todo | |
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
| R1 | | |

## Constraints
- Power source: unknown
- Battery life: n/a
- Environment: indoor            <!-- indoor / outdoor_sheltered / outdoor / wet -->
- Size / enclosure: unknown      <!-- max L×W×H mm, a box the maker owns, mounting -->
- Budget: unknown
- Network: none
- Tools / skills: unknown        <!-- soldering, 3D printer, laser cutter, multimeter -->
- Safety: none                   <!-- mains, Li-ion charging, heat, moving parts -->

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
| RS1 | | | | open |

## Parts
<!-- Exact part numbers and module variants. Reason in a few words. -->
| Part | Exact identity | Supply V | Logic V | Interface / address | Peak mA | Library@version | Reason |
|---|---|---|---|---|---|---|---|
| Board | | | | | | | |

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
| S1 | | | | | todo |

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
| A1 | | | no |

## Decisions
<!-- Answers from the maker that must not be asked again. -->
| Date | Question | Answer |
|---|---|---|

## Mismatch log
<!-- Severity: HIGH damage risk / blocks the goal (ask before powering) · MED unreliable · LOW note.
     Open HIGH entries block the next gate. Copy the block below per mismatch. -->

### M1 — <short title>
- **Severity:** HIGH / MED / LOW
- **Kind:** part↔part / part↔board / part↔library / plan↔evidence / plan↔simulation / part↔enclosure / requirement↔physics / maker↔agent
- **Found at:** gate <x>, <date>
- **What disagrees:** <thing A says …> vs <thing B says …>
- **Evidence:** <datasheet line, capture line, scan result, maker's observation>
- **Options:** 1) <cheapest fix, cost> (recommended) 2) <…> 3) <…>
- **Decision:** <option, decided by maker/agent, date>
- **Status:** open / fixed (evidence: <capture line>) / accepted risk
- **Stale:** <sections this invalidated>
