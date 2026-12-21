# Project: <name>

Kept by the agent, readable by the maker. Every skill in the tree reads this file before
asking the maker anything or starting a gate. Rules: the router's `references/flow_rules.md`.

Phase: P0 Idea
Stale: none
Updated: <date>

## Checkpoints
| Gate | Status | Evidence / date |
|---|---|---|
| P0 Requirements | todo | |
| P1 Parts | todo | |
| P2 Compatibility | todo | |
| P3 Wiring confirmed by maker | todo | |
| P4 PU Power-up, board detected | todo | |
| P4 0 Skeleton `[READY]` | todo | |
| P4 1 Bus check | todo | |
| P4 2 Each part | todo | |
| P4 3 Actuators | todo | |
| P4 4 Network | todo | |
| P4 5 Logic | todo | |
| P4 6 Soak / acceptance | todo | |

Status: `todo` · `in progress` · `pass` · `fail` · `n/a`.

## Requirements
<!-- Numbered, each with a measurable check. -->
| # | Requirement | Check |
|---|---|---|
| R1 | | |

## Constraints
- Power source: unknown
- Budget / size / battery life: unknown
- Network: none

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

## Firmware
- Project folder / env:
- Bring-up stage: see Checkpoints
- Acceptance command:
- Last acceptance result:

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
- **Kind:** part↔part / part↔board / part↔library / plan↔evidence / requirement↔physics / maker↔agent
- **Found at:** gate <x>, <date>
- **What disagrees:** <thing A says …> vs <thing B says …>
- **Evidence:** <datasheet line, capture line, scan result, maker's observation>
- **Options:** 1) <cheapest fix, cost> (recommended) 2) <…> 3) <…>
- **Decision:** <option, decided by maker/agent, date>
- **Status:** open / fixed (evidence: <capture line>) / accepted risk
- **Stale:** <sections this invalidated>
