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
./tool iter new CAD/quad/ducted-motor-mount --from 3 --source CAD/quad/ducted-motor-mount/ducted_motor_mount_v3.json --format solidcraft
R=quad/ducted-motor-mount/4
./tool criteria set $R < criteria.json && ./tool criteria lock $R   # locked criteria cannot change
cd $(./tool iter path $R)                                            # analyses as in Workflow, paths relative to here
./tool fem run cases/max.json --out results/fem_max                 # recorded in the store
./tool iter meta $R <<< '{"title": "..", "subject": "..", "prepared_by": "..", "summary": ".."}'
./tool block add $R --type text <<< '{"heading": "Mesh check", "body": ".."}'   # → {"block": "b1", "url": ..}
./tool block edit $R#b1 <<< '{...}'    # new version; old ones kept.   block rm, block list [--full]
./tool show $R                          # tree, criteria, verdict, problems.   report check $R
./tool review add $R [--agent] <<< '{"decision": "revise", "changes": ".."}'
```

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
| `figure` | `path`, `caption`, `width` (optional, CSS) |
| `table` | `heading` (optional), `columns`, `rows`, `caption` (optional) |
| `assumptions` | `items`: `quantity`, `value`, `status` (`estimate` or `measured`), `source`. Required. |

The renderer adds the header, the summary with the verdict and criteria table, the intent and hypothesis section, the reviewer form and the provenance appendix.

## Rules the build enforces

- `criteria.json` is locked, unchanged since locking, and every criterion's result was created after the lock. A changed hypothesis is a new iteration.
- The verdict is computed: `supported` only if every criterion passes, `refuted` if any fails, `inconclusive` if any has no result.
- An `assumptions` block is present, and every reference and figure resolves.

## Analysis notes

- **Structural, tetrahedral (preferred for stress):** give a SolidCraft script as `part` with `"mesh": "tet"` and `size_mm`. `fem run` exports STEP, meshes it with Gmsh into C3D10 tetrahedra with high-order optimization, and solves. Stresses converge with size; check at a second `--size`. Set `SOLIDCRAFT_CLI` to the SolidCraft 0.53.0 `solidcraft-cli`. See `iterations/quad-0002`.
- **Structural, voxel:** Gmsh fails on OpenSCAD STLs of the shroud mount (near-coincident cuts leave slivers), so OpenSCAD parts are voxelized into C3D8I hexahedra. Stepped surfaces make nodal peak stresses mesh-dependent; use `stress`'s sphere-averaged peak for criteria and run the case at a second `--pitch` as a mesh check. A 0.4 mm pitch on a 22 g part needs about 12 GB of RAM.
- **Fluid:** give a duct as `duct_profile_mm` in the sim config and a hover thrust as `target_total_thrust_N`. Ducted cases oscillate in the steady solver and end unconverged; compare them with `cfd average`, and lock the averaging window in the criteria. The ducted model is not validated against measurements. See `iterations/quad-0003` and `sim/docs/workflow.md`.

Needs OpenSCAD, CalculiX (`ccx`), Gmsh and SolidCraft (for tetrahedral meshes), OpenFOAM, Python 3 with NumPy, SciPy and Matplotlib, and Google Chrome.
