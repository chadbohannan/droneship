# Iteration Runs

How a workflow's steps are run, cached and scheduled, and how the store decides whether a result still counts as evidence.

## Overview

A workflow's run, its deliberate faults and its estimate ranges can take hours, so steps are cached and run side by side. Both can quietly give a wrong answer: a cache can return a stale result, and two runs can share a port or a folder.

This page records how each was made safe, what was measured, and which faults were found on the way. Commands are in the [README](../../../../report/README.md).

## Evidence

### Checks changed after locking (2026-12-17)

**Problem.** A check fixed after locking was reported as one line naming every criterion whose result file reads the changed file: airframe/8 listed 28 criteria as "may depend on it" for a change that touched a few. The reviewer could not tell what the change actually did. Nothing asked why the check changed either.

**Change.** `tool impact` runs the workflow in a scratch copy with only the changed check rules put back as they were at locking, and the design as it is now. It compares every criterion with its present result, and the warning names only the criteria that moved, with both values. Each changed check file also needs an agent note giving the reason (`note add --check`). Both are Not finished work, so `report check` refuses a hand-over without them.

**Why a counterfactual run, not a static trace.** File-level tracing already existed and was the source of the over-broad list: one shared file, such as `params.py`, is an input to nearly every result. A finer static trace, from rules to the result keys they feed, would need every check script annotated. Re-running with the old rules costs one workflow run, which the step cache mostly serves, and it answers the question directly.

**First use.** On airframe/8, `impact` found that the locked joint check crashes (it read bulkhead keys that boom/7 removed), so with it nothing after the joint check could be compared. The run then says where the locked workflow fails, rather than treating the criteria after that point as unchanged.

**Trial kinds checked in code, not the schema.** The `trial` table listed its allowed kinds in a CHECK rule. SQLite can change such a rule only by copying the table, so adding `range` and then `impact` each needed an upgrade, and the rule never caught a real mistake. The list is now `store.TRIAL_KINDS`, checked in `trials.run()`, and a misspelled kind still fails when written. This is safe because the server owns the database and every write goes through `store.py`. Lesson: in a store with one writer, a set of values that grows belongs in code, and a SQLite CHECK only fits a set that will not change.

**Limit.** A file that holds both design and check can only have its declared CHECK_RULES names put back. A change to its top-level script cannot be separated from the design, and `impact` refuses it.

**Craft faults that tested nothing.** The battery faults of `requirements.json` set the battery stand-in but never reran `bay.py`. Since the bay was designed, `bay.py` is what writes the battery into the layout, so the faults ran on an unchanged craft and were missed in battery-rail/6: craft-mass, craft-com, craft-clash and craft-undeclared. Adding the step fixed it. Lesson: when a generated part takes over from a stand-in, every fault that sets the stand-in must also run the new generator. A missed fault is the symptom to look for.

### What puts a result out of date

**Drawing code no longer makes runs out of date.** Faults, ranges and impact runs had counted as made on an earlier design after any edit to a tracked file. Two edits to the airflow drawing (`sim/bicopter/flow.py`), which those runs never execute, each cost about 45 minutes of reruns. They now count only files their own steps read, by the step cache's records. On airframe/11 all 55 faults have records, and none reads the airflow or animation code.

A review (by a subagent) found the first version unsafe. It looked the reads up afterwards in the step cache, so a run with `--again`, which is never traced, borrowed older records and could miss a file the code had since started reading. Files that a non-Python program finds were invisible too. The reads are now kept with each trial (`trial_read`, with a `traced` flag). An untraced run counts every file, and so does any file other than Python.

The lesson: record provenance at the time of the run, rather than reconstructing it later from a shared cache.

### Figure-only changes no longer put results out of date (2026-12-19)

A check file names its drawing-only functions in `FIGURES`; their bodies leave the file's meaning, unless something outside them and `main()` uses them. This removes the impact-and-note round that a relabelled view used to cost.

- **Record as inputs only what computes a result.** An edit to `jobs.py`, which says when work runs, had put every result out of date. It is no longer an input, to results or to cached steps.
- **Editing `params.py` during a direct flight run voids it (2026-12-21).** `evidence.write` refuses the result at the end, after the full run. Explore with `tool try`, which works on a copy.

