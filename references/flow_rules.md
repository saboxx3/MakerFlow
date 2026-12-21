# Flow Rules (shared by every skill in the tree)

Goal: keep the maker **building**, not reading or answering. The agent cannot see the bench,
so it needs the maker's eyes and hands; spend them only where nothing else works, and always
leave the maker with one clear thing to do next.

These rules apply to every phase: idea → part choice → wiring → bring-up → debugging →
acceptance. Skills in this repo link here instead of restating them.

## Contents
1. Ask or decide
2. How to ask
3. The next-step block
4. Bring-up checkpoints (gates)
5. Mismatches: detect, log, resolve
6. Anti-patterns

---

## 1. Ask or decide

Sort every open question into one of three buckets **before** writing to the maker.

| Bucket | When | What the agent does |
|---|---|---|
| **Decide** | Reversible, the agent can verify it itself, or there is a safe standard answer. | Do it. Mention it in one line only if it changes what the maker sees. |
| **Assume** | Unknown, but cheap to be wrong about and will show up in evidence soon. | Pick the most likely value, mark it `[ASSUME]`, write it to the log (§5), keep working. Confirm or drop it at the next checkpoint. |
| **Ask** | The agent cannot observe it, being wrong can damage hardware or money, or it changes what the maker wants. | `[ASK USER]` (§2). Meanwhile do any work that doesn't depend on the answer. |

**Decide** (examples): library and its pinned version, code structure, baud rate, timer
intervals, debug prints, which free safe GPIO to use (shown in the wiring table before wiring),
retry/backoff values, trying both I2C addresses of a part.

**Assume** (examples): DevKit variant when only "ESP32" was said and the build doesn't depend on
it, I2C address 0x76 vs 0x77, sensor read interval, "indoor" value ranges for acceptance checks.

**Always ask** — never decide or assume:
- Anything physical: what is wired where, what LEDs do, what powers the board and the loads,
  which exact module is on the bench (BME280 vs BMP280, 3.3 V vs 5 V relay board).
- Anything that can damage parts or the maker: voltage levels between parts, load current,
  mains voltage, batteries/LiPo charging, heat.
- Irreversible or outside the bench: erase flash/NVS, eFuses, fuses/bootloader, OTA to a deployed
  device, buying or substituting a part.
- Credentials, server addresses, and anything that changes a requirement or its pass range.

If an answer can be found by the agent (datasheet, pinout reference, build output, serial
capture, I2C scan), find it instead of asking.

## 2. How to ask

- **One message, at most 3 questions.** More open questions → ask the 3 that block the most
  work now; keep the rest as `[ASSUME]` entries.
- **Each question has a default and a reason**, so "ok" is a full answer:
  `Is the relay board 5 V or 3.3 V? (I'll assume 5 V — the blue "SRD-05VDC" ones are) — this
  decides whether GPIO26 can drive it directly.`
- **Multiple choice beats open text.** Offer 2–4 options the maker can answer with a number.
- **Ask for observations, not diagnoses:** "What does the red LED on the module do: off / on /
  blinking?" not "Is the module powered correctly?"
- **Never re-ask** something already in the log (§5). Read the log before asking.
- **Don't block on the answer.** Continue with independent work (code, compile check, wiring
  table for the other parts) and say so in one line.

## 3. The next-step block

Every reply to the maker ends with exactly one next step, in this shape (≤ 4 lines):

```
Next: <one action, who does it>
Expect: <what should be seen/measured if it worked>
Tell me: <the exact thing to report back, or "nothing — I'll run it">
```

Example after a wiring table:
```
Next: wire only the BME280 (4 wires from the table), leave the relay unplugged, plug in USB.
Expect: the board's power LED on, nothing gets warm.
Tell me: "done" — I'll run the bus scan.
```

Rules:
- **One physical action per step.** Wiring three parts is three steps unless the maker asks to
  batch.
