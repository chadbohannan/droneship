# Design Iteration Store

The bicopter's part-development process and the tools behind it: an iteration store that carries work forward, blocks stale evidence, tests its own checks, and shows how far each pass depends on estimates, as of 2026-12-16.

## Overview

[Design Iteration Reports](design-iteration-reports.md) describes the first tools, which prove one claim about one part in a folder of its own. The bicopter is built from several parts that share an axle, a mass budget and a flight model, and the folder workflow suited it poorly. Each iteration started without its parent's criteria or review, results could outlive the design they described, and no check covered the craft as a whole.

The tools now keep iterations in a SQLite database with every file stored by its hash. In December 2026 they were changed in nine rounds, most of them prompted by what the last iteration had exposed. Commands and file formats are in the [README](../../../../report/README.md), sections Document store and Evidence; this article records what changed, why, and what it appears to have done for part development.

The bicopter's tilt joint and tilt pod (2026-12-15), its bulkheads (boom/6 and boom/7) and its wire feet (gear/5, 2026-12-16) were designed between these rounds. All pass their criteria in simulation; none has a recorded human review.

## What Changed

| Round | Problem | Change |
|-------|---------|--------|
| 1. Continuity | A new iteration began blank, reviews were not shown, and an iteration with no criteria read "supported" | `iter new` copies the parent's criteria, source and parts used, and prints its review, failed criteria and open estimates. Source files are snapshotted; `tool compare` shows every change in metric, limit and parameter. No criteria now reads "inconclusive" |
| 2. Evidence | An ESC (electronic speed controller) made 20 g heavier on paper left all results "supported"; failed runs were overwritten; a check could be edited after failing | Results record the files they were made from. A changed input marks them out of date and blocks the report. Every recorded run is kept, a check that changed along with its result is named, and dropping a criterion needs a reason |
| 3. Design quality | A placeholder beam ran through the motor for three iterations; design variants left no record; each part's criteria were copied by hand | Craft-wide requirements that every part inherits; overlap checks inside each part, with declared exceptions; `tool try` for recorded variants; deliberate-fault tests; a shared check library (`cadcheck.py`); figures traced like results |
| 4. Honest inputs | The simulator's own craft file still described a 565 g craft with a discarded carbon boom while the layout weighed 594 g; a pass by 1% looked like any other | One craft definition: `craft.py` derives the flight model from the CAD parts, and flight is a craft requirement. `estimates.json` gives each estimate a range, and `tool ranges` tests the ends and ranks what to measure first |
| 5. Efficiency | 37 range runs for 19 estimates took about 3 hours and repeated the same finding; all faults reran every time | Mass ranges are calculated, others run only at the stated worse end, related flight estimates share a run, and a caught fault is kept until it or its check changes |
| 6. Ranges across parts | `tool ranges` stopped when an estimate named a step that the part's plan lacked | That part of the estimate is left out with a note; `--only` can be repeated |
| 7. One owner | Every process opened the database itself; a second writer failed after 5 s | All access goes through `tool serve`, which gives one connection at a time the database |
| 8. Reports and their reuse | Long prose that no tool read; what was left open was lost between iterations | `open` blocks of items that the next iteration must answer; labelled figures; a parallel test runner |
| 9. Speed | 21 faults and six ranges took most of a 44 min batch | Parallel faults and ranges, no figures in them, one solve per case in a trial, parallel layout tilts: 2.3 times faster |

SolidCraft, CalculiX and ArduPilot's software-in-the-loop (SITL) simulator were also installed on the ARM development machine. Layout, stress and flight checks now run there.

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

The largest remaining weakness is outside the tools. The masses and motor figures are still estimates, and the craft passes its mass limit by 1%. Better tools make that visible. Before the build phase, better sources and narrower ranges are the way to reduce it; weighing and a thrust stand come with the build.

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

- One old fault gave 72,412 mm³ of overlap against a 1 mm³ limit, which shows that the check works but not that it would notice a small error. Size faults just past the limit.
- Compare a grouped flight with separate ones on the real craft. Two effects that cancel each other would stay hidden in a group.
- The tools cannot tell whether a limit is the right one, or whether the reason given for an exception is good. That remains the reviewer's work.

## Later Rounds (2026-12-16)

### Ranges across parts

`tool ranges` used to stop entirely when an estimate's `calc` named a step that the iteration's plan lacked, as with "pod.py check" in the bulkhead's plan. That forced running the estimates one at a time. It now leaves that part out with a note, and `--only` can be repeated. A project's estimates usually name steps from several parts, so every part iteration hit this. Tests: `test_store` (pick with `absent`; repeated `--only`).

### One owner for the database

Every `tool` process used to open the SQLite file itself, under SQLite's default locking: a rollback journal and Python's 5 s busy timeout. That is safe against corruption, but a second writer fails with "database is locked" after 5 s, and nothing stopped an agent querying the file around the tool's rules. Now `tool serve` owns the file and every other process sends its statements to it over HTTP (`report/storedb.py`). The commands and their output did not change. The server lets one connection own the database from its first statement to the end of its transaction, and the others queue. That makes it safe to run several iterations' runs, faults and ranges at once, which the owner wanted, as the machine has 16 cores idle during simulator flights.

Cost: `tool show` makes about 2,700 statements and went from 1.5 s to 2.6 s, at about 0.26 ms per statement on a kept-open HTTP/1.1 connection. Two things were needed for that. Without keep-alive each statement opened a TCP connection (0.6 ms). With keep-alive but without `TCP_NODELAY`, every reply waited about 40 ms: Python's HTTP server writes headers and body separately, and Nagle's algorithm holds the body until the client's delayed ACK arrives. That looked like a hang, at 2,700 × 40 ms. Set `disable_nagle_algorithm` on any kept-alive Python HTTP server that answers many small requests.

Open: not yet tried under many concurrent writers; the per-statement cost could matter for a command that makes tens of thousands of statements.

Two lessons from building it, during gear/5:
- **Results record the tool code they ran on, not only the design.** `evidence.write` imports `store`, which now imports `storedb`, so editing `storedb.py` while gear/5's plan ran made its layout results and a figure out of date, and the run had to be repeated (about 20 minutes). That is the reason behind CLAUDE.md's rule to change `report/` in its own task.
- **Tests share one server** (`test_store.SERVER`); each test only gives it fresh sessions for its temporary store. That saved less than expected, as starting a server cost little. The real waste was one test whose reaper began a 5 s wait before the test shortened the idle limit. Most of the remaining time was trial subprocesses, 1–2 s each, which the parallel runner below addresses.