## The Step Cache

### Stale results from an incomplete record (2026-12-17)

**Found on the way: the step cache could return stale results.** It decides whether a step may be skipped by recording which files the step opened. A Python module loaded from a valid `.pyc` is never opened as source, and `__pycache__` was skipped, so a step that imported `params.py` could be reused after a parameter changed. Five trial and fault tests failed or passed depending on whether bytecode existed. Steps now run with bytecode off and an empty cache prefix. Agent runs had `PYTHONDONTWRITEBYTECODE=1` set throughout, so their results were not affected, but any run without it could have been. **Lesson:** a cache keyed by traced file reads must make sure every input is actually read, not loaded from a derived copy.

**Steps are held to the parameter values they read.** Caching on whole files made `params.py` a dependency of every step. A touchdown-speed fault reran `craft.py`, the layout check and the pod fit, about 19 minutes of a fault pass, though none of them reads that value. The trace now replaces the module's dicts in place with recording dicts and keeps a hash of each value read, down to the dict key. Reading the module by top-level name alone was not enough, because `craft.py` reads `LOADS` (for `gyro_Nmm`). Two details mattered.

First, keep the first read of a value, because a step that changes a value and reads it again otherwise never matches. Second, treat anything that sees a dict whole (iterating, copying, `len`) as reading all of it. Checked by running `craft.py` and the gear check with and without recording: the outputs are identical. The first version still let a fault through: `craft.py` hashes the bytes of `params.py` into `craft.json`, and because the step also imported the module, that read was dropped. Its cached `craft.json` then disagreed with the faulted design, and the flight step refused it ("servos travel only 40°" in airframe/11).

The fix holds a step to the whole file when it opens the file more often than it imports it. The lesson: a value cache can only drop a file read it can attribute to the import. Any other read of the same file has to keep the whole-file dependency. The cost was that `craft.py` again reran for every value of `params.py`. So `craft.made_from` now hashes only the values the craft is made from (`PARAMS_USED`), and the run stops if the trace shows it read one the list leaves out.

A hand-kept list stays safe only with that check against what the run actually read. (2026-12-21) The parameter modules are now found by a naming rule, every `CAD/*/params.py`, in place of one hardcoded bicopter path, so that a second craft's steps are held to values too. A list in each project's config was rejected: one more thing to forget, where a name convention cannot drift.

**Why flights were never reused in ranges (airframe/11).** `flights.py` came from the cache 0 times in 26 range trials, and that pass cost about 3,000 s of step time. Comparing its cache entries showed two causes, neither a real input. First, the simulator, which is not Python, writes `fly.log` and `flights.py` then reads it. The trace saw only the read, so every entry depended on a log that differs from run to run. Second, `evidence.write` opens every loaded module to hash it.

That counted as reading `params.py` as text, so every evidence-writing step depended on the whole file, and only `craft.py` gained from the value cache. Now a file changed after the step began is an output, and evidence marks its own hashing. The start time is taken exactly, not with a margin: a margin would turn an input written just before the step into an output, which is a wrong hit, whereas a lagging file time only costs a miss.

Lesson: before trusting a cache, compare the recorded inputs of entries that should have matched.

**Load-only faults no longer re-solve the FEM.** In airframe/11, five of the six frame FEM runs in a fault pass (about 250 s each) were touchdown-speed faults. They gave the same stiffness problem with larger loads. The solver is linear elastic, so `fea.py` now solves at unit load, keeps the fields by input deck, and scales them. Trials reuse the kept fields; the real run still solves twice. This is valid only while the model stays linear: contact or large deflection would have to bypass it.

**Edits to the store's own code no longer clear the step cache.** Almost every step imports `store.py` through `evidence.py`, so every edit to the store's records or pages invalidated every cached step. A full fault rerun took about 40 minutes where cached entries would have answered. `evidence.py` already left these record-keeping modules out of each result's inputs, while the step cache left out only the scheduler client. Both now use one list (`common.RECORD_KEEPING`).

### Faults missed through the step cache, and approval below the tree (2026-12-22)

