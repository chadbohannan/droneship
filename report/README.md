# Design iteration reports

Tools an agent composes into a PDF report for each design or test iteration, so a person reviews the work before the design loop continues. The agent chooses which analyses to run and what the report shows; the tools guarantee the parts a reviewer relies on: a hypothesis and criteria fixed before the results, computed pass/fail, every assumption marked estimate or measured, a decision form, and provenance for every number and image.

## Workflow

```
I=iterations/quad-0002
mkdir -p $I && $EDITOR $I/criteria.json          # 1. intent, hypothesis, criteria
./tool criteria lock $I                           # 2. freeze them
./tool fem run $I/cases/max.json --out $I/results/fem_max          # 3. analyses
./tool fem metric $I/results/fem_max stress --args '{"exclude_mm": 3}'
./tool fem figure $I/results/fem_max stress --out $I/results/fem_max/vm.png --cap 12
./tool render CAD/complete_assembly.scad --out $I/results/render/assembly.png
./tool criteria eval $I                           # 4. see where the criteria stand
$EDITOR $I/report.json                            # 5. compose the report
./tool report check $I && ./tool report build $I  # 6. PDF at $I/<id>-report.pdf
```

A person may write a note in `$I/review.json`; the next iteration reads it. `./tool -h` and `./tool <command> -h` describe every command; `./tool fem metrics` lists the metrics.

## Document store

The same workflow can write to a store instead of a folder: SQLite records (`store/droneship.db`) and every result file kept by content hash (`store/objects/`), both outside git. Iterations are addressed `PROJECT/PART/N` and form a tree per part: `--from N` starts a branch from iteration N. Analysis tools run in the iteration's workspace (`store/work/PROJECT/PART/N/`), and each command records what it wrote. Commands that write take JSON on stdin and print JSON with the URL of what changed.

```
./tool iter new CAD/quad/ducted-motor-mount      # prints what the last iteration left to do; --from N branches, --root starts afresh
R=quad/ducted-motor-mount/5
./tool criteria get $R > criteria.json           # the parent's criteria; write the new intent and hypothesis
./tool criteria set $R < criteria.json && ./tool criteria lock $R   # locked criteria cannot change
./tool run $R --project                                              # before locking: the craft's own check, on the starting design
./tool criteria drop $R C9 "flown again in iteration 9"              # before locking: why a parent's criterion is gone
./tool try $R thin-wall --set POD.wall=0.8                           # a variant in a scratch copy.   trials $R compares them
./tool run $R && ./tool faults $R && ./tool ranges $R                 # the real design; its deliberate faults; the ends of each estimate
cd $(./tool iter path $R)                                            # single analyses as in Workflow, paths relative to here
./tool fem run cases/max.json --out results/fem_max                 # recorded in the store
./tool iter meta $R <<< '{"title": "..", "subject": "..", "prepared_by": "..", "summary": ".."}'
./tool block add $R --type text <<< '{"heading": "Mesh check", "body": ".."}'   # → {"block": "b1", "url": ..}
./tool block edit $R#b1 <<< '{...}'    # new version; old ones kept.   block rm, block list [--full]
./tool show $R                          # what the parent left, criteria, verdict, problems, warnings.   report check $R
./tool compare $R [BASE]                # metrics, parameters and source files since the parent.   --all, --diff, --json
./tool note add $R [--agent] [--abandoned] <<< "the servo needs 2 mm more room"   # a note the next iteration reads
./tool impact $R                                                   # which criteria the checks' changes since locking reach
./tool note add $R --agent --check CAD/P/PART/x.py <<< "why it changed"   # the reason a check changed after locking
```

**From one iteration to the next.** A new iteration follows the part's newest one that no person marked abandoned. There is no approval: a person goes on by asking for the next iteration, which makes its parent history, and leaves a note (`tool note add`) when they want something carried. `--abandoned`, for a person only, marks a dead end. It starts with that parent's source, tracked files, parts used and criteria; the criteria are an unlocked draft, and locking is refused until a new intent and hypothesis are written. `iter new` and `show` print what the parent left (`from_parent` in JSON): its newest human and agent notes, the criteria it did not meet, and its estimates that this iteration has not listed as `measured` or `dropped` under the same `quantity`. Only a human review decides: an agent's is shown as advice and never makes a part accepted.

