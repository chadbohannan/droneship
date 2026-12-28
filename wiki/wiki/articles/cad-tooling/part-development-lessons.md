# Lessons from Developing Parts

What designing the bicopter's parts and controllers taught about trials, checks, faults and simulated flights.

## Overview

These lessons come from iterations of the bicopter, each cited where it was learned. The short rules drawn from them are in the [Design Iteration Store](design-iteration-store.md#working-rules); this page keeps the cases behind them.

Read it before writing a new check or a fault, or when a search stalls. The groups run from the search for a design, through checks and faults, to flights.

## Searching for a Design

### A controller

From the [balloon flight controller](../builds/bicopter-balloon-flight.md#balloon-flight-controller), 2026-12-15:

- **When a parameter search stalls, trace one failure.** Several searches over gains found no setting that passed every case, because the cause was in the structure. One flight logged at full rate showed it: the controller was reacting to the craft's own swing.
- **Sample a trace faster than the motion.** At one sample a second the same log suggested an unknown torque. At ten a second it showed a one-second oscillation.
- **Retest a rejected idea once a confounding fault is fixed.** Leaning sideways failed at first and later proved essential.
- **Remove each part in turn to see whether it is needed, under realistic conditions.** A rule that made no difference with ideal sensors raised passes from 0 to 17 of 45 with sensor errors. Repeat such comparisons over several random sets; one set gave a misleading count.
- **Passing every limit can mean a limit is missing.** The first version passed while spinning. Add the limit; do not excuse the behaviour.

### The bulkhead

The bulkhead (`bicopter/boom/6`, 2026-12-16) was the first part taken from start to finish with these tools.

- **Explore outside the iteration.** A scratch copy of the repository and a short parameter scan compared about 20 variants at under a minute each, while other iterations ran on the untouched files. Only the variants that mattered were repeated with `tool try`.
- **Small faults found two broken checks.** The new fit check compared the bulkhead only with itself, so a plate pushed 0.1 mm into the joint gave no overlap. The balloon check stopped with an error, instead of failing, when the craft could not stay up. Neither would have shown on a passing design.
- **Look at the stress picture before locking.** It showed slender legs in compression, which led to a buckling check that the numbers alone had not asked for.
- **Most of the waiting is the craft-wide check and its faults:** about 4 minutes for one run and 15 for the faults, against 1 minute for the bulkhead's own checks. They run again for every part although most of the faults test the craft, not the part.

### Variants and trials

- **Trials compared only criteria (until 2026-12-18).** The trials table showed each variant's value for every criterion, so a choice between designs that all pass, such as three tilt joints, rested on what the table could not show: mass, part count, assembly steps, free play and the flight it allows. Inventing limits to put them in the table would have turned preferences into pass and fail. Criteria now carry `measures`, values locked with them but not judged, shown under the criteria in `tool trials` and the report with the best of each marked. Parts report `part_count` and `step_count` (`cadcheck.counts`); the tilt joint counted 18 things and 22 steps. The flight model gained the joint's free play and the servo's dead band, so that a variant's mechanical sloppiness shows up as hold error instead of as a number nobody can judge ([Bicopter Airframe: Tilt Servo](../builds/bicopter-airframe.md#tilt-servo)).
- **Trials made before a snapshot name no changes (found 2026-12-18).** A trial lists what it changed by comparing its source with the iteration's snapshot. tilt-joint/6's first four trials ran before any snapshot existed, so each read "the design as it is" though its values were set and its results differed. Since the same day `tool try` takes the snapshot itself. Also found there: a smoke test with ideal sensors made the joint's free play look decisive, which the workflow's own flights, with modelled sensor errors, did not bear out; judge an effect with the flights the criteria use.
- **Three defects found by tilt-joint/6, and what was done (2026-12-18).** (1) Trials before a snapshot: fixed as above, with a test that fails without the fix. (2) Estimates whose steps a workflow lacks (the boom's tube stiffness, the gear's wire strength in a joint iteration) were listed as not finished, which no run could clear; they are now "not in this workflow" and not counted. (3) Faults run in parallel stopped at steps that ran when retried alone. A full parallel rerun did not reproduce it, so the cause is unknown; a stopped step now prints its error, so the next one will show what happened. Treat a stop with no error shown as a tooling fault to investigate, not a caught fault.

## Checks and Faults

### Rebuilding a store

On 2026-12-16 the pod, joint and airframe evidence was rebuilt on a machine whose store lacked them (`bicopter/tilt-joint/4`, `tilt-pod/6`, `airframe/7`).

- **Keep workflows and check scripts in git.** The CAD, craft checks and flights reran unchanged. The test workflows and the strength scripts existed only in the other store and had to be written again, with limits that may differ. They now sit in each part's folder, as `workflow.json` and `strength.py`.
- **An estimate can have a different worse end for each check.** Low thrust is worse for flight and high thrust for strength, but `estimates.json` allows one `worse`. The range test therefore tried 6 N only and missed that 10 N, with the other loads and the stiffness at their bad ends, uses the pod's whole allowance for lost tip gap.
- **Size a fault from the load's parts.** The gyroscopic moment does not grow with thrust, so stress is not proportional to it. Faults sized in proportion fell short and were reported as missed.
- **Finish a part before linking it.** A part used by another iteration is frozen. A fault corrected after that runs, but the report ignores it.
- **Solve a deciding case twice.** One FEM run gave 380 MPa at a single point where every repeat gave 9.5 MPa. Neither the solver (40 repeats) nor the mesher (24) reproduced it, and the cause is unknown. `CAD/bicopter/fea.py` now solves each case twice and stops if they differ.

### Checks that were missing or misread

- **Printability was assumed, not checked (until 2026-12-18).** airframe/8 was the first complete airframe, and every check on it was of fit, strength, mass or flight. Each part's notes said how it lies on the bed, but nothing measured whether it could be printed that way. `report/printable.py` now meshes a body from SolidCraft at a 0.02 mm chord, turns it to its pose and measures bed fit, overhang past 45°, wall thickness and pieces; `PRINTS` in `params.py` gives each part's pose, and the airframe workflow runs `prints.py`. Its first run found every part fits and is one solid, but four of the five structural parts need support ([Bicopter Airframe: Printability](../builds/bicopter-airframe.md#printability)). Two measuring lessons: a faceted curved wall reads thinner than it is by up to twice the chord, so thin area is counted only past that; and the overhang's total mixes hole tops with ceilings, so the largest single patch is reported as well.
- **Check that the part is there, not only that nothing is wrong with it (2026-12-24).** The first 3D drawing of the slim duct arm was extruded the wrong way, out past the motor. Fit, screw access and clearance all passed, because a missing arm touches nothing; the picture showed it. `sim/arm_solid.py` now also measures how much of the arm's place is filled.
- **Check a pass near its limit on a second mesh.** airframe/9's 9.2 MPa against 9.5 was within the scatter between meshes.
- **Faults go stale when the design moves under them (tilt-joint/7, 2026-12-19).** Three inherited faults stopped failing their criteria: one set `rotor_span` after it became derived from the reach, so the pods no longer moved; one pushed a wire foot into the downwash after the feet were excused from it; and one thrust fault fell short once J4's limit changed. `tool faults` reported them as missed, which is how they were found. A fault written as a literal value (`reach = 19.4`) is tied to the design as it is: it must be resized when that value changes, since `--set` cannot express "4 mm less than now".

### Recording a redesign as a part iteration: check each inherited criterion (2026-12-22)

tilt-joint/8, the first of the six iterations that record airframe/11's parts, copied tilt-joint/7's criteria and locked them; but the joint had been redesigned to a printed shaft on bearings with no block fasteners, so J6 (fastener hold margin) measures nothing and the check writes null. Locked criteria cannot change, so tilt-joint/9 was opened with J6 dropped. Two lessons. When an iteration records a design made elsewhere, read each inherited criterion and fault against the design before locking: the faults written for the old block (thinner plate, servo screws into the coupling) also no longer fit. And a null result crashed the store's evaluation; it now counts as no result ("not run"), never a pass or a fail.

Also found: siblings pinned to each other froze each other, since a pin counted as a use; a "context" pin no longer freezes. With flights at the root only, the joint's craft check took 79 s.

### An assembly's copies of its parts' faults go stale (airframe/12, 2026-12-23)

The airframe's workflow carried its own copies of each part's faults, written for older part designs: one named a criterion airframe/12 had dropped (P9), so `tool faults` refused, and others were sized for limits and designs since changed. They were rebuilt from the six parts' current workflows, keeping the criteria the airframe holds, and all 53 were caught at the first run. While each part's fault lives in two workflows, both must be resized together; carried criteria (the airframe citing its parts' results) would remove the copy.

## Simulated Flights

- **The flights are not exactly repeatable (found 2026-12-19).** Two runs of tilt-joint/7's unchanged design gave K12 0.043 and 0.049 m (limit 0.1). A difference between variants of that order is noise.
- **The tune is a design value (2026-12-20).** ArduCopter's gains were left at the defaults inside `sitl.sh`, and the balloon controllers' gains were constants in their scripts, so no trial could vary them. They now sit in `params.py` (`TUNE_AP`, `TUNE_HOLD`, `TUNE_LAND`): `flights.py` writes `TUNE_AP` to a parm file loaded last, and `balloon_flights.py` passes the other two. The stock values written out flew as before (settled 0.055 against 0.047 m, rotor power 122.3 W in both), well inside the run-to-run spread above. The balloon holds now report rotor power too. About 17 W, against 122 W without the balloon, so a tune's energy should be scored mainly on the holds.
- **Parallel SITL runs took the same ports (found 2026-12-20).** `flights.py` picked an instance by binding its ports and letting them go, so two runs starting together could both pick it. Three tune sweeps started at once lost 8 of 9 flights to "timed out waiting for ArduCopter's messages". Faults and ranges run up to four workflow copies at once, so earlier flight results may have been hit the same way: a lost flight counts as failed, which can make a fault look caught or a range look as if it overturns a criterion. Each instance is now locked for its process in `/tmp/droneship-sitl-UID`, as the solve slots are. Treat a flight failure in an older fault or range with suspicion unless its log shows a real flight.
- **Two flight runs in one workflow emptied each other's logs (found 2026-12-20).** `flights.py` wrote its logs to `flights/` beside its result and emptied that folder first. flight-control/1's workflow flies a second set at the slow actuator ends beside the craft check's own, and the step scheduler ran them side by side, so each run deleted the other's logs and `tool run` marked the slow results out of date. `--logs DIR` now gives each run its own folder. The fault runs hit a second trap: a fault that changes `params.py` but names only the flight steps leaves `craft.json` stale, and the flights refuse to run. Such a fault must also name `craft.py`.
- **A pause in the physics corrupted flights, and the new load exposed it.** The first workflow run at 12 cores failed all three slow-actuator flights of flight-control/1; 24 later flights with the same inputs passed. SITL and `backend.py` run in lockstep, but after 1 s without an answer SITL asks for the frame again. A backend that was only paused then answered twice, and SITL read every later sensor message a step late. One 1.5 s pause reproduced the failure (hover wobble 1.44° against 0.92°, then control lost on the first move). With each frame answered once, ten such pauses change nothing (`report/test_sim.py`). Flights before 2026-12-21 that failed on a busy machine, `ranges` included, are therefore suspect.
- **Score how near a flight is to failing, not only whether it failed.** Pass or fail made this look like chance. The hold's wobble repeats to about 0.02°, so the bad run stood out at once as a different system (`flights.py`, `wobble_deg_worst`).

## Related Concepts

- [Design Iteration Store](design-iteration-store.md) — the process and its working rules
- [Iteration Runs](iteration-runs.md) — evidence, caching, faults, ranges and the scheduler
- [Assemblies and Catalogue](craft-assemblies.md) — how parts, pins and assemblies fit together
- [Bicopter Under Its Balloon](../builds/bicopter-balloon-flight.md) — the controller these flights test
- [Bicopter Frame and Landing Loads](../builds/bicopter-frame.md) — the parts the strength lessons come from

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-16
- Store iterations `bicopter/airframe/6` to `8`, `bicopter/tilt-pod/1`, `bicopter/boom/6`, `bicopter/gear/5` and `bicopter/boom/7` (local database, not in git) — 2026-12-16

<!-- linted: 2026-12-27 -->