tilt-joint/9's faults first showed every layout criterion with no result, though the same faults were caught on tilt-joint/8. The step cache kept each step's written files by their path in the scratch copy, and that path holds the iteration's workspace (`report/store/work/bicopter/tilt-joint/8/...`); the step's key holds `{iter}` unexpanded, so the same step in tilt-joint/9 hit tilt-joint/8's entry and its files were put into tilt-joint/8's folder, leaving tilt-joint/9's results empty. Paths in the workspace are now kept as `{iter}`, and old entries that wrote into another iteration's workspace are skipped. The lesson: a cache key and the paths it restores must be made general in the same way; a missed fault that the parent caught on the same design points at the tool before the design. The same day the owner ruled that an iteration of a part approves the iterations of the parts under it that it needs, including a follow-up when a child iteration cannot be completed (CLAUDE.md, Approval below the tree): stopping for each child had blocked the record of airframe/11's six parts at its first one.

## Faults and Ranges

### Running them side by side

Measured on boom/7 (2026-12-17), on 16 cores. The serial batch (baseline, run, 21 faults, six estimates' ranges) took 44 minutes. With the changes below, the real run took 5.4 minutes, all faults 5.6 and the ranges 5.6, 16.6 together: about 2.3 times faster than the serial run, faults and ranges.

- **What helped:** faults and range ends run four at a time, each in its own scratch copy and store connection; they leave out steps that only draw figures; the structural solver solves each case once in a trial (the real run still solves twice and compares); the layout check runs its tilts at once.
- **What did not:** the step cache, which keeps a step's output by the exact files it read (traced through Python's audit hook), kept nothing. Every fault and range end changes a value in `params.py`, which nearly every step reads. It only pays on exact repeats, which "kept" faults already skip. Splitting the shared parameters by part would let it work.
- **The early stop never fired:** each fault already names only the steps it needs.
- **A trap it exposed:** results record the repository's Python modules loaded in the process as inputs. The layout check's figures load the store's client before the layout result is written; without figures they do not, so faults and the real run seemed to run on different checks. Record-keeping modules (`storedb.py` among them) are not inputs now.
- **Parallel runs finish in any order:** faults are listed in the workflow's order, and the tests compare runs without their order.
- A part's workflow can lack an estimate's step (floor friction named only the gear's check, not the bulkhead's). That estimate was skipped without a word; the tool now says so, and the estimate names both steps.

### Ranges across parts

`tool ranges` used to stop entirely when an estimate's `calc` named a step that the iteration's workflow lacked, as with "pod.py check" in the bulkhead's workflow. That forced running the estimates one at a time. It now leaves that part out with a note, and `--only` can be repeated. A project's estimates usually name steps from several parts, so every part iteration hit this. Tests: `test_store` (pick with `absent`; repeated `--only`).

### Faults found in the range tools

- **Corner steps made `tool ranges` repeat itself (2026-12-21, fixed).** flight-control/2's workflow flies the balloon at four corners whose `--set` fixes thrust, inertia, lag, servo speed, backlash and dead band. The ranges reran those steps for each of these estimates and took about 85 min. An estimate now names such steps with `fixed_by`, and they are left out for it.
- **A group's joint effect was hidden once its members ran alone (2026-12-21, fixed).** Four joint-play estimates at their worse ends together failed one burst landing in flight-control/2. The group was therefore split, each member passed alone, and the report said nothing of the group. `tool ranges` now prints it, and it is a warning.
- **New criteria can escape every range (2026-12-21, fixed).** `corners.py` was in no estimate's `steps`, so its four criteria were never tested against rotor torque or drag, and nothing said so in the terminal. That is now a warning, and naming the step makes the old runs out of date.
- **`tool ranges` needs plain numbers.** An estimate cannot vary a `params.py` value written as a sum; it stops with an error that says so.
- **`tool ranges --full --only ID` still runs one end (found 2026-12-20).** flight-control/1 needed both ends of rotor-lag, because its roll D fails at the fast end too, but the run reported "low end not run, as the high one is worse". `worse` holds one direction per estimate. An estimate whose two ends can each break a different result needs both run; until the tool does that, fly the other end directly and say so.
- **`--only` can leave a trial measuring stale geometry (airframe/9).** A trial with `--set rotor_span=…` that kept only the check steps skipped the generators (`pod.py`, `joint.py`, `gen_standins.py`). The checks then measured the 266 mm parts placed at the new span, and reported overlaps that were not in the design, without a warning. Until the tool refuses or warns, keep a changed value's generators in `--only`. A fix: when a `--set` value is read by a step that `--only` leaves out, warn and name the step.
- **`tool try --only layout` gives stale masses (2026-12-21).** It skips the steps that regenerate the parts, so every variant of airframe/10 first showed the same 595.6 g, with no warning. Use `--only CAD/bicopter`, which keeps the generators and leaves out the flights. Not fixed.
- **A workflow step that repeats a project step runs once, where the workflow puts it (found 2026-12-20).** flight-control/1's workflow began with `craft.py` so its own flights had a current craft. The project check also runs `craft.py`, after the CAD generators and `gen_standins.py`, and the two identical steps ran once, at the workflow's position: before the stand-ins were regenerated. Ranges that change a stand-in's mass then flew a stale `craft.json`, and the flights refused to run. A workflow that needs a project step's output must list the whole chain before it, in the project's order. A warning from `tool run` when a workflow repeats a project step out of order would catch this.
- **An `open` block without `items` broke its page (2026-12-21, fixed).** `block add` took it, and the web page then answered 404 and the build failed. flight-control/1 had one, so its open items were never shown to flight-control/2 on opening. Such a block is now refused.