### Open items, labelled figures, parallel tests

**Why.** Reports were long, and their prose had no reader but a person: no tool read it, and `iter new` showed the next agent only the parent's reviews, failed criteria and open estimates. The parts that drive later work were lost that way: what was not checked, the next step, and work found for another part. gear/5's finding that the bulkhead now takes the wire's prying moment would have reached boom/7 only if its agent happened to read gear/5's prose or this wiki.

**What.** An `open` block holds those items as data. `iter new` and `show` print the items left for an iteration: its parent's, and those owed to its part by any other part. `report check` refuses to build until each is answered as checked, carried or dropped, with how. That works the way parent estimates already did, which had kept guesses from being silently lost. Figures take labels that quote result values, and the trials table shades each value by the margin it leaves. Reasoning and methods go in the wiki, and the report links to it.

**How to judge it.** Nothing proves it yet. Planned measures:
- **Replay:** a fresh agent opens a known successor (boom/7 is the first) with and without the items shown. Do the owed loads get checked; how many trials are repeated; how many tokens and how long?
- **Escapes:** a problem found late that an earlier iteration had already noted.
- **Long carries:** items carried for many iterations, which point at an estimate or requirement that nobody settles.
- **The owner's review time.**

**Still to do.** The report still opens with its tables (gear/5's first figure is on page 10). A lean report should lead with the verdict and the labelled figures.

**Tests.** `report/test_all.py` deals the test methods out to processes, standard library only, as pytest is not installed. 58 tests take 4 s on 16 cores, against about 23 s serial.

### Faster faults and ranges

Measured on boom/7 (2026-12-17), on 16 cores. The serial batch (baseline, run, 21 faults, six estimates' ranges) took 44 minutes. With the changes below, the real run took 5.4 minutes, all faults 5.6 and the ranges 5.6, 16.6 together: about 2.3 times faster than the serial run, faults and ranges.

- **What helped:** faults and range ends run four at a time, each in its own scratch copy and store connection; they leave out steps that only draw figures; the structural solver solves each case once in a trial (the real run still solves twice and compares); the layout check runs its tilts at once.
- **What did not:** the step cache, which keeps a step's output by the exact files it read (traced through Python's audit hook), kept nothing. Every fault and range end changes a value in `params.py`, which nearly every step reads. It only pays on exact repeats, which "kept" faults already skip. Splitting the shared parameters by part would let it work.
- **The early stop never fired:** each fault already names only the steps it needs.
- **A trap it exposed:** results record the repository's Python modules loaded in the process as inputs. The layout check's figures load the store's client before the layout result is written; without figures they do not, so faults and the real run seemed to run on different checks. Record-keeping modules (`storedb.py` among them) are not inputs now.
- **Parallel runs finish in any order:** faults are listed in the plan's order, and the tests compare runs without their order.
- A part's plan can lack an estimate's step (floor friction named only the gear's check, not the bulkhead's). That estimate was skipped without a word; the tool now says so, and the estimate names both steps.

### Flight animations

From 2026-12-17 the craft's check ends with `sim/bicopter/animate.py figures`, which draws a 125 g hold in a draught and a burst at 10 m as a GIF each: fixed axes over the whole flight, a trail, the craft enlarged and posed by its attitude and each duct's servo angle, ghost poses along the path, and strips of tilt, throttle and (for the burst) sink rate against its limit. The web view animates it; the PDF shows its first frame. Faults and ranges leave it out by the `figures` convention.

- **The logs kept the tilt command, not the angle** (until 2026-12-18). Both flight scripts logged the controller's output, -1 to 1. The servo angle is that times the flight's own `max_deg` (60° holding, 40° below 2 m) at no more than its rate, which the tool copied from `model.py`. Since 2026-12-18 the logs also hold the model's servo angles. An early prototype read the column as radians, which mis-scales every tilt: check a log column's meaning in the code that writes it.
- **Draw the evidence's own flights; keep the drawing general (2026-12-18).** The first version flew its flights again, after the balloon check had flown them, by building the flight scripts' private job tuples by hand and copying the model's servo motion. The GIF was then a second flight, equal to the criterion's only because the simulation is deterministic, and a change to a job's format would have drawn something else without an error. Now `balloon_flights.py --log` keeps the logs of the flights the plan names, with the model's servo angles, and `animate.py` only draws logs: the copies went, and the step went from about 80 s to 34 s. The drawing (framing, layout, palette, trail, ghosts, strips) moved to `report/flightgif.py`, with the craft supplied as a function that returns its lines and a list of strips; `sim/bicopter/animate.py` keeps only the two-duct shape and the bicopter's strips, so another craft needs only those. The strips are drawn once and only their time cursor moves. A 290 s hold's log is 1.8 MB at 50 Hz, kept with the iteration's results.
- **Printability was assumed, not checked (until 2026-12-18).** airframe/8 was the first complete airframe, and every check on it was of fit, strength, mass or flight. Each part's notes said how it lies on the bed, but nothing measured whether it could be printed that way. `report/printable.py` now meshes a body from SolidCraft at a 0.02 mm chord, turns it to its pose and measures bed fit, overhang past 45°, wall thickness and pieces; `PRINTS` in `params.py` gives each part's pose, and the airframe plan runs `prints.py`. Its first run found every part fits and is one solid, but four of the five structural parts need support ([Bicopter Airframe: Printability](../builds/bicopter-airframe.md#printability)). Two measuring lessons: a faceted curved wall reads thinner than it is by up to twice the chord, so thin area is counted only past that; and the overhang's total mixes hole tops with ceilings, so the largest single patch is reported as well.
- **Trials compared only criteria (until 2026-12-18).** The trials table showed each variant's value for every criterion, so a choice between designs that all pass, such as three tilt joints, rested on what the table could not show: mass, part count, assembly steps, free play and the flight it allows. Inventing limits to put them in the table would have turned preferences into pass and fail. Criteria now carry `measures`, values locked with them but not judged, shown under the criteria in `tool trials` and the report with the best of each marked. Parts report `part_count` and `step_count` (`cadcheck.counts`); the tilt joint counted 18 things and 22 steps. The flight model gained the joint's free play and the servo's dead band, so that a variant's mechanical sloppiness shows up as hold error instead of as a number nobody can judge ([Bicopter Airframe: Tilt Servo](../builds/bicopter-airframe.md#tilt-servo)).
- **Trials made before a snapshot name no changes (found 2026-12-18).** A trial lists what it changed by comparing its source with the iteration's snapshot. tilt-joint/6's first four trials ran before any snapshot existed, so each read "the design as it is" though its values were set and its results differed. Since the same day `tool try` takes the snapshot itself. Also found there: a smoke test with ideal sensors made the joint's free play look decisive, which the plan's own flights, with modelled sensor errors, did not bear out; judge an effect with the flights the criteria use.
- **Three defects found by tilt-joint/6, and what was done (2026-12-18).** (1) Trials before a snapshot: fixed as above, with a test that fails without the fix. (2) Estimates whose steps a plan lacks (the boom's tube stiffness, the gear's wire strength in a joint iteration) were listed as not finished, which no run could clear; they are now "not in this plan" and not counted. (3) Faults run in parallel stopped at steps that ran when retried alone. A full parallel rerun did not reproduce it, so the cause is unknown; a stopped step now prints its error, so the next one will show what happened. Treat a stop with no error shown as a tooling fault to investigate, not a caught fault.
- **It illustrates; it is not evidence.** The criteria remain the numbers. The balloon is not drawn, as no log has it.
- **Fit the box to the track, not a cube (2026-12-17).** The first version stretched every axis to the longest one for a single scale, and rounded the craft's drawing scale to a whole number; the pad was the drawn craft's reach plus 0.2 m, about 17 % of the track per end. A flat flight then filled a thin streak of an empty cube. Now each axis keeps its own length with `set_box_aspect` at the same scale, the pad is the drawn craft's reach (a full-throttle thrust arrow) plus 3 % of the track, the scale is fractional so the margin grows smoothly, and the up axis starts at the floor. Proportions stay true; only empty space went. The figure is laid out in inches with a fixed width: the 3D view's ink, ticks and labels included, is measured and its rectangle grown until it spans the width, then the image is cropped to it, so the height follows the flight's shape (a tall burst 858 px, a broad hold 746 px) and the 3D labels never fall under the strips, as they did with fixed fractions. The GIF is written with one fixed 32-colour palette and no dithering, at 12 frames a second: 0.41 MB for the burst against 1.16 MB at 256 colours, looking the same. Halving the frame rate saved about as much but looked choppy. A palette fitted only to the frames lost rare colours (the one-pixel green nose went grey, faded ghosts lost their tint, grey edges snapped to pale green), so the palette holds every drawn colour, each colour's ghost tint and an 8-step grey ramp exactly, and fits only the few slots left. Lossy WebP was larger than the GIF: thin lines compress badly. A video would be smaller still but needs ffmpeg and a player in the report.

### A short report, with the detail folded (2026-12-17)

The boom/7 report printed to 32 pages. Its four figures, which are what a reviewer looks at most, did not start until page 10. Measured page by page, 21 pages were material that is useful to an agent or an audit but rarely to a reviewer:

- provenance hashes, 6 pages;
- every changed layout rule, 4 pages;
- all 24 estimate ranges, 4 pages;
- the criteria, shown twice, 5 pages;
- the fault table, 2 pages.

The web view, not the PDF, is the principal report; the PDF is an export of it.

The page now leads with:
1. the summary and the author's blocks: verdict, figures, method, what wasn't checked, and open items;
2. one results table;
3. the warnings;
4. a few lines on faults caught and on estimates that use at least half a criterion's margin;
5. the reviewer decision.

Everything else is in folded `<details>` sections, which print closed (`report build --full` prints them open). "The checks differ from…" warnings went into the detail, because they are audit lines, not decisions.

The boom/7 report went from 32 pages to 7, with the figures on pages 2 and 3; the full print is 31. The results table, at 18 criteria, is now the largest single item.

## Before You Decide, for Decisions Only (2026-12-17)

**Problem.** In `bicopter/airframe/8` the "Before you decide" list ran to about 60 lines, and its useful content was about four. One edit to a check after locking (the joint's fit check, repaired to use the designed bulkhead) was written once per criterion it might reach, about 40 near-identical lines. Lines asking the person to decide sat beside lines that only meant the agent had not run faults and ranges yet. The parts it said the iteration depended on were the parent's, a generation old, because a new iteration copied its parent's dependencies unchanged.

**Change.**
- Warnings are grouped by cause, one line each, naming the criteria it reaches. At most five are shown and the rest folded.
- A warning that names a command the agent can run (`tool ranges`, `tool faults`, `tool dep add`, `tool criteria drop`, a rerun, a snapshot) is listed under "Not finished", and `report check` refuses it as a problem. A person is not asked to decide on unfinished work.
- A new iteration uses the newest iteration of each part its parent used.

**Found on the way: the step cache could return stale results.** It decides whether a step may be skipped by recording which files the step opened. A Python module loaded from a valid `.pyc` is never opened as source, and `__pycache__` was skipped, so a step that imported `params.py` could be reused after a parameter changed. Five trial and fault tests failed or passed depending on whether bytecode existed. Steps now run with bytecode off and an empty cache prefix. Agent runs had `PYTHONDONTWRITEBYTECODE=1` set throughout, so their results were not affected, but any run without it could have been. **Lesson:** a cache keyed by traced file reads must make sure every input is actually read, not loaded from a derived copy.

**Not done.** A changed check still marks every criterion whose result file a changed script could reach; following each step's traced reads to the results it actually feeds would name only those (here J1–J3, not 36). A check edited after locking should carry a recorded reason.

## Notes Replace Accept and Reject (2026-12-17)

**Problem.** Each iteration had a reviewer decision: accept, revise, reject or more data. It did not fit how this project iterates. Each part is a lineage: the person goes on by asking for the next iteration, which already says the parent was good enough to build on, and also that it was not final. In practice no bicopter iteration had a decision recorded. Every report still showed a decision form with "pending", every iteration's dependencies were flagged "no person has reviewed", and the page said the loop could not continue without a decision, which was not true.

**What the decision drove, and what replaced it:**

| Used for | Now |
|---|---|
| Fixing an iteration's record as history | Only being followed or used by another iteration (or marked abandoned) |
| The default parent: newest not rejected | Newest not marked abandoned |
| Warnings: part used not reviewed, newer accepted | Removed; a part used that has a newer iteration, or was abandoned, is flagged |
| Comments and requested changes, read by the next iteration | A free-text note, `tool note add` |
| Agent's advice | An agent's note |

`--abandoned` is for a person only and marks a dead end. Old decisions in the store were kept: their word is folded into the note text, and "reject" counts as abandoned.

**Lesson.** A sign-off step costs effort every iteration and adds noise wherever it is missing. Keep it only if something downstream reads it. Here, asking for the next iteration already said everything the approval would have.

## The Assembly Comes First (2026-12-17)

**Problem.** The owner expects a composite part's report, the airframe above all, to show the assembly from at least two directions. The craft checks had drawn four views of the whole craft in every iteration since the layout check began (`results/layout/`), but none reached a report: figures appeared only when the author added a block for each, and airframe/8 was first published with none.

**Change.** The project's requirements file names the views (`views`), every iteration that has them shows them first, under the summary, and `report check` refuses fewer than two. Because the craft checks run in every part's iteration, each part's report now also shows the craft it belongs to.

**Lesson.** What a reviewer always wants to see should come from the tools, not depend on the author remembering it. The pictures already existed; only the step that shows them was missing.

**Subassemblies (same day).** A part's own report showed the whole craft but its own subassembly from one angle at most: the tray, the bay and the frame each drew a single iso figure. A part's `plan.json` can now name `views` of its subassembly. They are shown before the craft's, and held to the same minimum of two. The tray, battery-rail, boom and gear plans name two each; the tray, bay and frame scripts gained an end-on view for it.

## A Complete Report Is Codified (2026-12-21)

**Problem.** The owner found airframe/11's report both incomplete and redundant. The minimum of two views let a report pass with the craft seen only from iso and end-on: no top, bottom or side view. Two of the six listed views were downwash keep-out pictures that showed little the end-on view did not. The flight animations had been drawn in every run since they were added, but no list named them, so no report showed them. The keep-out drawing stood in for the airflow without showing any.

**Change.** Every view the project names is now required, not two of them. A view's path may be a pattern (`results/anim/*.gif`, with a `min`), so every flight's animation is shown. `report.blocks` in `requirements.json` names the author blocks every report must have (verdict, a figure, assumptions, open items), and `report check` refuses a report without them. The craft's views are now iso, side, end-on, top and bottom with the pods level, and iso and side at 45°. An OpenFOAM solve of the half craft in hover (`sim/bicopter/flow.py`) replaces the keep-out pictures with air-speed slices. It is cached by a hash of the craft's surfaces, so its two hours run only when the shape changes, and its solver runs go through the machine's scheduler. The keep-out pictures are still drawn as the check's evidence.

**The part's page shows completion, not the verdict.** Its pill had said supported, refuted or inconclusive, which only says whether the criteria pass: an iteration with no report at all showed supported. It now shows the elements of a complete report done over their total (for example 61/68), with what is missing on hover.

**Open items read as questions and answers.** An answer row showed only its reply and an id such as `airframe/10#4`. For an item carried twice, the question lay two iterations back, and `tool show` printed it as "None: None". So airframe/9's bearing-retention item was carried through two iterations as "Not touched" without anyone seeing what it was. The section now splits into Answered here and Still open. Each row shows the original question, the iteration that raised it, and how many times it has been carried.

**Drawing code no longer makes runs out of date.** Faults, ranges and impact runs had counted as made on an earlier design after any edit to a tracked file. Two edits to the airflow drawing (`sim/bicopter/flow.py`), which those runs never execute, each cost about 45 minutes of reruns. They now count only files their own steps read, by the step cache's records. On airframe/11 all 55 faults have records, and none reads the airflow or animation code. A review (by a subagent) found the first version unsafe. It looked the reads up afterwards in the step cache, so a run with `--again`, which is never traced, borrowed older records and could miss a file the code had since started reading. Files that a non-Python program finds were invisible too. The reads are now kept with each trial (`trial_read`, with a `traced` flag). An untraced run counts every file, and so does any file other than Python. The lesson: record provenance at the time of the run, rather than reconstructing it later from a shared cache.

**Steps are held to the parameter values they read.** Caching on whole files made `params.py` a dependency of every step. A touchdown-speed fault reran `craft.py`, the layout check and the pod fit, about 19 minutes of a fault pass, though none of them reads that value. The trace now replaces the module's dicts in place with recording dicts and keeps a hash of each value read, down to the dict key. Reading the module by top-level name alone was not enough, because `craft.py` reads `LOADS` (for `gyro_Nmm`). Two details mattered. First, keep the first read of a value, because a step that changes a value and reads it again otherwise never matches. Second, treat anything that sees a dict whole (iterating, copying, `len`) as reading all of it. Checked by running `craft.py` and the gear check with and without recording: the outputs are identical. The first version still let a fault through: `craft.py` hashes the bytes of `params.py` into `craft.json`, and because the step also imported the module, that read was dropped. Its cached `craft.json` then disagreed with the faulted design, and the flight step refused it ("servos travel only 40°" in airframe/11). The fix holds a step to the whole file when it opens the file more often than it imports it. The lesson: a value cache can only drop a file read it can attribute to the import. Any other read of the same file has to keep the whole-file dependency. The cost was that `craft.py` again reran for every value of `params.py`. So `craft.made_from` now hashes only the values the craft is made from (`PARAMS_USED`), and the run stops if the trace shows it read one the list leaves out. A hand-kept list stays safe only with that check against what the run actually read. (2026-12-21) The parameter modules are now found by a naming rule, every `CAD/*/params.py`, in place of one hardcoded bicopter path, so that a second craft's steps are held to values too. A list in each project's config was rejected: one more thing to forget, where a name convention cannot drift.

**Why flights were never reused in ranges (airframe/11).** `flights.py` came from the cache 0 times in 26 range trials, and that pass cost about 3,000 s of step time. Comparing its cache entries showed two causes, neither a real input. First, the simulator, which is not Python, writes `fly.log` and `flights.py` then reads it. The trace saw only the read, so every entry depended on a log that differs from run to run. Second, `evidence.write` opens every loaded module to hash it. That counted as reading `params.py` as text, so every evidence-writing step depended on the whole file, and only `craft.py` gained from the value cache. Now a file changed after the step began is an output, and evidence marks its own hashing. The start time is taken exactly, not with a margin: a margin would turn an input written just before the step into an output, which is a wrong hit, whereas a lagging file time only costs a miss. Lesson: before trusting a cache, compare the recorded inputs of entries that should have matched.

**Load-only faults no longer re-solve the FEM.** In airframe/11, five of the six frame FEM runs in a fault pass (about 250 s each) were touchdown-speed faults. They gave the same stiffness problem with larger loads. The solver is linear elastic, so `fea.py` now solves at unit load, keeps the fields by input deck, and scales them. Trials reuse the kept fields; the real run still solves twice. This is valid only while the model stays linear: contact or large deflection would have to bypass it.

**Edits to the store's own code no longer clear the step cache.** Almost every step imports `store.py` through `evidence.py`, so every edit to the store's records or pages invalidated every cached step. A full fault rerun took about 40 minutes where cached entries would have answered. `evidence.py` already left these record-keeping modules out of each result's inputs, while the step cache left out only the scheduler client. Both now use one list (`common.RECORD_KEEPING`).

**Lesson.** A minimum count lets a report pass that lacks what a reviewer needs. Name what a complete report holds, in the project's files, and let the check refuse anything less. A figure that exists but is not listed is as good as missing.

## One Catalogue of Physical Items (2026-12-21)

**Problem.** The owner wants a bill of materials that holds both the files to print and the hardware, electrical and electronic parts to buy. The store's parts are subassemblies, not items. What a BOM needs was spread over five places in five shapes: `PRINTS` (printed pieces, nearly a fabrication list), `STANDINS` (bought items as name, mass and box), `estimates.json` (the supplier behind each mass), the `bought()` geometry of each part, and comments (`power_wiring` as 45.8 g of module, leads and regulator; `hardware_r` as about 16 M2 to M2.5 bolts). Nothing gave one physical item one name.

**Change.** `CAD/bicopter/components.py` lists every item once, with its kind, part number (`None` while not chosen) and estimate. It also says which CAD bodies draw the item, or which bodies' mass already includes it. A check (`report/catalogue.py`) refuses any body of the craft that no item accounts for, an item that names a body, estimate or print that does not exist, and a print entry that no item makes. The bodies were not renamed after items. One printed pod is three bodies split to weigh it, and one body (`pi_navio`, `power_wiring`) can hold several bought items. So the catalogue maps items to bodies, not names to names. It is a Python dict, so a later step that reads it can be held to the values it reads, not the whole file.

**Shared items (2026-12-21).** To let several craft share a few components and nothing else, what an item is (kind, title, part number) moved to `CAD/common/library.py`. A craft's catalogue takes an item with `use(id, ...)` and adds only where it sits in that craft. A string reference such as `"use": "common:motor"` resolved by the checker was rejected: the catalogue is Python, so an import does the same work, and a wrong id fails at once. `use()` refuses to set the identity keys, so one craft cannot quietly change a part number the others rely on; the checker repeats that test for entries edited by hand. Estimates were not shared. Each names the design values it sets (`sets`, in the project's `params.py`), so an estimate belongs to a project even when the item is shared. The craft's frame class moved from the firmware item's title to its parameters item, because the firmware is shared and the frame is not.

**What the first run found.** `PRINTS` still lists a "joint block", two to a craft. Since the joint went to the shaft drive, no block is in the craft: `block.json` is only the FEM's housing with a disc of bulkhead. So the printability check has been judging a part that is not built. It is left as it is until airframe/12, because changing `PRINTS` now would make airframe/11's print results out of date. Nine bought items have no part number yet: the ESC, the capacitor, the Pi, the receiver, the leads, and every fastener.

**Software is an item (owner, 2026-12-21).** The craft's software had no entry, though the simulator flies one exact firmware and parameter file. Outside software starts as a name and version string (ArduCopter 4.7.3; the ESC firmware is not chosen). The project's own files are named by repository path, must be tracked by git, and are listed with the commit that last changed each, so the reference comes from git rather than being typed. The balloon controller has no hardware to run on yet (Lua on the flight controller or a program on the Pi is not decided), and the catalogue shows that as `runs_on: None`.

**Two questions per item, not a case per kind.** The first version added software as a special case beside the physical items, with its own keys, and gave git references only to software. A review against the owner's rule (project files need git references) showed that printed parts' generators and scripts are project files too. Every item answers the same two questions: what it is (`ref` made outside, or `files` made here) and where it sits (`bodies`, `within` a body, or `runs_on` an item). A table says which answers each kind allows. The check became one loop with no branch per kind, printed parts gained git references, and software counts by its host (two ESCs, two firmware loads). The lesson: when a new kind needs its own branch, look for the question the existing kinds already answer.

**Lesson.** A list that a check compares with the model stays complete. A comment beside a mass goes stale without anyone seeing.

## Checks Changed After Locking (2026-12-17)

**Problem.** A check fixed after locking was reported as one line naming every criterion whose result file reads the changed file: airframe/8 listed 28 criteria as "may depend on it" for a change that touched a few. The reviewer could not tell what the change actually did. Nothing asked why the check changed either.

**Change.** `tool impact` runs the plan in a scratch copy with only the changed check rules put back as they were at locking, and the design as it is now. It compares every criterion with its present result, and the warning names only the criteria that moved, with both values. Each changed check file also needs an agent note giving the reason (`note add --check`). Both are Not finished work, so `report check` refuses a hand-over without them.

**Why a counterfactual run, not a static trace.** File-level tracing already existed and was the source of the over-broad list: one shared file, such as `params.py`, is an input to nearly every result. A finer static trace, from rules to the result keys they feed, would need every check script annotated. Re-running with the old rules costs one plan run, which the step cache mostly serves, and it answers the question directly.

**First use.** On airframe/8, `impact` found that the locked joint check crashes (it read bulkhead keys that boom/7 removed), so with it nothing after the joint check could be compared. The run then says where the locked plan fails, rather than treating the criteria after that point as unchanged.

**Trial kinds checked in code, not the schema.** The `trial` table listed its allowed kinds in a CHECK rule. SQLite can change such a rule only by copying the table, so adding `range` and then `impact` each needed an upgrade, and the rule never caught a real mistake. The list is now `store.TRIAL_KINDS`, checked in `trials.run()`, and a misspelled kind still fails when written. This is safe because the server owns the database and every write goes through `store.py`. Lesson: in a store with one writer, a set of values that grows belongs in code, and a SQLite CHECK only fits a set that will not change.

**Limit.** A file that holds both design and check can only have its declared CHECK_RULES names put back. A change to its top-level script cannot be separated from the design, and `impact` refuses it.

**Craft faults that tested nothing.** The battery faults of `requirements.json` set the battery stand-in but never reran `bay.py`. Since the bay was designed, `bay.py` is what writes the battery into the layout, so the faults ran on an unchanged craft and were missed in battery-rail/6: craft-mass, craft-com, craft-clash and craft-undeclared. Adding the step fixed it. Lesson: when a generated part takes over from a stand-in, every fault that sets the stand-in must also run the new generator. A missed fault is the symptom to look for.


**Structural solves run side by side, not threaded (2026-12-19).** CalculiX's threads (`OMP_NUM_THREADS`) shortened one frame-FEM solve by only about 10 % (22 s to about 19 s): its default solver does not parallelise at these model sizes. The step was waiting on a pool of 4 workers for its 16 solves. Running every solve at once, one per core, cut the frame FEM from 142 s to 106 s with identical results; the rest is serial model building, meshing and post-processing. **Steps run side by side by their recorded files (2026-12-19).** The step cache already traced what each step reads and writes, so those records give the dependency graph without any declaration in the plan. A full uncached airframe trial went from 567 s to 258 s with the same results, except K11's usual flight-to-flight variation. The first attempt found no parallelism at all: every Python step lists the folders on its import path, and a rule that counted any write below a listed folder chained every step to the one before. A listing sees only the names directly in a folder, so only a file written there can change it. Records can be out of date, so a traced run checks its order against the new records and reruns in order from any step that started too early; an untraced `tool run` relies on the out-of-date check of results instead. **Nested parallelism froze the machine twice; heavy solves now share a machine-wide budget (2026-12-19).** Each layer of parallelism was sized to the core count on its own: faults or range ends (4 at once), steps of one run (4), and a step's FEM solves (one per core, 16). Multiplied, they could start over 200 CalculiX processes. A single frame FEM on its own peaked near 32 GB, 16 solves at about 2 GB each, so two overlapping fault runs passed the 58 GB of RAM. With only 2 GB of swap, the kernel's out-of-memory killer could barely run: its report took 7–9 minutes a line, and the machine froze until it was power-cycled. Memory, not cores, bounds these jobs. Each mesh and solve now takes a slot first (`report/budget.py`). A slot is a lock on a file in one folder, shared by every process and freed by the kernel if its holder dies. There are half the RAM over 2.5 GB slots, 11 on this machine. Each layer keeps its own parallelism, but together they cannot pass the budget. Lessons: size parallel work by its scarcest resource, measure a heavy step's peak memory before nesting it, and put the limit where every layer shares it, not in each layer. The first run within the memory budget then failed all three simulated flights: the real-time ArduPilot SITL lanes, running beside 11 single-threaded solves, the layout check and SolidCraft, were starved of CPU. Their estimator fell behind (EKF failsafe, "GPS glitch or compass error"), two flights drifted 20–30 m, and one never finished landing. A real-time simulator needs a guaranteed core, so each SITL lane now takes a budget slot and CalculiX runs at `nice 10`. A flight failure in a busy run is not evidence about the airframe until it repeats on a quiet machine.

**Figure-only changes no longer put results out of date (2026-12-19).** A check file names its drawing-only functions in `FIGURES`; their bodies leave the file's meaning, unless something outside them and `main()` uses them. This removes the impact-and-note round that a relabelled view used to cost.

**Layout figures draw the downwash keep-out (2026-12-19).** Each duct's keep-out is drawn see-through blue, parts inside red and excused ones orange, pods level and at the worst tilt, end-on and along the tilt axis. A trial about the keep-out now shows what it is about. Trial pages lead with their note, as the trial's question, and a table of the criteria that differ from the design's own results.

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
- Store iterations `bicopter/airframe/6` to `8`, `bicopter/tilt-pod/1`, `bicopter/boom/6`, `bicopter/gear/5` and `bicopter/boom/7` (local database, not in git) — 2026-12-16
- Project tools `report/storedb.py` and `report/test_all.py` — 2026-12-16
- [Bicopter airframe specification](../../../../CAD/bicopter/PLAN.md) — 2026-12-16

- **`--only` can leave a trial measuring stale geometry (airframe/9).** A trial with `--set rotor_span=…` that kept only the check steps skipped the generators (`pod.py`, `joint.py`, `gen_standins.py`). The checks then measured the 266 mm parts placed at the new span, and reported overlaps that were not in the design, without a warning. Until the tool refuses or warns, keep a changed value's generators in `--only`. A fix: when a `--set` value is read by a step that `--only` leaves out, warn and name the step.
- **Trials get their own pages (2026-12-19).** A trial's figures were kept but never shown: the report showed a trial only as a row of the trials table, so the inboard-servo variant of tilt-joint/7 could not be seen beside the design until it was run as the design. Each trial now has a web page with what it changed, its criteria and measures, and every figure grouped by folder, linked from the trials table and a list at the report's top. The PDF keeps the table alone, since a printed report cannot follow links.
- **Faults go stale when the design moves under them (tilt-joint/7, 2026-12-19).** Three inherited faults stopped failing their criteria: one set `rotor_span` after it became derived from the reach, so the pods no longer moved; one pushed a wire foot into the downwash after the feet were excused from it; and one thrust fault fell short once J4's limit changed. `tool faults` reported them as missed, which is how they were found. A fault written as a literal value (`reach = 19.4`) is tied to the design as it is: it must be resized when that value changes, since `--set` cannot express "4 mm less than now".
- **Exploded, labelled views (2026-12-19).** The joint's whole and section views showed a tangle of sub-parts that a reader could not name. `cadcheck.exploded` moves bodies apart along an axis and `cadcheck.labelled` names them in the margins, each line ending on its body. The end is found from a second render with every body painted its own colour: SolidCraft's shading keeps the hue, so each pixel's chromaticity says whose it is, and the line ends at the visible point deepest inside that body's outline (a bounding-box centre can fall in the hollow of a coupling or block). Labels sit over their parts and are pushed apart only where they would collide, so the lines run nearly straight and do not cross. Changing `cadcheck.py` marks every locked result out of date, since the checks import it: `tool impact` and a note are needed even for a figure helper.
- **The flights are not exactly repeatable (found 2026-12-19).** Two runs of tilt-joint/7's unchanged design gave K12 0.043 and 0.049 m (limit 0.1). A difference between variants of that order is noise.
- **The tune is a design value (2026-12-20).** ArduCopter's gains were left at the defaults inside `sitl.sh`, and the balloon controllers' gains were constants in their scripts, so no trial could vary them. They now sit in `params.py` (`TUNE_AP`, `TUNE_HOLD`, `TUNE_LAND`): `flights.py` writes `TUNE_AP` to a parm file loaded last, and `balloon_flights.py` passes the other two. The stock values written out flew as before (settled 0.055 against 0.047 m, rotor power 122.3 W in both), well inside the run-to-run spread above. The balloon holds now report rotor power too. About 17 W, against 122 W without the balloon, so a tune's energy should be scored mainly on the holds.
- **Parallel SITL runs took the same ports (found 2026-12-20).** `flights.py` picked an instance by binding its ports and letting them go, so two runs starting together could both pick it. Three tune sweeps started at once lost 8 of 9 flights to "timed out waiting for ArduCopter's messages". Faults and ranges run up to four plan copies at once, so earlier flight results may have been hit the same way: a lost flight counts as failed, which can make a fault look caught or a range look as if it overturns a criterion. Each instance is now locked for its process in `/tmp/droneship-sitl-UID`, as the solve slots are. Treat a flight failure in an older fault or range with suspicion unless its log shows a real flight.
- **Two flight runs in one plan emptied each other's logs (found 2026-12-20).** `flights.py` wrote its logs to `flights/` beside its result and emptied that folder first. flight-control/1's plan flies a second set at the slow actuator ends beside the craft check's own, and the step scheduler ran them side by side, so each run deleted the other's logs and `tool run` marked the slow results out of date. `--logs DIR` now gives each run its own folder. The fault runs hit a second trap: a fault that changes `params.py` but names only the flight steps leaves `craft.json` stale, and the flights refuse to run. Such a fault must also name `craft.py`.
- **A plan step that repeats a project step runs once, where the plan puts it (found 2026-12-20).** flight-control/1's plan began with `craft.py` so its own flights had a current craft. The project check also runs `craft.py`, after the CAD generators and `gen_standins.py`, and the two identical steps ran once, at the plan's position: before the stand-ins were regenerated. Ranges that change a stand-in's mass then flew a stale `craft.json`, and the flights refused to run. A plan that needs a project step's output must list the whole chain before it, in the project's order. A warning from `tool run` when a plan repeats a project step out of order would catch this.
- **Balloon flights beside SITL starved it (found 2026-12-20).** `balloon_flights.py` flies its cases on a process pool as wide as the machine. flight-control/1's plan runs two more of them beside the SITL flights, and ranges run several plans at once, so the real-time SITL lanes lost the CPU. Flights ran past their 400 s timeout and counted as failed, and ranges reported full thrust at both 6 and 10 N as overturning the flights, which direct runs at those values did not repeat. Its workers now run at `nice 10`, as CalculiX does. A range whose flights took near 400 s should be rerun before it is believed.
- **Corner steps made `tool ranges` repeat itself (2026-12-21, fixed).** flight-control/2's plan flies the balloon at four corners whose `--set` fixes thrust, inertia, lag, servo speed, backlash and dead band. The ranges reran those steps for each of these estimates and took about 85 min. An estimate now names such steps with `fixed_by`, and they are left out for it.
- **A group's joint effect was hidden once its members ran alone (2026-12-21, fixed).** Four joint-play estimates at their worse ends together failed one burst landing in flight-control/2. The group was therefore split, each member passed alone, and the report said nothing of the group. `tool ranges` now prints it, and it is a warning.
- **New criteria can escape every range (2026-12-21, fixed).** `corners.py` was in no estimate's `steps`, so its four criteria were never tested against rotor torque or drag, and nothing said so in the terminal. That is now a warning, and naming the step makes the old runs out of date.
- **An `open` block without `items` broke its page (2026-12-21, fixed).** `block add` took it, and the web page then answered 404 and the build failed. flight-control/1 had one, so its open items were never shown to flight-control/2 on opening. Such a block is now refused.
- **`tool try --only layout` gives stale masses (2026-12-21).** It skips the steps that regenerate the parts, so every variant of airframe/10 first showed the same 595.6 g, with no warning. Use `--only CAD/bicopter`, which keeps the generators and leaves out the flights. Not fixed.
- **`tool ranges` needs plain numbers.** An estimate cannot vary a `params.py` value written as a sum; it stops with an error that says so.
- **Check a pass near its limit on a second mesh.** airframe/9's 9.2 MPa against 9.5 was within the scatter between meshes.
- **Editing `params.py` during a direct flight run voids it (2026-12-21).** `evidence.write` refuses the result at the end, after the full run. Explore with `tool try`, which works on a copy.
- **`tool ranges --full --only ID` still runs one end (found 2026-12-20).** flight-control/1 needed both ends of rotor-lag, because its roll D fails at the fast end too, but the run reported "low end not run, as the high one is worse". `worse` holds one direction per estimate. An estimate whose two ends can each break a different result needs both run; until the tool does that, fly the other end directly and say so.
- **One CPU budget for all batch work (2026-12-20).** After the starvation above, the count showed the cause: ranges run up to 4 plan copies, each runs up to 4 steps side by side, and each balloon step opened a pool as wide as the machine (16 logical CPUs). That is about 190 workers on 8 physical cores, so a 48 s balloon step took 500-700 s, and at about 100 MB a worker it neared 20 GB. The machine-wide slots now number one less than the physical cores (7 here, by the owner's choice), and every CPU-bound process takes one: CalculiX solves, SITL lanes and each balloon-flight worker. CalculiX runs single-threaded, since threads gained only about 10 %. Alone, a balloon step now takes 66 s instead of 48 (hyperthreads were worth about 27 % on an idle machine); under load it no longer thrashes. The outer layers (copies, steps) still start their processes, which wait idle for a slot.
- **One scheduler in the store server replaces the slots (2026-12-20).** The slots were lock files that every process polled. Each layer had added its own parallelism in a separate task (steps side by side, solves at once, a pool per balloon step, copies for faults and ranges). Each change made sense alone, but nothing owned the machine's cores, so the layers multiplied. The lesson: decide who owns a shared resource before adding parallelism; the database already had one owner, and compute now has the same one. Work is still declared as command lines, so a step stays easy to read and replay, but the server starts every heavy command (`report/scheduler.py`) from one queue, ordered by kind: SITL lanes, then solves and CAD, then batch. Measured with the tilt-joint FEM, three SITL flights and the balloon flights started together: the lanes ran first, the limit held at 7 cores, and every result matched a run on its own (flights 0 of 3 failed, hold 17.09 W, 54 landings, none failed). Four findings:
  - **Linux does not kill children when their parent dies.** They pass to init. `PR_SET_PDEATHSIG` kills only the direct child, and it fires when the *thread* that forked exits, so jobs must be started from one long-lived thread, never from a request thread. SITL's background processes survived the server's SIGKILL until each job got its own systemd user scope and a wrapper that empties the scope through `cgroup.kill` on its death signal. That combination, tested, leaves nothing behind.
  - **Lease per task, not per pool.** A balloon step that leased 6 cores for its whole pool kept two SITL lanes and the FEM waiting 70 s, because priority only acts when cores return to the queue. One core per case, a few seconds each, lets lanes in between.
  - **A real-time lane was counted as 1.5 cores** (ArduCopter, the physics model, the flight script), an assumption that timing later corrected to 0.5 (below).
  - **A server too old to schedule must be an error, not a quiet local fallback,** or a forgotten long-running server silently brings back the unlimited case.
  Stage 2 made plans and steps jobs too. A plan command submits itself and follows its output, so it is listed, Ctrl-C cancels it, and closing the terminal does not. Its copies stay threads in its one process. Each step is a job from a pool of its own, as many as the cores. Two design choices, with their reasons:
  - **Steps hold no core.** A step mostly waits on the solves and lanes it asks for; if steps took cores, a few of them could hold every core and wait forever for their own solves. Their own Python is bounded by the number of steps instead.
  - **The server runs the `tool` process, not the plan code in its own threads.** A server can run for days, and plan code in its threads would be whatever version it started with, so an edit to `trials.py` would silently not apply until a restart.
  Cancelling cascades by ownership: the plan's scope dies, its steps' owner is gone so they are cancelled, and so on down to solves and lanes. Stage 3 added the view: `/jobs` in the web report and `tool jobs` show the live jobs as a tree, and `tool cancel` or a button cancels one. The tree costs nothing to keep: a job's parent is the job whose systemd scope its owner process runs in, read from `/proc/PID/cgroup`, so no caller has to say what it belongs to.

**Stage 4 measurement (2026-12-20, flight-control/1).** The full chain under the scheduler took 119 min, against 49 min on the old nice-and-slots system: run 7.0 min (was 4.1), `faults --again` 22.3 (13.9), `ranges` 66.0 (19.0), `ranges --full` on rotor-lag and servo-speed 23.9 (12.5). The verdict stayed supported, no fault was missed, and full thrust 6 N, rotor inertia ×1.7 and servo backlash 1° still overturn a pass.

The comparison is not controlled: how much each run took from the step cache was not recorded, and the checks were edited between them.

**Cap and lane size, timed alone (2026-12-20).** Uncached steps through a scratch server on the 8-core, 16-thread machine; light is one `flights.py` and two `balloon_flights.py`, heavy is two and three. One run each, except light at 7 cores (two).

| Cap | Lane reserves | Light | Heavy |
|---|---|---|---|
| 7 | 1.5 | 193, 199 s | 336 s |
| 8 | 1.5 | 171 s | |
| 8 | 0.5 | 139 s | |
| 12 | 1.5 | 132 s | 226 s |
| 12 | 0.5 | 128 s | 181 s |
| 16 | 1.5 | 136 s | |
| 16 | 0.5 | | 172 s |

- No flight failed in any run that finished; the worst settled error stayed at 0.038–0.048 m, against a limit of 0.1, with no trend. The balloon results were identical.
- **A lane uses about 0.5 core, not 1.5.** Three lanes kept 1.4 logical CPUs busy, so three lanes at a cap of 7 left two cores for everything else. This corrects the 1.5 above.
- Hyperthreads help this work: 12 beats 8. 16 gains only 5% more and leaves nothing spare.
- The scheduler itself costs nothing measurable: a balloon step alone took 59 s with it and 60 s without.
- `http.server` lets only 5 connections wait to be accepted. At a cap of 16 the workers overflowed that and their requests were reset. The store server now allows 1024.
- **Decided by the owner:** the cap is now three quarters of the logical CPUs (12 here), and a lane reserves 0.5.
- **A pause in the physics corrupted flights, and the new load exposed it.** The first plan run at 12 cores failed all three slow-actuator flights of flight-control/1; 24 later flights with the same inputs passed. SITL and `backend.py` run in lockstep, but after 1 s without an answer SITL asks for the frame again. A backend that was only paused then answered twice, and SITL read every later sensor message a step late. One 1.5 s pause reproduced the failure (hover wobble 1.44° against 0.92°, then control lost on the first move). With each frame answered once, ten such pauses change nothing (`report/test_sim.py`). Flights before 2026-12-21 that failed on a busy machine, `ranges` included, are therefore suspect.
- **Score how near a flight is to failing, not only whether it failed.** Pass or fail made this look like chance. The hold's wobble repeats to about 0.02°, so the bad run stood out at once as a different system (`flights.py`, `wobble_deg_worst`).
- **Record as inputs only what computes a result.** An edit to `jobs.py`, which says when work runs, had put every result out of date. It is no longer an input, to results or to cached steps.
- Not covered: FEM solves, which lean on memory bandwidth and may not gain from hyperthreads, and why `ranges` slowed 3.5 times.
