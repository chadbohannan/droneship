# Design Iteration Store

The bicopter's part-development process and the tools behind it: an iteration store that carries work forward, blocks stale evidence, tests its own checks, and shows how far each pass depends on estimates.

## Overview

[Design Iteration Reports](design-iteration-reports.md) describes the first tools, which prove one claim about one part in a folder of its own. The bicopter is built from several parts that share an axle, a mass budget and a flight model, and the folder workflow suited it poorly. Each iteration started without its parent's criteria or review, results could outlive the design they described, and no check covered the craft as a whole.

The tools now keep iterations in a SQLite database with every file stored by its hash. In December 2026 they were changed in nine rounds, most of them prompted by what the last iteration had exposed. Commands and file formats are in the [README](../../../../report/README.md), sections Document store and Evidence; this article records what changed, why, and what it appears to have done for part development.

The bicopter's tilt joint and tilt pod (2026-12-15), its bulkheads (boom/6 and boom/7) and its wire feet (gear/5, 2026-12-16) were designed between these rounds. All pass their criteria in simulation; none has a recorded human review.

The detail is kept on four pages:

| Page | Holds |
|------|-------|
| [Lessons from Developing Parts](part-development-lessons.md) | Cases behind the working rules: searches, checks, faults, simulated flights |
| [Iteration Reports and Web View](iteration-web-view.md) | What a report shows, its pictures, navigation and page speed |
| [Iteration Runs](iteration-runs.md) | When a result counts, the step cache, faults and ranges, the database and the scheduler |
| [Assemblies and Catalogue](craft-assemblies.md) | How parts are pinned to an assembly, and the list of physical items |

## What Changed

| Round | Problem | Change |
|-------|---------|--------|
| 1. Continuity | A new iteration began blank, reviews were not shown, and an iteration with no criteria read "supported" | `iter new` copies the parent's criteria, source and parts used, and prints its review, failed criteria and open estimates. Source files are snapshotted; `tool compare` shows every change in metric, limit and parameter. No criteria now reads "inconclusive" |
| 2. Evidence | An ESC (electronic speed controller) made 20 g heavier on paper left all results "supported"; failed runs were overwritten; a check could be edited after failing | Results record the files they were made from. A changed input marks them out of date and blocks the report. Every recorded run is kept, a check that changed along with its result is named, and dropping a criterion needs a reason |
| 3. Design quality | A placeholder beam ran through the motor for three iterations; design variants left no record; each part's criteria were copied by hand | Craft-wide requirements that every part inherits; overlap checks inside each part, with declared exceptions; `tool try` for recorded variants; deliberate-fault tests; a shared check library (`cadcheck.py`); figures traced like results |
| 4. Honest inputs | The simulator's own craft file still described a 565 g craft with a discarded carbon boom while the layout weighed 594 g; a pass by 1% looked like any other | One craft definition: `craft.py` derives the flight model from the CAD parts, and flight is a craft requirement. `estimates.json` gives each estimate a range, and `tool ranges` tests the ends and ranks what to measure first |
| 5. Efficiency | 37 range runs for 19 estimates took about 3 hours and repeated the same finding; all faults reran every time | Mass ranges are calculated, others run only at the stated worse end, related flight estimates share a run, and a caught fault is kept until it or its check changes |
| 6. Ranges across parts | `tool ranges` stopped when an estimate named a step that the part's workflow lacked | That part of the estimate is left out with a note; `--only` can be repeated |
| 7. One owner | Every process opened the database itself; a second writer failed after 5 s | All access goes through `tool serve`, which gives one connection at a time the database |
| 8. Reports and their reuse | Long prose that no tool read; what was left open was lost between iterations | `open` blocks of items that the next iteration must answer; labelled figures; a parallel test runner |
| 9. Speed | 21 faults and six ranges took most of a 44 min batch | Parallel faults and ranges, no figures in them, one solve per case in a trial, parallel layout tilts: 2.3 times faster |

SolidCraft, CalculiX and ArduPilot's software-in-the-loop (SITL) simulator were also installed on the ARM development machine. Layout, stress and flight checks now run there.

**`plan.json` became `workflow.json` (2026-12-27).** The file lists the steps that generate, check and draw a part, its deliberate faults and its views. "Plan" suggested what to do next, which the owner wants to keep as a document of its own. "Analysis" was considered and rejected, because the file also makes the CAD and the figures. The word changed everywhere it meant this: the Jobs page's gauge, the job kind and the documentation. Iterations made before then keep their `plan.json`, and the tools read either name. Neither name counts as part of a part's design when pins are compared.

**An open report no longer jumps (2026-12-27).** The owner lost their place while reading a report that a run was writing to. Each saved result replaced the whole page and put back the distance from the top, so anything added above moved the text. Now only what differs is replaced and the paragraph on screen is held still. On airframe/15's page with a block added above, the old way moved the text by 274 px and the new way by none.

## Process for a Part

Run the steps in this order. The worked sequence of commands is in the README.

1. Open the iteration with `tool iter new`, and read the parent's notes and open estimates that it prints.
2. Write the intent, hypothesis and criteria. The craft requirements are already in the list.
3. Measure the starting design with `tool run ITER --project`, then lock the criteria.
4. Explore variants with `tool try`. They are recorded but are not evidence.
5. Run the real design with `tool run`.
6. Run `tool faults`, so that each check has been seen to fail.
7. Run `tool ranges`, so that the report can say which estimates would overturn a pass.
8. Write the blocks, then `tool report check` and `tool report build`. A person goes on by asking for the next iteration; there is no accept or reject (see below).

### Working Rules