## The Database

### One owner (2026-12-16)

Every `tool` process used to open the SQLite file itself, under SQLite's default locking: a rollback journal and Python's 5 s busy timeout. That is safe against corruption, but a second writer fails with "database is locked" after 5 s, and nothing stopped an agent querying the file around the tool's rules. Now `tool serve` owns the file and every other process sends its statements to it over HTTP (`report/storedb.py`). The commands and their output did not change. The server lets one connection own the database from its first statement to the end of its transaction, and the others queue. That makes it safe to run several iterations' runs, faults and ranges at once, which the owner wanted, as the machine has 16 cores idle during simulator flights.

Cost: `tool show` makes about 2,700 statements and went from 1.5 s to 2.6 s, at about 0.26 ms per statement on a kept-open HTTP/1.1 connection. Two things were needed for that. Without keep-alive each statement opened a TCP connection (0.6 ms). With keep-alive but without `TCP_NODELAY`, every reply waited about 40 ms: Python's HTTP server writes headers and body separately, and Nagle's algorithm holds the body until the client's delayed ACK arrives. That looked like a hang, at 2,700 × 40 ms. Set `disable_nagle_algorithm` on any kept-alive Python HTTP server that answers many small requests.

Open: not yet tried under many concurrent writers; the per-statement cost could matter for a command that makes tens of thousands of statements.

Two lessons from building it, during gear/5:

- **Results record the tool code they ran on, not only the design.** `evidence.write` imports `store`, which now imports `storedb`, so editing `storedb.py` while gear/5's workflow ran made its layout results and a figure out of date, and the run had to be repeated (about 20 minutes). That is the reason behind CLAUDE.md's rule to change `report/` in its own task.
- **Tests share one server** (`test_store.SERVER`); each test only gives it fresh sessions for its temporary store. That saved less than expected, as starting a server cost little. The real waste was one test whose reaper began a 5 s wait before the test shortened the idle limit. Most of the remaining time was trial subprocesses, 1–2 s each, which the parallel runner below addresses.

### Tests side by side

`report/test_all.py` deals the test methods out to processes, standard library only, as pytest is not installed. 58 tests take 4 s on 16 cores, against about 23 s serial.

## Scheduling the Machine

### Peaks of memory and disk (2026-12-23)

The Jobs page shows memory and disk with their highest reading since the server started. Three moving-blade solves overlapped and took about 15 GB, nearly half of the free disk, which nobody saw until the owner noticed. Each saves the whole flow about 700 times and deletes the saves only after the run, so its size at the end says nothing about its need. The server reads both every 2 s, so a peak is kept with no page open. A restart starts the peaks again.

### Structural solves run side by side, not threaded (2026-12-19)

