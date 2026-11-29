# Shroud simulation

Axisymmetric hover simulation for comparing fan shroud profiles. The first stage is a bare actuator disk, used to check the pipeline against momentum theory. Shroud geometry is not implemented yet.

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
| `run.py` | Run one case |
| `bench.py` | Time the pipeline on a machine |
| `mesh.py` | Gmsh geometry and grading |
| `foam.py` | OpenFOAM case files, solver calls, mesh and field readers |
| `post.py` | Scoring, convergence check, images |