**Craft requirements.** `CAD/PROJECT/requirements.json` holds what every iteration of the project must meet, whichever part it designs: `requirements`, written like criteria with ids such as `craft-mass`, `check`, the commands that measure them, and `faults` that show those checks can fail. Every new iteration starts with them as criteria, also a new part's first. Locking is refused while one has no criterion at least as strict and no reason (`tool criteria drop`), and until `check` has measured the starting design. If that design already failed one, the report says so.

**The plan.** `cases/plan.json` in the workspace lists the commands that make the iteration's results, in order, and its deliberate faults (format in `trials.py`). `tool run` runs them all, or `--only` some, then the project's `check`; `--project` runs that alone. The plan and the scripts beside it carry over to the next iteration.

**Trials.** `tool try ITER NAME --set NAME=VALUE` runs the plan on a copy of the repository with those design values, so nothing in the working tree or the results changes; without `--set` it tries the working tree as it is. The store keeps the trial's results, images and design files, also when it stopped with an error. `tool trials` and the report show the variants side by side. Text can cite one as `{{try/NAME/results/x.json:key}}`, but a criterion cannot: a trial is not evidence. `tool trials ITER NAME --restore DIR` writes its design files back.

**Trials say what they changed and why they stopped.** A trial takes the iteration's source snapshot first if there is none, so that "Differs by" can name its changes. A step that stops prints the end of its output, for every kind of trial. An estimate whose steps the plan does not have is "not in this plan" in `tool ranges`, and is not counted as untested: nothing in this plan could show its effect.

**Measures.** What decides between variants is often not a pass or a fail: mass, part count, assembly steps, hold error. A criterion's limit would be invented for it. `measures` in `criteria.json`, and in `requirements.json` for every iteration of a project, name such values: they are locked with the criteria and never judged. `tool trials` lists them under the criteria with `+` on the best of each row (by `better`), and the report's trials table shows them for every variant, the best in bold. `cadcheck.counts` gives a part's `part_count` and `step_count` from its assembly steps.

**Faults.** A check that has only ever passed may not be able to fail. Each fault in the plan breaks a copy of the design on purpose and names the criteria that must then fail. A caught fault is kept until it or its check changes, so `tool faults` runs only what is new; run it with `--again` before a review, which the report asks for when the design has changed since. A fault that is not caught blocks the report. One that ran on another version of the check than the results is marked, and `show` lists the criteria that nothing has made fail.

**Ranges.** A pass that rests on a guess holds only as far as the guess does. `CAD/PROJECT/estimates.json` lists the project's estimates: which design values hold each one, how far off it may be either way, what that range rests on, and how to settle it (format in `estimates.py`). `tool ranges` runs the plan on a copy of the design at the ends of each range. Three keys in the file save runs. `calc` works an end out from a command of the project's own in place of the full checks, for what follows by addition, such as masses; it is used only while it gives exactly what the checks give for the present design. `worse`, with the reason in `why`, names the end to run; the other follows if a straight line through the first says it could use half of a criterion's margin. `group` runs several estimates at once at their worse ends, and one by one if together they use half of a margin. The report says which ends were calculated, grouped or left out. Where several estimates could overturn a criterion only together, or calculated ones could, the full plan is run with all of them at their worse ends. `--full` runs the plan at both ends of everything. `--only` takes part of an estimate's id and can be repeated. A `calc` step that this plan does not have is left out of that estimate with a note, rather than stopping the run, so that a project's estimates can name steps from several parts. The report opens with the estimates that could overturn a result and the value at which that happens, and ranks them all by what to settle first. An entry in the `assumptions` block names its range with `"range": "ID"`; open estimates without one are listed. A run is repeated only when the design, the checks or the range changed. When something is measured, write the value where `sets` says and narrow the range. Only ends are run: a criterion that is worst somewhere between them is not caught, and the value at which a limit is reached assumes a straight line. Choose `worse` by what the estimate does, not by a run: an end that changes nothing says nothing about the other. The pod's propeller is an example, as a smaller one changes no result and a larger one fails. In a group, two effects that cancel each other stay hidden.

