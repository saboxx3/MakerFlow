---
name: project-planning
description: >-
  Turns a maker's idea for a microcontroller project (Arduino, ESP32, ESP8266, Raspberry Pi
  Pico) into a plan before any part is chosen: measurable requirements, constraints (power,
  battery life, environment, size, budget, tools, safety), a risk list with how each risk is
  checked (which simulations are required), and milestones with buying waves so nothing is
  bought before it is proven. Also reports where an existing project stands and what blocks
  its next gate. Use when the user has an idea or says "I want to build…", asks how to plan or
  start a project, what order to do things in, what to buy first, or "where are we" on a
  project with a maker-project.md.
---

# Project Planning

Most mismatches in a maker project are planted in the first ten minutes: a "battery
powered" device with no battery-life number, an outdoor sensor nobody planned a box for, a
pump that nobody noticed needs 12 V. Planning makes those visible while they cost nothing.
It must stay short: a plan the maker reads in one minute, not a document.

`<SKILL>` = the directory containing this file. Phase in the tree: **P0 Plan** (the router's
first phase). Shared rules: the router's `references/flow_rules.md`. Stage-by-stage detail:
`references/planning_stages.md`.

## Workflow

1. **Load or create** `maker-project.md` (router Step 1). If it exists, run
   `python <SKILL>/scripts/check_plan.py maker-project.md` first: it prints the phase, the next
   gate and what blocks it, so you resume instead of re-asking.
2. **Requirements** (stage 1): turn the idea into numbered requirements `R1…`, each with a
   **check that has a number or a pass condition** ("within ±0.5 °C of a reference", "pump on
   within 5 s when soil < 30 %"). Three to seven is typical. Anything the maker "would like"
   but doesn't need goes in a `Later` line, not in R.
3. **Constraints** (stage 2): fill every Constraints line. Ask only what changes the parts,
   at most 3 questions with defaults (flow rules §2): power source and battery life,
   environment (indoor / sheltered / outdoor / wet), size or an existing box. Budget, tools
   and network can be assumed and logged in Assumptions. `Power source` and `Environment` must
   not stay `unknown`: ask or assume.
4. **Risks** (stage 3): list what could make the project fail, each with a kind (the
   mismatch kinds) and **how it is checked before money is spent**: a simulation (`S<n>`, see
   the trigger table in the `circuit-simulation` skill), an envelope check
   (`enclosure-design`), a datasheet lookup, or a question for the maker. Run
   `check_plan.py maker-project.md --suggest-sims [--bom bom.json]` to get the simulation rows
   the plan implies, and paste them into `Simulations`.
5. **Safety** (part of stage 3): mains voltage, Li-ion charging, heat, moving parts. Each gets
   a Risks row of kind `safety` with its handling (certified module, protected cell,
   enclosure). If mains is involved, say plainly what must not be done before anything else.
6. **Milestones and buying waves** (stage 4): fill the `Plan` table. Default build order:
   1) paper (parts, compatibility, simulations) → 2) breadboard prototype of the **riskiest
   requirement first** → 3) full bench firmware → 4) enclosure and final assembly →
   5) field test. Each milestone ends at a gate and says what to buy before it. Buy the board
   and the parts for the riskiest requirement first; the enclosure material last.
7. **Gate P0:** `check_plan.py maker-project.md --gate P0` exits 0 (no FAIL). Show the maker
   the plan in one short message (requirements, the 2–3 biggest risks and how they're checked,
   the first purchase), then hand to `part-selection` (P1).

## Where-are-we mode

When the maker returns to a project or asks "what's next":
`python <SKILL>/scripts/check_plan.py maker-project.md` → phase, gates, stale sections, open HIGH
mismatches, unconfirmed assumptions, and what blocks the next gate. Answer from that in
three lines plus a `Next / Expect / Tell me` block. Use `--gate <P0…P5>` to check one gate
(exit 4 = blocked) and `--json` for other skills.

## Writing to the project file

Sections this skill owns: Requirements, Constraints, Plan, Risks (and the first Simulations
rows). Changing a requirement later is a **maker decision**: record it in Decisions, add a
Mismatch log entry (kind `maker↔agent` or `requirement↔physics`), and mark the parts,
simulations and acceptance checks that depended on it `Stale`.

## Anti-patterns

- A plan longer than the project: more than ~7 requirements or ~8 risks for a hobby build.
- Requirements without numbers ("accurate", "long battery life", "fast").
- Buying everything at once before the riskiest part is proven on a breadboard.
- Planning the enclosure after the electronics are soldered.
- Re-planning on every message: the plan changes only through a Decision or a mismatch.
