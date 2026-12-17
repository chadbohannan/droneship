# Design Iteration Store

The bicopter's part-development process and the tools behind it: an iteration store that carries work forward, blocks stale evidence, tests its own checks, and shows how far each pass depends on estimates, as of 2026-12-16.

## Overview

[Design Iteration Reports](design-iteration-reports.md) describes the first tools, which prove one claim about one part in a folder of its own. The bicopter is built from several parts that share an axle, a mass budget and a flight model, and the folder workflow suited it poorly. Each iteration started without its parent's criteria or review, results could outlive the design they described, and no check covered the craft as a whole.

The tools now keep iterations in a SQLite database with every file stored by its hash. In December 2026 they were changed in five rounds, most of them prompted by what the last iteration had exposed. Commands and file formats are in the [README](../../../../report/README.md), sections Document store and Evidence; this article records what changed, why, and what it appears to have done for part development.

The bicopter's printable tilt joint and tilt pod were designed on 2026-12-15, between these rounds. Both pass their criteria. Neither has been printed, and neither has a recorded human review.

## What Changed

| Round | Problem | Change |
|-------|---------|--------|
| 1. Continuity | A new iteration began blank, reviews were not shown, and an iteration with no criteria read "supported" | `iter new` copies the parent's criteria, source and parts used, and prints its review, failed criteria and open estimates. Source files are snapshotted; `tool compare` shows every change in metric, limit and parameter. No criteria now reads "inconclusive" |
| 2. Evidence | An ESC (electronic speed controller) made 20 g heavier on paper left all results "supported"; failed runs were overwritten; a check could be edited after failing | Results record the files they were made from. A changed input marks them out of date and blocks the report. Every recorded run is kept, a check that changed along with its result is named, and dropping a criterion needs a reason |
| 3. Design quality | A placeholder beam ran through the motor for three iterations; design variants left no record; each part's criteria were copied by hand | Craft-wide requirements that every part inherits; overlap checks inside each part, with declared exceptions; `tool try` for recorded variants; deliberate-fault tests; a shared check library (`cadcheck.py`); figures traced like results |
| 4. Honest inputs | The simulator's own craft file still described a 565 g craft with a discarded carbon boom while the layout weighed 594 g; a pass by 1% looked like any other | One craft definition: `craft.py` derives the flight model from the CAD parts, and flight is a craft requirement. `estimates.json` gives each estimate a range, and `tool ranges` tests the ends and ranks what to measure first |
| 5. Efficiency | 37 range runs for 19 estimates took about 3 hours and repeated the same finding; all faults reran every time | Mass ranges are calculated, others run only at the stated worse end, related flight estimates share a run, and a caught fault is kept until it or its check changes |

SolidCraft, CalculiX and ArduPilot's software-in-the-loop (SITL) simulator were also installed on the ARM development machine. Layout, stress and flight checks now run there.

## Process for a Part

Run the steps in this order. The worked sequence of commands is in the README.

1. Open the iteration with `tool iter new`, and read the parent's review and open estimates that it prints.
2. Write the intent, hypothesis and criteria. The craft requirements are already in the list.
3. Measure the starting design with `tool run ITER --project`, then lock the criteria.
4. Explore variants with `tool try`. They are recorded but are not evidence.
5. Run the real design with `tool run`.
6. Run `tool faults`, so that each check has been seen to fail.
7. Run `tool ranges`, so that the report can say which estimates would overturn a pass.
8. Write the blocks, then `tool report check` and `tool report build`. Only a human review accepts a part.

### Working Rules

- **Say which end of a range is worse from what the estimate does, not from a run.** A smaller propeller changes no result, while a 50.8 mm radius in place of 50.5 mm breaks the pod's clearance limit. A run at the harmless end would have suggested that the radius does not matter.
- **Calculate what adds up.** Mass, centre of mass and thrust-to-weight follow from the parts table. The calculation matched 20 full runs to rounding error at 10–26 s each instead of about 4 min. The tool uses it only while it agrees with the full check on the present design.
- **Match breadth to the question.** Ten mass estimates gave one finding: the craft has 6 g of margin. Listing an estimate is free; a full run for each end is not.
- **Repeat faults when a check changes, and once before a review.** A fault tests the check, not the design.
- **Test a fix on its own before crediting it.** Flares added beside the motor seat to stiffen it turned out to do almost nothing: 0.24 mm of tip gap lost with them nearly removed, 0.23 mm with them.
- **When an estimate decides the result, work on it virtually.** Find a better source, narrow its range, or make the design pass across the whole range. Measurement waits until a complete candidate airframe is selected to build.

