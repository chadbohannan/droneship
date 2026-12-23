# Shroud simulation

Axisymmetric hover simulation for comparing fan shroud profiles: an actuator disk, bare or inside a duct wall given as a cross-section. The bare disk is checked against momentum theory. Ducted cases match Pereira (2008) for a straight duct but give 30–50% too little duct thrust with a flared exit, so treat flared-duct results as a lower bound; average them with `average.py` (see [Workflow](docs/workflow.md)).

## Quick start

```
sudo apt-get install gmsh openfoam python3-numpy python3-matplotlib
./run.py configs/bare_disk.json
```

Results appear in `results/bare_disk/`.

## Documentation

| Page | Contents |
|------|----------|
| [Tools](docs/tools.md) | Versions, installation, known problems |
| [Workflow](docs/workflow.md) | Commands, configuration, stages, model, outputs, limits |
| [Performance](docs/performance.md) | Raspberry Pi timings and bare-disk validation |
| [Moving to x86_64](docs/porting-x86.md) | Porting steps, CPU and GPU notes |

## Files

| File | Job |
|------|-----|
| `run.py` | Run one case; with a target thrust, adjust the disk thrust while solving |
| `flow3d.py` | Three-dimensional case: surfaces (STL) meshed with snappyHexMesh, run in parallel; the same disk, physics and force integration. One duct, or the half craft (`--craft`), or with `"full": true` in the surfaces' `surfaces.json` a domain with no symmetry plane, for a body that is not symmetric (one tilt pod, `bicopter/pod_foam.py`); its OpenFOAM runs go through the machine's scheduler (`report/jobs.py`) when one serves ([Workflow](docs/workflow.md#three-dimensional-cases)) |
| `shed.py` | Vortex shedding from a strut's cross section: a 2D time-varying solve (`pimpleFoam`), its drag, side force, frequency and what it cost to run. Coarse by default: a smoke test, not a ranking. With `--film`, `figures` also draws two slowed clips, the start-up and the settled shedding, with the air's speed, its spin and the forces in step |
| `average.py` | Continue a finished case at fixed thrust and average power and thrust |
| `bench.py` | Time the pipeline on a machine |
| `mesh.py` | Gmsh geometry and grading: structured for a bare disk, mixed with a duct |
| `foam.py` | OpenFOAM case files, solver calls, mesh and field readers, duct and far-field forces |
| `post.py` | Scoring, convergence check, images |
| `validation/` | Pereira (2008) shroud data and the configs that reproduce it |
| `studies/` | Scripts that write and analyse a set of runs (`v3_duct.py`: v3 against open props, duct-length sweep) |
| `bicopter/` | Separate flight-simulation model of a tilting bicopter with optional balloon; see [bicopter/README.md](bicopter/README.md) |