CalculiX's threads (`OMP_NUM_THREADS`) shortened one frame-FEM solve by only about 10 % (22 s to about 19 s): its default solver does not parallelise at these model sizes. The step was waiting on a pool of 4 workers for its 16 solves. Running every solve at once, one per core, cut the frame FEM from 142 s to 106 s with identical results; the rest is serial model building, meshing and post-processing.

**Steps run side by side by their recorded files (2026-12-19).** The step cache already traced what each step reads and writes, so those records give the dependency graph without any declaration in the workflow. A full uncached airframe trial went from 567 s to 258 s with the same results, except K11's usual flight-to-flight variation. The first attempt found no parallelism at all: every Python step lists the folders on its import path, and a rule that counted any write below a listed folder chained every step to the one before. A listing sees only the names directly in a folder, so only a file written there can change it. Records can be out of date, so a traced run checks its order against the new records and reruns in order from any step that started too early; an untraced `tool run` relies on the out-of-date check of results instead.

**Nested parallelism froze the machine twice; heavy solves now share a machine-wide budget (2026-12-19).** Each layer of parallelism was sized to the core count on its own: faults or range ends (4 at once), steps of one run (4), and a step's FEM solves (one per core, 16). Multiplied, they could start over 200 CalculiX processes. A single frame FEM on its own peaked near 32 GB, 16 solves at about 2 GB each, so two overlapping fault runs passed the 58 GB of RAM. With only 2 GB of swap, the kernel's out-of-memory killer could barely run: its report took 7–9 minutes a line, and the machine froze until it was power-cycled. Memory, not cores, bounds these jobs. Each mesh and solve now takes a slot first (`report/budget.py`).

A slot is a lock on a file in one folder, shared by every process and freed by the kernel if its holder dies. There are half the RAM over 2.5 GB slots, 11 on this machine. Each layer keeps its own parallelism, but together they cannot pass the budget.

Lessons: size parallel work by its scarcest resource, measure a heavy step's peak memory before nesting it, and put the limit where every layer shares it, not in each layer. The first run within the memory budget then failed all three simulated flights: the real-time ArduPilot SITL lanes, running beside 11 single-threaded solves, the layout check and SolidCraft, were starved of CPU. Their estimator fell behind (EKF failsafe, "GPS glitch or compass error"), two flights drifted 20–30 m, and one never finished landing. A real-time simulator needs a guaranteed core, so each SITL lane now takes a budget slot and CalculiX runs at `nice 10`. A flight failure in a busy run is not evidence about the airframe until it repeats on a quiet machine.