## What the Tools Caught

| Tool | Finding |
|------|---------|
| Comparison with the parent | A replay of earlier changes showed the mass limit relaxed from 580 to 600 g, which the old tools had not flagged |
| Out-of-date results | Repeating the 20 g ESC change marked all 14 criteria of the joint iteration out of date and blocked its report |
| Overlaps inside parts | The motor beam ran through the motor in airframe iterations 6 to 8. A replay of 6 and 7 also found the joint block running through the coupling |
| Deliberate faults | One check stopped with an error instead of failing. After the repair, 15 faults cover all 21 criteria and requirements of the pod, and each is caught |
| Recorded trials | A 1 mm duct wall would bring the craft to 601.8 g, over the 600 g limit, so the 0.8 mm wall is needed unless mass comes off elsewhere |
| Single craft definition | The simulator's self-test showed the centre of mass 1.5 mm ahead of the rotor line, which the hand-typed model did not show |
| Estimate ranges | Seven estimates can each overturn a pass: six through the mass limit, and the propeller radius through the pod's clearance |

All 19 estimates were tested on 2026-12-16 (`bicopter/airframe/7` on the second machine). The same seven can each overturn a pass. The structure not designed yet does so if it comes out 8% heavier than its budget. With every mass at its heavy end the craft weighs 691 g, so the 600 g limit depends on the remaining parts. Motor lag, servo speed, drag and rotor torque hardly change the simulated flights.

## Impact on Part Development

This is a rough judgement from three iterations, not a measurement. Iteration times from before the changes are on another machine, and choosing a servo and installing the solvers helped at the same time.

| Aspect | Effect so far | Confidence |
|--------|---------------|------------|
| Continuity between iterations | Clearly better. Criteria, decisions and open estimates arrive with the new iteration instead of being rediscovered | High: used in three iterations |
| Trust in a "supported" verdict | Clearly better. Stale results, edited checks and lost failures were real gaps, and each is now blocked or shown | High: earlier mistakes were replayed |
| Catching wrong designs | Better. An impossible layout that passed three times would now be stopped before its criteria lock | Medium: shown by replay, not yet on new work |
| Parts that fit the whole craft | Better. The pod was judged on the craft's mass, balance and clearances, not only its own | Medium: the pod's craft criteria were partly copied by hand |
| Knowing what to do next | Better. The ranking points to a few weighings and one diameter instead of more analysis | Medium: no measurement has followed yet |
| Exploring alternatives | Little change. Trials came after the pod's design was finished, so they confirmed choices and did not shape them | Low |
| Speed of an iteration | Mixed. Less is redone by hand, but there is more to write and run; the pod's full plan takes about 12 min and its report is about 15 pages | Low: no baseline |

The main gain is in how far a result can be believed, more than in how fast parts improve. The joint and pod moved from placeholder boxes to printable parts, but that came mostly from working on real parts with working solvers. The tools' part was to keep the failures, the exceptions and the thin margins in view.

The largest remaining weakness is outside the tools. The masses and motor figures are still estimates, and the craft passes its mass limit by 1%. Better tools make that visible; only weighing parts and a thrust-stand test resolve it.

### Lessons from Developing a Controller