**Parts used.** For each iteration that this one builds on, the report lists the rules of the checks that changed since, with both values, its estimates that are still open, and whether a person has reviewed it.

**Source snapshots.** Whenever results are recorded, the store also keeps the design's source files: the `.py`, `.json`, `.scad` and `.md` files in `CAD/PROJECT/`, the iteration's source, and the files under `CAD/` they import or include. `iter snapshot $R --track FILE` adds another repository file, such as a simulation config, for this iteration and later ones. Scripts that use `evidence.write` (see Evidence), such as `airframe/check.py`, record their results themselves; after writing other files by hand, run `tool sync $R`. The snapshot is fixed once a person reviews the iteration, or another one follows it or uses it as a part. An iteration made before snapshots existed can take one with `iter snapshot` while the CAD files are still as it left them.

**Comparison.** A report with a parent opens with each criterion's value beside the parent's, the change (better or worse against the limit), the margin as a percentage of the limit (of the range, for `between`), limits that were relaxed, the parent's review, and the named parameters that changed. Parameters are module-level values in Python, with dictionaries opened up (`STANDINS.tray.gps`), and top-level values in OpenSCAD.

References work as in folders and reach other iterations of the part as `../N/results/...`. Blocks and the summary are checked when written: a reference that does not resolve or a figure that is not a file of the iteration is refused. `iter path --checkout` copies an iteration's stored files back into its workspace. `store import FOLDER PROJECT PART N` imports an iteration folder.

**Open items.** An `open` block lists what an iteration leaves for others: `{"kind": "not checked" | "next", "text"}`, or `{"kind": "owed", "part": "PROJECT/PART", "text"}` for work another part must do. Each item's id is `PROJECT/PART/N#k`. `tool show` and `iter new` print the items left for an iteration: its parent's still-open items, other than owed ones, and items owed to its part. `report check` refuses until each is answered in an open block: `{"from": ID, "status": "checked" | "carried" | "dropped", "how"}`. A carried item is open again for the children. An owed item is closed for the whole part once any iteration of it checks or drops it.

**Figures** take `notes: [{"at": [x %, y %], "text"}]`, labels laid over the image whose text may hold references. The trials table shades each value by the margin it leaves: red when failing, amber within 10 % of the limit.

**Tests.** `python3 test_all.py [-j N]` runs both suites in parallel, about 5 s on 16 cores.

**Speed of trials, faults and ranges.** Each runs in a scratch copy, so they run several at a time: `--jobs`, by default a quarter of the cores and at most 4. They leave out what only draws: a step whose second word is `figures`, and a step's `--figures DIR`. A fault stops after the step that makes every criterion it names fail, unless a later step names the file that criterion reads. Every trial goes through a step cache (`stepcache.py`, in `store/cache/steps`): a step runs once with `trace/sitecustomize.py` on its `PYTHONPATH`, which records what its Python processes read, list and hand to other programs inside the copy. A later trial whose copy has all those files as they were gets the step's output back without running it. `--again`, or `DRONESHIP_NOCACHE=1`, runs every step. What the trace cannot see is a file that a program other than Python finds by itself, without being given its path. The structural solver keeps meshes by the part's script and mesh size (`store/cache/mesh`), and in a trial it solves each case once: `tool run` still solves twice and compares. **Steps side by side.** `tool run` and trials run a plan's steps several at a time (`DRONESHIP_STEP_JOBS`, by default a quarter of the cores, at most 4). A step waits for an earlier one when the step cache's records of them meet: one writes what the other reads, or a file directly in a folder the other lists, or both write one file (`stepcache.depends`). A step with no record, such as a new or reworded one, runs alone after those before it. In a trial every step is traced as it runs; if the new records show a step started before something it read had finished, the run goes on again in order from that step. Faults, which stop early, run their steps in order. The layout check runs its tilts at once. **Memory budget.** Every structural mesh and CalculiX solve first takes a machine-wide slot (`budget.py`): a lock on a file in `/tmp/droneship-slots-UID`, shared by every process, freed by the kernel if its holder dies. There are one less than the physical cores (hyperthreads not counted), at most half the machine's memory over 2.5 GB (`DRONESHIP_SOLVE_SLOTS`, `DRONESHIP_SOLVE_GB`): 7 on an 8-core machine. A frame solve peaks near 2 GB. Every CPU-bound process shares them: each real-time flight-simulator lane (`sim/bicopter/flights.py`) and each balloon-flight worker while it flies a case take one too, and CalculiX and the balloon workers run at `nice 10`: without them, solves beside the flights starved SITL of CPU and failed every flight. Without it, faults × steps × load cases multiplied to over 100 solves and froze a 58 GB machine. The structural solver runs a step's load cases side by side, as many as there are slots, each CalculiX on one thread (threads shorten one solve by only about 10 %); `DRONESHIP_CCX_THREADS` sets the threads by hand. Each step's time, or "kept", is printed.