- **Say which end of a range is worse from what the estimate does, not from a run.** A smaller propeller changes no result, while a 50.8 mm radius in place of 50.5 mm breaks the pod's clearance limit. A run at the harmless end would have suggested that the radius does not matter.
- **Calculate what adds up.** Mass, centre of mass and thrust-to-weight follow from the parts table. The calculation matched 20 full runs to rounding error at 10–26 s each instead of about 4 min. The tool uses it only while it agrees with the full check on the present design.
- **Match breadth to the question.** Ten mass estimates gave one finding: the craft has 6 g of margin. Listing an estimate is free; a full run for each end is not.
- **Repeat faults when a check changes, and once before a review.** A fault tests the check, not the design.
- **Resize faults when a load case changes.** A fault sized just past a limit at one load case falls short when the case is relaxed: after the landing case went from 1.0 to 0.6 m/s, 10 of airframe/11's faults were missed. Extrapolating each result straight-line in the changed quantity sized most of them in one pass; check first which input actually drives the check (a capped input moves nothing).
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

All 19 estimates were tested on 2026-12-16 (`bicopter/airframe/7` on the second machine). The same seven can each overturn a pass. The structure not designed yet does so if it comes out 8% heavier than its budget. With every mass at its heavy end the craft weighed 691 g, so the limit, then 600 g, depended on the remaining parts. In airframe/15, with every part designed, it is 661 g against 610. Motor lag, servo speed, drag and rotor torque hardly change the simulated flights.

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
| Speed of an iteration | Mixed. Less is redone by hand, but there is more to write and run; the pod's full workflow takes about 12 min and its report is about 15 pages | Low: no baseline |

The main gain is in how far a result can be believed, more than in how fast parts improve. The joint and pod moved from placeholder boxes to printable parts, but that came mostly from working on real parts with working solvers. The tools' part was to keep the failures, the exceptions and the thin margins in view.

The largest remaining weakness is outside the tools. The masses and motor figures are still estimates, and the craft passes its mass limit by 1.5 % (airframe/15). Better tools make that visible. Before the build phase, better sources and narrower ranges are the way to reduce it; weighing and a thrust stand come with the build.

## Open Questions

- One old fault gave 72,412 mm³ of overlap against a 1 mm³ limit, which shows that the check works but not that it would notice a small error. Size faults just past the limit.
- Compare a grouped flight with separate ones on the real craft. Two effects that cancel each other would stay hidden in a group.
- The tools cannot tell whether a limit is the right one, or whether the reason given for an exception is good. That remains the reviewer's work.
- **A kept result can look older than the one it is compared with.** In airframe/13 (2026-12-26) the cache returned a tilt-joint stress result made before the ESC and battery entries in `params.py` changed. The entries do not affect that check, so the cache was right to keep it, but the report check compares versions of the whole of `params.py` and called four fault tests and seven range tests untested. Running them with `DRONESHIP_NOCACHE=1` clears it, at the cost of repeating long flights. To fix: compare only the entries the check reads, as the cache does. The cause is inferred from the messages, not traced in the code.

## Requirements Document

Since 2026-12-27 a craft's requirements are entries in its `requirements.json`, shown as a page of the web report. They were a prose file, `PLAN.md`, that only agents had edited. Moving the bicopter's showed what prose had hidden:

- **Who decided.** Of 19 numbered requirements, two named the owner. The rest were agents' choices or figures carried over from the quad, and read as if they were settled. An entry now counts as agreed only with the owner's name and a date.
- **Out-of-date figures.** The file still asked for a 266 mm rotor distance after the owner had the ducts moved in to about 222 mm, and called the hard-landing case unset after it was chosen. The owner dropped the first on review. A limit that a check enforces is now written only in the check, and the page reads it from there.
- **Missing links.** Eight requirements had no check, and one check (parts in the downwash) had no requirement. The page says "no check yet", and a test refuses a check without an entry.

The document sits in the same file as the checks, so the tools compare that file without it: rewording a requirement must not make finished results out of date.

## Related Concepts

- [Bicopter Airframe](../builds/bicopter-airframe.md) — the craft these parts belong to, and why it is laid out as it is
- [Design Iteration Reports](design-iteration-reports.md) — the folder workflow, load cases and analysis commands
- [Agent Design Loop](agent-design-loop.md) — where iterations sit between requirements and manufacturing
- [FEM Solvers](fem-solvers.md) — CalculiX, used for the joint and pod stress checks
- [OpenSCAD and SolidCraft for Agents](openscad-vs-solidcraft.md) — the CAD source format the checks read
- [Vehicle Modeling](../flight-simulation/vehicle-modeling.md) — from a CAD assembly to a simulator model
- [Lessons from Developing Parts](part-development-lessons.md) — what each round of design work taught
- [Iteration Reports and Web View](iteration-web-view.md) — what a reviewer sees and why
- [Iteration Runs](iteration-runs.md) — evidence, caching, faults, ranges and the scheduler
- [Assemblies and Catalogue](craft-assemblies.md) — how parts, pins and assemblies fit together

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-16
- Project tools `report/store.py`, `trials.py`, `estimates.py`, `evidence.py` and `cadcheck.py` — 2026-12-16
- Craft files `CAD/bicopter/requirements.json`, `estimates.json`, `craft.py` and `masses.py` — 2026-12-16
- Store iterations `bicopter/airframe/6` to `8`, `bicopter/tilt-pod/1`, `bicopter/boom/6`, `bicopter/gear/5` and `bicopter/boom/7` (local database, not in git) — 2026-12-16
- Project tools `report/storedb.py` and `report/test_all.py` — 2026-12-16
- [Bicopter airframe specification](../../../../CAD/bicopter/PLAN.md) — 2026-12-16

<!-- linted: 2026-12-27 -->
