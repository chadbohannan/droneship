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

A person then writes `$I/review.json` and the next iteration starts from that decision. `./tool -h` and `./tool <command> -h` describe every command; `./tool fem metrics` lists the metrics.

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
./tool review add $R [--agent] <<< '{"decision": "revise", "changes": ".."}'
```

**From one iteration to the next.** A new iteration follows the part's newest one that no person rejected. It starts with that parent's source, tracked files, parts used and criteria; the criteria are an unlocked draft, and locking is refused until a new intent and hypothesis are written. `iter new` and `show` print what the parent left (`from_parent` in JSON): its newest human and agent reviews, the criteria it did not meet, and its estimates that this iteration has not listed as `measured` or `dropped` under the same `quantity`. Only a human review decides: an agent's is shown as advice and never makes a part accepted.

**Craft requirements.** `CAD/PROJECT/requirements.json` holds what every iteration of the project must meet, whichever part it designs: `requirements`, written like criteria with ids such as `craft-mass`, `check`, the commands that measure them, and `faults` that show those checks can fail. Every new iteration starts with them as criteria, also a new part's first. Locking is refused while one has no criterion at least as strict and no reason (`tool criteria drop`), and until `check` has measured the starting design. If that design already failed one, the report says so.

**The plan.** `cases/plan.json` in the workspace lists the commands that make the iteration's results, in order, and its deliberate faults (format in `trials.py`). `tool run` runs them all, or `--only` some, then the project's `check`; `--project` runs that alone. The plan and the scripts beside it carry over to the next iteration.

**Trials.** `tool try ITER NAME --set NAME=VALUE` runs the plan on a copy of the repository with those design values, so nothing in the working tree or the results changes; without `--set` it tries the working tree as it is. The store keeps the trial's results, images and design files, also when it stopped with an error. `tool trials` and the report show the variants side by side. Text can cite one as `{{try/NAME/results/x.json:key}}`, but a criterion cannot: a trial is not evidence. `tool trials ITER NAME --restore DIR` writes its design files back.

**Faults.** A check that has only ever passed may not be able to fail. Each fault in the plan breaks a copy of the design on purpose and names the criteria that must then fail. A caught fault is kept until it or its check changes, so `tool faults` runs only what is new; run it with `--again` before a review, which the report asks for when the design has changed since. A fault that is not caught blocks the report. One that ran on another version of the check than the results is marked, and `show` lists the criteria that nothing has made fail.

**Ranges.** A pass that rests on a guess holds only as far as the guess does. `CAD/PROJECT/estimates.json` lists the project's estimates: which design values hold each one, how far off it may be either way, what that range rests on, and how to settle it (format in `estimates.py`). `tool ranges` runs the plan on a copy of the design at the ends of each range. Three keys in the file save runs. `calc` works an end out from a command of the project's own in place of the full checks, for what follows by addition, such as masses; it is used only while it gives exactly what the checks give for the present design. `worse`, with the reason in `why`, names the end to run; the other follows if a straight line through the first says it could use half of a criterion's margin. `group` runs several estimates at once at their worse ends, and one by one if together they use half of a margin. The report says which ends were calculated, grouped or left out. Where several estimates could overturn a criterion only together, or calculated ones could, the full plan is run with all of them at their worse ends. `--full` runs the plan at both ends of everything. The report opens with the estimates that could overturn a result and the value at which that happens, and ranks them all by what to settle first. An entry in the `assumptions` block names its range with `"range": "ID"`; open estimates without one are listed. A run is repeated only when the design, the checks or the range changed. When something is measured, write the value where `sets` says and narrow the range. Only ends are run: a criterion that is worst somewhere between them is not caught, and the value at which a limit is reached assumes a straight line. Choose `worse` by what the estimate does, not by a run: an end that changes nothing says nothing about the other. The pod's propeller is an example, as a smaller one changes no result and a larger one fails. In a group, two effects that cancel each other stay hidden.

**Parts used.** For each iteration that this one builds on, the report lists the rules of the checks that changed since, with both values, its estimates that are still open, and whether a person has reviewed it.

**Source snapshots.** Whenever results are recorded, the store also keeps the design's source files: the `.py`, `.json`, `.scad` and `.md` files in `CAD/PROJECT/`, the iteration's source, and the files under `CAD/` they import or include. `iter snapshot $R --track FILE` adds another repository file, such as a simulation config, for this iteration and later ones. Scripts that use `evidence.write` (see Evidence), such as `airframe/check.py`, record their results themselves; after writing other files by hand, run `tool sync $R`. The snapshot is fixed once a person reviews the iteration, or another one follows it or uses it as a part. An iteration made before snapshots existed can take one with `iter snapshot` while the CAD files are still as it left them.

**Comparison.** A report with a parent opens with each criterion's value beside the parent's, the change (better or worse against the limit), the margin as a percentage of the limit (of the range, for `between`), limits that were relaxed, the parent's review, and the named parameters that changed. Parameters are module-level values in Python, with dictionaries opened up (`STANDINS.tray.gps`), and top-level values in OpenSCAD.

References work as in folders and reach other iterations of the part as `../N/results/...`. Blocks and the summary are checked when written: a reference that does not resolve or a figure that is not a file of the iteration is refused. `iter path --checkout` copies an iteration's stored files back into its workspace. `store import FOLDER PROJECT PART N` imports an iteration folder.

`./tool serve [--port 8765]` serves the store on 127.0.0.1 (no auth), so a person can read a report while an agent writes it: an open report reloads itself when its blocks, files, criteria, meta or reviews change, keeping the scroll position. Pages: `/` (parts), `/PROJECT/PART` (iteration tree with verdicts and review decisions), `/PROJECT/PART/N` (the report, same renderer and CSS as a folder build; anchors `#b7` per block, `#C1` per criterion, `#criteria`, `#review`), `/PROJECT/PART/N.json` (`show --json`), `/PROJECT/PART/N/files/PATH` and `/PROJECT/PART/N.pdf`. `report build PROJECT/PART/N [--out PDF]` prints the same page to a PDF in the iteration's workspace; like a folder build it refuses while `report check` lists problems.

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
| `criteria.json` | Agent, before analyses | `intent`, `hypothesis`, `criteria`: each with `id`, `text`, `value` (`file:dotted.path`), `op` (`<=`, `>=`, `between`), `limit`, `limit_text`, `unit`, `fmt`, `basis` |
| `criteria.lock.json` | `criteria lock` | sha256 and time |
| `cases/` | Agent | FEM load cases (see `tool fem run -h`) |
| `results/` | Tools | One folder per analysis or render |
| `report.json` | Agent | `id`, `title`, `subject`, `prepared_by`, `previous`, `summary`, `blocks` |
| `review.json` | Reviewer | `decision` (`accept`, `revise`, `reject`, `more-data`), `criteria_comment`, `changes`, `reviewer`, `date` |