**Checks changed after locking.** A check may need fixing after the criteria are locked, but the change must not slip by. For each check file whose rules (its CHECK_RULES names, or the whole file when it has none) differ from the files at locking, the warnings ask for two things, both under Not finished. `tool impact ITER` runs the plan in a scratch copy with only those rules put back as they were locked (`sources.revert`), the design as it is now, and compares each criterion with its present result: the warning then names the criteria the change moved, with both values, and how many stayed the same, instead of every criterion that reads a changed file. It goes stale when a changed check or the design changes again. `tool note add ITER --agent --check FILE <<< WHY` records why the file changed; the note holds the file as it is, so a later edit asks again. A change to the script of a file that also holds the design (its "(script)") cannot be put back alone, and `impact` refuses it.

**One owner.** `tool serve` is the only process that opens `store/droneship.db`. Every other process, `tool` commands and the plan steps they run alike, reaches it through the server's `POST /db` (`storedb.py`), with a connection that acts as sqlite3's. The first command starts the server when none answers at `DRONESHIP_URL` (default `http://localhost:8765`), logging to `store/server.log`, and refuses a server that serves another store. The server lets one connection at a time own the database, from its first statement until it is out of a transaction, and the others wait for it (up to 300 s) rather than fail. So runs, trials, faults and ranges of different iterations can run at once. A connection left idle inside a transaction for 120 s is rolled back, as a process that died would be. `POST /db {"op": "status"}` shows who owns it. Do not open the file directly, read-only included: go through `tool`.