From the [balloon flight controller](../builds/bicopter-airframe.md#balloon-flight-controller), 2026-12-15:

- **When a parameter search stalls, trace one failure.** Several searches over gains found no setting that passed every case, because the cause was in the structure. One flight logged at full rate showed it: the controller was reacting to the craft's own swing.
- **Sample a trace faster than the motion.** At one sample a second the same log suggested an unknown torque. At ten a second it showed a one-second oscillation.
- **Retest a rejected idea once a confounding fault is fixed.** Leaning sideways failed at first and later proved essential.
- **Remove each part in turn to see whether it is needed, under realistic conditions.** A rule that made no difference with ideal sensors raised passes from 0 to 17 of 45 with sensor errors. Repeat such comparisons over several random sets; one set gave a misleading count.
- **Passing every limit can mean a limit is missing.** The first version passed while spinning. Add the limit; do not excuse the behaviour.

### Lessons from Rebuilding a Store

On 2026-12-16 the pod, joint and airframe evidence was rebuilt on a machine whose store lacked them (`bicopter/tilt-joint/4`, `tilt-pod/6`, `airframe/7`).

- **Keep plans and check scripts in git.** The CAD, craft checks and flights reran unchanged. The test plans and the strength scripts existed only in the other store and had to be written again, with limits that may differ. They now sit in each part's folder, as `plan.json` and `strength.py`.
- **An estimate can have a different worse end for each check.** Low thrust is worse for flight and high thrust for strength, but `estimates.json` allows one `worse`. The range test therefore tried 6 N only and missed that 10 N, with the other loads and the stiffness at their bad ends, uses the pod's whole allowance for lost tip gap.
- **Size a fault from the load's parts.** The gyroscopic moment does not grow with thrust, so stress is not proportional to it. Faults sized in proportion fell short and were reported as missed.
- **Finish a part before linking it.** A part used by another iteration is frozen. A fault corrected after that runs, but the report ignores it.
- **Solve a deciding case twice.** One FEM run gave 380 MPa at a single point where every repeat gave 9.5 MPa. Neither the solver (40 repeats) nor the mesher (24) reproduced it, and the cause is unknown. `CAD/bicopter/fea.py` now solves each case twice and stops if they differ.

### Lessons from the Bulkhead

The bulkhead (`bicopter/boom/6`, 2026-12-16) was the first part taken from start to finish with these tools.

- **Explore outside the iteration.** A scratch copy of the repository and a short parameter scan compared about 20 variants at under a minute each, while other iterations ran on the untouched files. Only the variants that mattered were repeated with `tool try`.
- **Small faults found two broken checks.** The new fit check compared the bulkhead only with itself, so a plate pushed 0.1 mm into the joint gave no overlap. The balloon check stopped with an error, instead of failing, when the craft could not stay up. Neither would have shown on a passing design.
- **Look at the stress picture before locking.** It showed slender legs in compression, which led to a buckling check that the numbers alone had not asked for.
- **Most of the waiting is the craft-wide check and its faults:** about 4 minutes for one run and 15 for the faults, against 1 minute for the bulkhead's own checks. They run again for every part although most of the faults test the craft, not the part.

### Open Questions

- `tool ranges` stops when an estimate names a step that the part's plan lacks, such as the pod's checks in the bulkhead's plan, and leaves the later estimates untested. It should skip that estimate and say so. `--only` takes one name at a time, so the rest had to be run one by one.
- One old fault gave 72,412 mm³ of overlap against a 1 mm³ limit, which shows that the check works but not that it would notice a small error. Size faults just past the limit.
- Compare a grouped flight with separate ones on the real craft. Two effects that cancel each other would stay hidden in a group.
- The tools cannot tell whether a limit is the right one, or whether the reason given for an exception is good. That remains the reviewer's work.

## Related Concepts

- [Bicopter Airframe](../builds/bicopter-airframe.md) — the craft these parts belong to, and why it is laid out as it is
- [Design Iteration Reports](design-iteration-reports.md) — the folder workflow, load cases and analysis commands
- [Agent Design Loop](agent-design-loop.md) — where iterations sit between requirements and manufacturing
- [FEM Solvers](fem-solvers.md) — CalculiX, used for the joint and pod stress checks
- [OpenSCAD and SolidCraft for Agents](openscad-vs-solidcraft.md) — the CAD source format the checks read
- [Vehicle Modeling](../flight-simulation/vehicle-modeling.md) — from a CAD assembly to a simulator model

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-16
- Project tools `report/store.py`, `trials.py`, `estimates.py`, `evidence.py` and `cadcheck.py` — 2026-12-16
- Craft files `CAD/bicopter/requirements.json`, `estimates.json`, `craft.py` and `masses.py` — 2026-12-16
- Store iterations `bicopter/airframe/6` to `8` and `bicopter/tilt-pod/1` (local database, not in git) — 2026-12-16
- [Bicopter airframe specification](../../../../CAD/bicopter/PLAN.md) — 2026-12-16
