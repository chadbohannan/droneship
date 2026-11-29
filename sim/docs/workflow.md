# Workflow

One command takes a JSON config to a score and two images:

```
config -> mesh (Gmsh) -> convert and check -> solve (simpleFoam) -> score and images
```

Shroud geometry and OpenSCAD export are not implemented. The only case is a bare actuator disk.

## Run a case

Run from `sim/`.

```
./run.py configs/bare_disk.json
./run.py configs/bare_disk.json --mesh-scale 1.5 --tag bare_disk_fine
./run.py configs/bare_disk.json --set thrust_N=5 --tag bare_disk_5N
```

Running a name again deletes and replaces its results folder.

## Configuration

| Key | Value in `bare_disk.json` | Meaning |
|-----|---------------------------|---------|
| `name` | `bare_disk` | Default results folder |
| `disk_radius_m` | 0.0505 | Half the listed 101 mm prop diameter |
| `disk_thickness_m` | 0.004 | Thickness of the force zone |
| `thrust_N` | 3.0 | Fixed thrust on the full disk; a test value, not a measurement |
| `air_density_kg_m3` | 1.225 | Air density |
| `air_kinematic_viscosity_m2_s` | 1.5e-5 | Air viscosity |
| `wedge_angle_deg` | 5.0 | Slice angle |
| `domain_radii` | side 30, up 30, down 40 | Far-field distance in disk radii |
| `cells_per_radius` | 30 | Mesh resolution; `--mesh-scale` multiplies it |
| `iterations` | 4000 | Fixed iteration count; no early stop |
| `write_interval` | 500 | Iterations between saved fields |

## Stages

| Stage | Code | Checks that stop the run |
|-------|------|--------------------------|
| Mesh | `mesh.write_geo` | none |
| Convert | `foam.build_mesh` | wedge patches found, `checkMesh` reports `Mesh OK.`, no unassigned faces |
| Physics | `foam.build_physics` | none |
| Solve | `simpleFoam` | nonzero exit |
| Score | `post.score` | disk zone volume within 0.1% of expected, at least three saved iterations |
| Images | `post.images` | none |

## Model

| Item | Choice |
|------|--------|
| Geometry | Wedge slice around the prop axis |
| Propeller | Uniform axial force over a thin disk; no blades, swirl, or hub |
| Solver | Steady incompressible SIMPLE, k-omega SST turbulence |
| Relaxation | p 0.3, U 0.6, k and omega 0.5; no non-orthogonal correctors |
| Boundaries | Total pressure of zero on the whole far field |

## Outputs

Each run writes `results/<name>/`, which Git ignores.

| Path | Contents |
|------|----------|
| `summary.json` | Config, cell count, power, convergence data, final residuals |
| `velocity.png`, `pressure.png` | Mirrored cross-section near the disk |
| `case/` | OpenFOAM case, ASCII fields, and `log.*` files |

## Reading a result

- Ideal power for thrust `T`, disk area `A`, and density `ρ` is `P = T^1.5 / sqrt(2 ρ A)`.
- Simulated power is `T` times the volume-averaged downward velocity in the disk.
- `converged` is true when power over the last three saves varies by less than 0.5%. Three points can miss a slow drift, so also read `power_history_W`.

## Verification before comparing designs

1. Run coarse (`--mesh-scale 0.6667`), base, and fine (`--mesh-scale 1.5`) meshes.
2. Run a larger domain: `--set 'domain_radii={"side":45,"up":45,"down":60}'`.
3. Compare power ratios and check that each run converged.

Current results are in [performance.md](performance.md).

## Limits

The model cannot represent blade-tip clearance, motor arms, or a shroud rim that varies around the circumference. Confirm design rankings on a thrust stand.