- **Balloon flights beside SITL starved it (found 2026-12-20).** `balloon_flights.py` flies its cases on a process pool as wide as the machine. flight-control/1's workflow runs two more of them beside the SITL flights, and ranges run several workflows at once, so the real-time SITL lanes lost the CPU. Flights ran past their 400 s timeout and counted as failed, and ranges reported full thrust at both 6 and 10 N as overturning the flights, which direct runs at those values did not repeat. Its workers now run at `nice 10`, as CalculiX does. A range whose flights took near 400 s should be rerun before it is believed.
- **One CPU budget for all batch work (2026-12-20).** After the starvation above, the count showed the cause: ranges run up to 4 workflow copies, each runs up to 4 steps side by side, and each balloon step opened a pool as wide as the machine (16 logical CPUs). That is about 190 workers on 8 physical cores, so a 48 s balloon step took 500-700 s, and at about 100 MB a worker it neared 20 GB. The machine-wide slots now number one less than the physical cores (7 here, by the owner's choice), and every CPU-bound process takes one: CalculiX solves, SITL lanes and each balloon-flight worker. CalculiX runs single-threaded, since threads gained only about 10 %. Alone, a balloon step now takes 66 s instead of 48 (hyperthreads were worth about 27 % on an idle machine); under load it no longer thrashes. The outer layers (copies, steps) still start their processes, which wait idle for a slot.
- **One scheduler in the store server replaces the slots (2026-12-20).** The slots were lock files that every process polled. Each layer had added its own parallelism in a separate task (steps side by side, solves at once, a pool per balloon step, copies for faults and ranges). Each change made sense alone, but nothing owned the machine's cores, so the layers multiplied.

  The lesson: decide who owns a shared resource before adding parallelism; the database already had one owner, and compute now has the same one. Work is still declared as command lines, so a step stays easy to read and replay, but the server starts every heavy command (`report/scheduler.py`) from one queue, ordered by kind: SITL lanes, then solves and CAD, then batch. Measured with the tilt-joint FEM, three SITL flights and the balloon flights started together: the lanes ran first, the limit held at 7 cores, and every result matched a run on its own (flights 0 of 3 failed, hold 17.09 W, 54 landings, none failed).

  Four findings:

  - **Linux does not kill children when their parent dies.** They pass to init. `PR_SET_PDEATHSIG` kills only the direct child, and it fires when the *thread* that forked exits, so jobs must be started from one long-lived thread, never from a request thread. SITL's background processes survived the server's SIGKILL until each job got its own systemd user scope and a wrapper that empties the scope through `cgroup.kill` on its death signal. That combination, tested, leaves nothing behind.
  - **Lease per task, not per pool.** A balloon step that leased 6 cores for its whole pool kept two SITL lanes and the FEM waiting 70 s, because priority only acts when cores return to the queue. One core per case, a few seconds each, lets lanes in between.
  - **A real-time lane was counted as 1.5 cores** (ArduCopter, the physics model, the flight script), an assumption that timing later corrected to 0.5 (below).
  - **A server too old to schedule must be an error, not a quiet local fallback,** or a forgotten long-running server silently brings back the unlimited case.

  Stage 2 made workflows and steps jobs too. A workflow command submits itself and follows its output, so it is listed, Ctrl-C cancels it, and closing the terminal does not. Its copies stay threads in its one process. Each step is a job from a pool of its own, as many as the cores. Two design choices, with their reasons:

  - **Steps hold no core.** A step mostly waits on the solves and lanes it asks for; if steps took cores, a few of them could hold every core and wait forever for their own solves. Their own Python is bounded by the number of steps instead.
  - **The server runs the `tool` process, not the workflow code in its own threads.** A server can run for days, and workflow code in its threads would be whatever version it started with, so an edit to `trials.py` would silently not apply until a restart.

  Cancelling cascades by ownership: the workflow's scope dies, its steps' owner is gone so they are cancelled, and so on down to solves and lanes. Stage 3 added the view: `/jobs` in the web report and `tool jobs` show the live jobs as a tree, and `tool cancel` or a button cancels one. The tree costs nothing to keep: a job's parent is the job whose systemd scope its owner process runs in, read from `/proc/PID/cgroup`, so no caller has to say what it belongs to.

### Stage 4 measurement (2026-12-20, flight-control/1)

The full chain under the scheduler took 119 min, against 49 min on the old nice-and-slots system: run 7.0 min (was 4.1), `faults --again` 22.3 (13.9), `ranges` 66.0 (19.0), `ranges --full` on rotor-lag and servo-speed 23.9 (12.5). The verdict stayed supported, no fault was missed, and full thrust 6 N, rotor inertia ×1.7 and servo backlash 1° still overturn a pass.

The comparison is not controlled: how much each run took from the step cache was not recorded, and the checks were edited between them.

### Cap and lane size, timed alone (2026-12-20)

Uncached steps through a scratch server on the 8-core, 16-thread machine; light is one `flights.py` and two `balloon_flights.py`, heavy is two and three. One run each, except light at 7 cores (two).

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
- Not covered: FEM solves, which lean on memory bandwidth and may not gain from hyperthreads, and why `ranges` slowed 3.5 times.

## Related Concepts

- [Design Iteration Store](design-iteration-store.md) — the process and its working rules
- [Lessons from Developing Parts](part-development-lessons.md) — what each round of design work taught
- [Assemblies and Catalogue](craft-assemblies.md) — how parts, pins and assemblies fit together
- [SITL](../flight-controller-software/ardupilot/sitl.md) — the simulated flights these lanes run
- [FEM Solvers](fem-solvers.md) — CalculiX, whose solves fill most of the queue

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-16
- Project tools `report/store.py`, `trials.py`, `estimates.py`, `evidence.py` and `cadcheck.py` — 2026-12-16
- Project tools `report/storedb.py` and `report/test_all.py` — 2026-12-16

<!-- linted: 2026-12-23 -->
