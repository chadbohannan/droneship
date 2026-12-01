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

## Tools

| Command | Does | Writes |
|---------|------|--------|
| `render SCAD --out PNG` | OpenSCAD view, cropped | PNG and `PNG.json` (SCAD and geometry hashes) |
| `fem run CASE --out DIR` | Voxel hex mesh, CalculiX linear static; cached by geometry and case hash | `DIR/result.json`, `DIR/result.npz` |
| `fem metric DIR NAME` | `stress`, `displacement`, `tilt`, `radial_gap` from a solved case, no re-solve | Entry in `DIR/metrics.json` |
| `fem figure DIR KIND` | `bc`, `stress` or `displacement` image, any view or crop | PNG and `PNG.json` |
| `cfd run CONFIG --out DIR` | Axisymmetric actuator disk via `sim/run.py`; reuses a matching `sim/results/` run | `DIR/result.json`, pressure and velocity PNGs |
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

- **Structural:** Gmsh tetrahedral meshing fails on OpenSCAD STLs with grazing cuts, so `fem run` voxelizes the STL into C3D8I hexahedra. Stepped surfaces make nodal peak stresses mesh-dependent; use `stress`'s sphere-averaged peak for criteria and run the case at a second `--pitch` as a mesh check. A 0.4 mm pitch on a 22 g part needs about 12 GB of RAM.
- **Fluid:** the CFD has no shroud geometry yet.

Needs OpenSCAD, CalculiX (`ccx`), OpenFOAM, Python 3 with NumPy, SciPy and Matplotlib, and Google Chrome.