- **Say what is safe to leave out:** "leave the motor unplugged until stage 3".
- If the agent's own next action needs no input, do it instead of announcing it.
- Before the block, at most 3 lines of result or reason. The detail goes in the log, not the chat.

## 4. Bring-up checkpoints (gates)

The project moves through gates. A gate is passed only with **evidence**, and the maker sees one
short line per passed gate: `[GATE 2] BME280 ✓ temp=22.4 hum=41`. Never start the next gate
while the current one fails.

| Gate | Passes when | Evidence |
|---|---|---|
| A Parts | Every part checked against the board: logic voltage, supply current, interface, free pins, library for this core. No open damage-risk mismatch. | Parts table in the log, no open `HIGH` entry (§5). |
| B Wiring plan | Wiring table checked against the pinout reference and **confirmed by the maker**. | Maker's "ok" on the table. |
| C Power-up | Board alone (no loads) powered and detected. | Port listed by `list_boards.py`. |
| 0–6 | Skeleton → bus check → each part → actuators → network → logic → soak. | Pass criteria per stage in `project_development.md` §4. |

Gate discipline:
- **One new thing per gate.** If a gate fails, the cause is what that gate added (or its wiring).
- **Keep earlier checks** in every later run so regressions show up.
- **Save point on pass:** when the project is a git repo, suggest a commit
  (`gate 2: bme280 ok`) so the maker can roll back to known-good.
- **Going back:** a failure that points at power or wiring sends the project back to gate B or C,
  not to more code changes. After 3 cycles without new information, stop and ask (§2).
- **Resuming later:** read the log's checkpoint table first; continue from the last passed gate
  and re-run its check before adding anything.

## 5. Mismatches: detect, log, resolve

A **mismatch** is any place where two things the plan relies on disagree:

| Kind | Example |
|---|---|
| Part ↔ part | 5 V echo of HC-SR04 into a 3.3 V input; two sensors on I2C address 0x76. |
| Part ↔ board | Servo stall current from the 5 V pin; input-only GPIO used as output; strapping pin used for a pulled-up part. |
| Part ↔ library/core | Library needs ESP32 core 3.x, project is on 2.x; AVR-only library on RP2040. |
| Plan ↔ evidence | Plan says BME280, chip id says BMP280; expected 0x3C, scan finds 0x3D. |
| Requirement ↔ physics | 1-year battery with Wi-Fi every 10 s; 60 WS2812 at full white on USB power. |
| Maker ↔ agent | Maker expects behaviour the requirements don't contain, or vice versa. |

Procedure:
1. **Stop adding** new parts or code on the affected path.
2. **Log it** in the project's `docs/MISMATCH_LOG.md` (template:
   `assets/project_template/docs/MISMATCH_LOG.md`, created by `new_project.py`).
3. **Classify severity:**
   - `HIGH` — damage risk, safety, or blocks the goal → ask (§2) before anything is powered.
   - `MED` — works badly or unreliably → propose the fix with a default, continue other work.
   - `LOW` — cosmetic or a note for later → log only, mention at acceptance.
4. **Offer 1–3 resolutions**, cheapest first, each with its cost (a resistor divider, a different
   pin, another part, a changed requirement). Mark the recommended one.
5. **Record the decision** and who made it; close the entry when evidence shows it's fixed.
6. At acceptance, list every open entry and every unconfirmed `[ASSUME]` in the report.

Check the log at the start of each gate: open `HIGH` entries block the gate.

## 6. Anti-patterns

- A wall of text, or several options with no recommendation.
- Asking what a scan, capture or datasheet would answer.
- Asking permission for reversible, observable steps (compile, capture, add a debug print).
- Changing two things in one cycle, or adding a part while a gate fails.
- Silent assumptions: a value chosen without an `[ASSUME]` line in the log.
- Saying "fixed" or "should work" without a capture that shows it.
- Ending a reply without a next step, or with two.
