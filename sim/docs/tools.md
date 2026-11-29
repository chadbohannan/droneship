# Tools

Versions below are what the pipeline was developed and run with on 2026-11-29 (Kali GNU/Linux Rolling, aarch64).

| Tool | Version | Job | Programs or modules used |
|------|---------|-----|--------------------------|
| Gmsh | 4.15.2 (`4.15.2+ds1-1`) | Mesh the wedge | `gmsh -3 -format msh22` |
| OpenFOAM | 1912 (`1912.200626-4`, Debian package) | Convert, check, and solve | `gmshToFoam`, `checkMesh`, `simpleFoam` |
| Open MPI | 6.0.0~rc2 (`openmpi-bin`) | OpenFOAM dependency; runs are serial | none directly |
| Python | 3.14.8 | Case generation, scoring, images | standard library |
| NumPy | 2.4.6 | Mesh geometry and field maths | `numpy` |
| Matplotlib | 3.10.9 | PNG images | `matplotlib` |

SciPy 1.17.1 is installed but the code does not import it. OpenSCAD and ParaView are not used.

## Installation on Debian-based systems

```
sudo apt-get update
sudo apt-get install gmsh openfoam python3-numpy python3-matplotlib
```

On the development machine this also upgraded `libxrender1` and `libxrender-dev`. Simulate first with `apt-get -s install ...` to see what your system would change.

## Known problems

| Problem | Effect | Handling |
|---------|--------|----------|
| `postProcess` exits with `error in IOstream "sha1"` | `writeCellCentres` and `writeCellVolumes` are unavailable | `foam.cell_geometry` computes both from `constant/polyMesh` |
| `PWD` differs from the process working directory | OpenFOAM prints `PWD is not the cwd()` | `foam.run` sets `PWD` to the case folder |
| Package downloads returned 404 | Install failed with a stale index | Run `apt-get update` |