## Blocks

`report.json` `blocks` is an ordered list. Text in any block may include `` `code` ``, `**bold**`, lines starting `- ` for lists, and references `{{results/x/metrics.json:stress.values.vm_max_MPa|.1f}}` that are replaced with the value.

| Type | Keys |
|------|------|
| `section` | `title`, `page_break` |
| `text` | `heading` (optional), `body` |
| `list` | `heading` (optional), `items` |
| `figure` | `path`, `caption`, `width` (optional, CSS), `source` (for an image that no tool here made) |
| `table` | `heading` (optional), `columns`, `rows`, `caption` (optional) |
| `assumptions` | `items`: `quantity`, `value`, `status` (`estimate`, `measured` or, in the store, `dropped`), `source`; in the store also `range`, the id or ids in `estimates.json`. Required. |

The renderer adds the header, the summary with the verdict and criteria table, the intent and hypothesis section, the reviewer form and the provenance appendix.

## Rules the build enforces

- `criteria.json` is locked, unchanged since locking, and every criterion's result was created after the lock. A changed hypothesis is a new iteration.
- The verdict is computed: `supported` only if every criterion passes, `refuted` if any fails, `inconclusive` if any has no result or one that is out of date, or there are no criteria.
- An `assumptions` block is present, and every reference and figure resolves.
- In the store, every figure shows the present design, and every deliberate fault was caught.

In the store, `report check` and `show` also give warnings, which do not block a build; the report lists them under "Before you decide": an estimate that could overturn a result, ranges that were not tested, a part used that no person accepted, or that has a newer accepted iteration, a limit relaxed since the parent, a criterion or craft requirement that is not checked, checks that differ from those of the parent or a part used, a check that changed along with its result, criteria never shown to fail, and a missing snapshot.

## Evidence

These rules apply in the store until a person reviews the iteration; after that it is history, and the same findings are only warnings.

- **Out-of-date results block the report.** Each result names the files it was made from with their hashes. When one changes, the criteria that use the result read "out of date" instead of pass or fail, and the verdict is inconclusive until the check runs again. This follows results made from other results. Comments and layout do not count as changes. A result that names no files blocks the report too.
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

**Figures** are judged like results, by the record `IMAGE.json` beside them, which `render`, `fem figure` and `cadcheck.figure` write. For a photo or a drawing made elsewhere, give the figure block a `source` that says where it comes from.

Not covered: the versions of SolidCraft, CalculiX and Gmsh.

## Checks of a part

`cadcheck.py` has the checks that every SolidCraft part needs, so that a part's script only describes the part: `volumes` (and that the part is in one piece), `overlaps`, `gaps`, `access` (each assembly step's path and tool), `Moving` and `first_contact` (motion against other parts), and `figure` (an image, cut open if wanted). `CAD/bicopter/tilt-pod/pod.py` is an example.

## Analysis notes

- **Structural, tetrahedral (preferred for stress):** give a SolidCraft script as `part` with `"mesh": "tet"` and `size_mm`. `fem run` exports STEP, meshes it with Gmsh into C3D10 tetrahedra with high-order optimization, and solves. Stresses converge with size; check at a second `--size`. Set `SOLIDCRAFT_CLI` to the SolidCraft 0.53.0 `solidcraft-cli`. See `iterations/quad-0002`.
- **Structural, voxel:** Gmsh fails on OpenSCAD STLs of the shroud mount (near-coincident cuts leave slivers), so OpenSCAD parts are voxelized into C3D8I hexahedra. Stepped surfaces make nodal peak stresses mesh-dependent; use `stress`'s sphere-averaged peak for criteria and run the case at a second `--pitch` as a mesh check. A 0.4 mm pitch on a 22 g part needs about 12 GB of RAM.
- **Fluid:** give a duct as `duct_profile_mm` in the sim config and a hover thrust as `target_total_thrust_N`. Ducted cases oscillate in the steady solver and end unconverged; compare them with `cfd average`, and lock the averaging window in the criteria. The ducted model is not validated against measurements. See `iterations/quad-0003` and `sim/docs/workflow.md`.

Needs OpenSCAD, CalculiX (`ccx`), Gmsh and SolidCraft (for tetrahedral meshes), OpenFOAM, Python 3 with NumPy, SciPy and Matplotlib, and Google Chrome.

Tests, from this folder: `python3 -m unittest test_store`, and `test_cadcheck` for the CAD checks (needs SolidCraft).