`./tool serve [--port 8765]` serves the store on 127.0.0.1 (no auth), so a person can read a report while an agent writes it: an open report reloads itself when its blocks, files, criteria, meta or reviews change, keeping the scroll position. Pages: `/` (parts), `/PROJECT/PART` (iteration tree with verdicts and review decisions), `/PROJECT/PART/N` (the report, same renderer and CSS as a folder build; anchors `#b7` per block, `#C1` per criterion, `#criteria`, `#review`), `/PROJECT/PART/N.json` (`show --json`), `/PROJECT/PART/N/files/PATH`, `/PROJECT/PART/N/try/NAME` (a trial's own page: its note first, as the question it asks; the criteria whose value or result differs from the design's own; what it changed; all its criteria and measures, folded; every figure it made; linked from the report's trials table and the Trials list at its top, web only) and `/PROJECT/PART/N.pdf`. `report build PROJECT/PART/N [--out PDF] [--full]` prints the same page to a PDF in the iteration's workspace; like a folder build it refuses while `report check` lists problems.

The web page is the report; the PDF is an export of it. **Assembly views.** `views` in `CAD/PROJECT/requirements.json` names pictures of the whole craft that the craft checks draw (`[{"path", "caption"}]`), and `views` in a part's `plan.json` names pictures of that part's own subassembly that its plan draws. Every iteration that has them shows them under the summary, two to a row, before anything else: the part's first ("The part's subassembly"), then the craft's ("Assembly"); an author's figure of the same file is not repeated. A view with `"section": TITLE` is drawn full width under its own heading, after its list's grid (the joint's exploded diagram). `report check` refuses an iteration with results but fewer than two of either list, or with one out of date. The page leads with what a reviewer decides on: the summary and the author's blocks (verdict, figures, method, not checked, open items), then **Results** (the criteria against the parent, the warnings, a few lines on faults caught and estimates that use at least half a criterion's margin) and the reviewer decision. Everything else sits in folded sections below, closed until clicked: changes from the parent, intent and criteria definitions, assumption blocks, trials, runs, behind the results (every range, fault, allowance and changed rule) and provenance. They print closed; `--full` prints them open.

## Tools

| Command | Does | Writes |
|---------|------|--------|
| `render PART --out PNG` | OpenSCAD view of a `.scad`, or SolidCraft view of a `.json` script, cropped | PNG and `PNG.json` (source and geometry hashes) |
| `fem run CASE --out DIR` | Voxel hex mesh (default) or Gmsh tetrahedra from STEP (`"mesh": "tet"`), CalculiX linear static; cached by geometry and case hash | `DIR/result.json`, `DIR/result.npz` |
| `fem metric DIR NAME` | `stress`, `displacement`, `tilt`, `radial_gap` from a solved case, no re-solve | Entry in `DIR/metrics.json` |
| `fem figure DIR KIND` | `bc`, `stress` or `displacement` image, any view or crop | PNG and `PNG.json` |
| `ratio NAME A B --out JSON` | Value A / value B, each `file:dotted.path`, for criteria that compare results | Entry in the JSON file |
| `calc NAME EXPR --var k=REF --out JSON` | Arithmetic (`+ - * / **`, `min`, `max`) on named `file:dotted.path` values, e.g. hover thrust from part masses | Entry in the JSON file |
| `measure PART --out JSON` | Volume and mass of a SolidCraft part, from `solidcraft-cli eval` | JSON with volume, mass, bodies |
| `cfd run CONFIG --out DIR` | Axisymmetric actuator disk, with or without a duct, via `sim/run.py`; reuses a matching `sim/results/` run. `--set key=@file:path` takes a value from another result | `DIR/result.json`, pressure and velocity PNGs |
| `cfd average DIR` | Continue a `cfd run` case at fixed thrust and average power and thrust over many saves (`sim/average.py`) | `DIR/average.json` |
| `run ITER`, `try ITER NAME`, `trials ITER`, `faults ITER`, `ranges ITER` | The iteration's plan on the real design, on a variant, the variants compared, its deliberate faults, and the estimates at the ends of their ranges (store only; see Document store) | Results; trials in the store |
| `criteria lock ITER` | Hash and time-stamp `criteria.json` | `criteria.lock.json` |
| `criteria eval ITER` | Evaluate criteria against current results | stdout |
| `report check ITER` | List what would block a build | stdout |
| `report build ITER` | Render the report | `<id>-report.pdf`, `report.html`, `verdict.json` |

## Iteration folder

| File | Written by | Contents |
|------|-----------|----------|
| `criteria.json` | Agent, before analyses | `intent`, `hypothesis`, `criteria`: each with `id`, `text`, `value` (`file:dotted.path`), `op` (`<=`, `>=`, `between`), `limit`, `limit_text`, `unit`, `fmt`, `basis`; optional `measures`: each with `id`, `text`, `value`, and `unit`, `fmt`, `better` (`lower` or `higher`) |
| `criteria.lock.json` | `criteria lock` | sha256 and time |
| `cases/` | Agent | FEM load cases (see `tool fem run -h`) |
| `results/` | Tools | One folder per analysis or render |
| `report.json` | Agent | `id`, `title`, `subject`, `prepared_by`, `previous`, `summary`, `blocks` |
| `review.json` | Person | a note: `text`, optional `abandoned` |

## Blocks

`report.json` `blocks` is an ordered list. Text in any block may include `` `code` ``, `**bold**`, lines starting `- ` for lists, and references `{{results/x/metrics.json:stress.values.vm_max_MPa|.1f}}` that are replaced with the value.

| Type | Keys |
|------|------|
| `section` | `title`, `page_break` |
| `text` | `heading` (optional), `body` |
| `list` | `heading` (optional), `items` |
| `figure` | `path`, `caption`, `width` (optional, CSS), `source` (for an image that no tool here made), `notes` (labels on it). A `.gif` animates in the web view and shows its first frame in the PDF; `flightgif.py` draws a flight as one, for any craft |
| `table` | `heading` (optional), `columns`, `rows`, `caption` (optional) |
| `assumptions` | `items`: `quantity`, `value`, `status` (`estimate`, `measured` or, in the store, `dropped`), `source`; in the store also `range`, the id or ids in `estimates.json`. Required. |

The renderer adds the header, the summary with the verdict and criteria table, the intent and hypothesis section, the reviewer form and the provenance appendix.

## Rules the build enforces

- `criteria.json` is locked, unchanged since locking, and every criterion's result was created after the lock. A changed hypothesis is a new iteration.
- The verdict is computed: `supported` only if every criterion passes, `refuted` if any fails, `inconclusive` if any has no result or one that is out of date, or there are no criteria.
- An `assumptions` block is present, and every reference and figure resolves.
- In the store, every figure shows the present design, and every deliberate fault was caught.

In the store, `report check` and `show` also give warnings, which do not block a build; the report lists them under "Before you decide": an estimate that could overturn a result, ranges that were not tested, a part used that has a newer iteration or that a person marked abandoned, a limit relaxed since the parent, a criterion or craft requirement that is not checked, checks that differ from those of the parent or a part used, a check that changed along with its result, criteria never shown to fail, and a missing snapshot. Warnings that name work the agent can do itself (a `tool ranges`, `tool faults`, `tool dep add` or `tool criteria drop` to run, results to run again, a snapshot to take) go under **Not finished** instead, and `report check` refuses them as problems until the iteration is history, so a hand-over never asks a person to decide on unfinished work. The rest are for the person: one line per cause, with the criteria it reaches named in that line (a change to the checks after locking is one line, however many criteria it may reach), the first five shown and the others folded. A new iteration takes the newest iteration of each part its parent used, not the parent's own; a locked one cannot drop a dependency, so `tool dep add` the newer one and the older is left out of the warnings. Trials, faults and ranges run each step without bytecode (`PYTHONDONTWRITEBYTECODE`, an empty `PYTHONPYCACHEPREFIX`): a module loaded from a `.pyc` is never opened as source, so the step cache did not see it read and could give back a result made before a parameter changed.

## Evidence

These rules apply in the store until a person reviews the iteration; after that it is history, and the same findings are only warnings.

- **Out-of-date results block the report.** Each result names the files it was made from with their hashes. When one changes, the criteria that use the result read "out of date" instead of pass or fail, and the verdict is inconclusive until the check runs again. This follows results made from other results. Comments and layout do not count as changes. Nor does a change only to a function a Python file names in `FIGURES`, a tuple of its top-level functions that only draw; a name counts only if nothing outside those functions and `main()` uses it (`sources.figures`). Such a change is not a changed check either. A result that names no files blocks the report too.
- **Every run is kept.** `file` holds the newest version of each result and `attempt` every version. `show` and the report list the runs of each criterion that failed at least once.
- **Results from before locking do not count.** They describe the starting design.
- **A check changed between runs is flagged** when the result changed with it, by name (`CAD/bicopter/params.py (ATTACH.coupling)`), and so is one changed between locking and the first run. It does not block: say in the report why it changed.
- **Nothing is dropped silently.** Locking is refused while a criterion of the parent is missing without a reason (`tool criteria drop ITER ID REASON`). The assumptions must list each of the parent's estimates again, as `estimate`, `measured`, or `dropped` with the reason in `source`.

A check script writes its result with `evidence.write`, which records the inputs, every repository Python file the script loaded, and the run itself:

```python
sys.path.append(str(REPO / "report"))
import evidence
evidence.write(out, "cases/strength.py", [part, solve_result], stress_max_MPa=5.6)   # no `tool sync` needed
```

A Python file that holds both the design and its test names the test's functions and values in `CHECK_RULES = ("ATTACH", ...)`, as `CAD/bicopter/params.py` does. Only those count as the check. Without it the whole file does.

A check that lets something pass says so: `allowances=[{"what", "limit", "found", "why"}]` among its values is listed in the report. `airframe/check.py` does this for each pair of bodies that may overlap (`OVERLAP_ALLOWED` in `params.py`).

**Figures** are judged like results, by the record `IMAGE.json` beside them, which `render`, `fem figure`, `cadcheck.figure` and `cadcheck.labelled` write. For a photo or a drawing made elsewhere, give the figure block a `source` that says where it comes from.

Not covered: the versions of SolidCraft, CalculiX and Gmsh.

## Checks of a part

`cadcheck.py` has the checks that every SolidCraft part needs, so that a part's script only describes the part: `volumes` (and that the part is in one piece), `overlaps`, `gaps`, `access` (each assembly step's path and tool), `counts` (the part's things and assembly steps, measures of how simple it is), `Moving` and `first_contact` (motion against other parts), `figure` (an image, cut open if wanted), and `exploded` with `labelled` (bodies moved apart along an axis, then named in the margins with leader lines ending on each body; parts with the same label share one; the end of each line is found from a render with every body in its own colour). `tilt-joint/joint.py figures` draws `joint_exploded.png` this way. `CAD/bicopter/tilt-pod/pod.py` is an example.

`printable.py` asks whether one printed body can be printed as it lies on the bed: `mesh(cmds, body)` exports it from SolidCraft and `measure(tri, down)` turns it so that `down` faces the bed, then gives its fit on `BED` (220 × 220 × 250 mm, turned about z to fit), the area overhanging past 45° (with the largest single patch and the part facing straight down), wall thickness by rays cast inward, and how many solids it is. `figure` draws the pose with the overhang shaded; `best_down` compares the six axis directions. `CAD/bicopter/prints.py` runs it on every part that `PRINTS` in `params.py` lists, about 1 min.

## Analysis notes

- **Structural, tetrahedral (preferred for stress):** give a SolidCraft script as `part` with `"mesh": "tet"` and `size_mm`. `fem run` exports STEP, meshes it with Gmsh into C3D10 tetrahedra with high-order optimization, and solves. Stresses converge with size; check at a second `--size`. Set `SOLIDCRAFT_CLI` to the SolidCraft 0.53.0 `solidcraft-cli`. See `iterations/quad-0002`.
- **Structural, voxel:** Gmsh fails on OpenSCAD STLs of the shroud mount (near-coincident cuts leave slivers), so OpenSCAD parts are voxelized into C3D8I hexahedra. Stepped surfaces make nodal peak stresses mesh-dependent; use `stress`'s sphere-averaged peak for criteria and run the case at a second `--pitch` as a mesh check. A 0.4 mm pitch on a 22 g part needs about 12 GB of RAM.
- **Fluid:** give a duct as `duct_profile_mm` in the sim config and a hover thrust as `target_total_thrust_N`. Ducted cases oscillate in the steady solver and end unconverged; compare them with `cfd average`, and lock the averaging window in the criteria. The ducted model is not validated against measurements. See `iterations/quad-0003` and `sim/docs/workflow.md`.

Needs OpenSCAD, CalculiX (`ccx`), Gmsh and SolidCraft (for tetrahedral meshes), OpenFOAM, Python 3 with NumPy, SciPy and Matplotlib, and Google Chrome.

Tests, from this folder: `python3 -m unittest test_store`, and `test_cadcheck` for the CAD checks (needs SolidCraft; its printability tests do not).
