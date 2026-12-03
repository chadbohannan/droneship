# Workflow

One command takes a JSON config to a score and two images:

```
config -> mesh (Gmsh) -> convert and check -> solve (simpleFoam) -> score and images
```

A config either describes a bare actuator disk (`bare_disk.json`, structured mesh) or carries a duct cross-section (`duct_profile_mm`), which switches to a mixed mesh with the duct wall as a hole. `CAD/quad/ducted-motor-mount/gen_ducted_mount.py` writes the duct configs from the same numbers as the SolidCraft model of the part.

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

Ducted configs add these keys:

| Key | Example | Meaning |
|-----|---------|---------|
| `duct_profile_mm` | `[[51.5, 0], [51.5, 23], …]` | Closed (r, z) polygon of the duct wall in the part's frame; `[]` gives the mixed mesh without a duct |
| `rotor_z_mm` | 27 | Height of the disk centre in that frame |
| `target_total_thrust_N` | null | When set, the disk thrust is scaled until disk plus duct thrust is within 0.2% of it |
| `adjust_interval` | 1000 | Iterations between thrust adjustments |
| `max_iterations` | 12000 | Stop adjusting here, matched or not |
| `disk_turbulence` | `{"intensity": 0.1, "length_m": 0.01}` | Optional; absent or null is off. Holds k and ω in the disk zone at a rotor-wake level: k = 1.5 (I·v)², v the ideal induced velocity, ω = √k / (0.09^0.25 · length). Tested on the Pereira cases; it did not stop the diffuser separation |
| `rotor_disk` | `{"rpm": 3000, "blades": 3, "chord_m": 0.01, "root_cutout": 0.18, "collective_deg": 20, "tip_effect": 1.0, "polar": [[α°, Cd, Cl], …]}` | Optional; replaces the fixed disk force with OpenFOAM's blade-element `rotorDisk` (untwisted blades at fixed pitch, swirl included). The rotor sets its own thrust, so `target_total_thrust_N` must be null; `disk_thrust_N` comes from its logged lift. `thrust_N` is unused |
| `wall_layers` | `{"first_m": 2e-5, "ratio": 1.15, "thickness_m": 0.002, "fan_corners": false}` | Optional; quad layers on the duct wall (first height, growth ratio, total thickness) with low-Reynolds wall conditions (k fixed at 1e-10, `nutLowReWallFunction`) for a wall-resolved mesh. `fan_corners` adds layer fans where the outline turns by more than 45°. Gmsh's 2D layers are fragile: whether a duct meshes with or without fans depends on its exact outline (v3 and the 40 mm extension need fans; the Pereira ducts, v1 inboard, v2 and the 55 and 70 mm extensions fail with them; `duct_v1_outboard` fails `checkMesh` either way). Try the other setting when a new duct fails. The generator writes this and the limiter-off `turbulence` setting into every duct config |
| `turbulence` | `{"model": "kOmegaSST", "coeffs": {"b1": 1e-6}}` | Optional; RAS model name and coefficient overrides (default k-ω SST with its standard coefficients). `b1` = 1e-6 turns off SST's shear-stress limiter. `SpalartAllmaras` adds a `nuTilda` field but diverged on the Pereira diffuser |

## Stages

| Stage | Code | Checks that stop the run |
|-------|------|--------------------------|
| Mesh | `mesh.write_geo` (bare) or `mesh.write_geo_ducted` | none |
| Convert | `foam.build_mesh` | wedge patches found, `checkMesh` reports `Mesh OK.`, no unassigned faces |
| Physics | `foam.build_physics` | none |
| Solve | `simpleFoam`, in chunks when matching a target thrust (`run.solve`) | nonzero exit |
| Score | `post.score` | disk zone volume within 0.1% of expected, at least three saved iterations |
| Images | `post.images` | none |

## Model

| Item | Choice |
|------|--------|
| Geometry | Wedge slice around the prop axis |
| Propeller | Uniform axial force over a thin disk; no blades, swirl, or hub |
| Solver | Steady incompressible SIMPLE, k-omega SST turbulence; duct configs from `gen_ducted_mount.py` turn off its shear-stress limiter (`turbulence`) |
| Relaxation | p 0.3, U 0.6, k and omega 0.5, nuTilda 0.3; no non-orthogonal correctors |
| Boundaries | Total pressure of zero on the whole far field |
| Duct wall | No slip. Duct configs from `gen_ducted_mount.py`: 2 mm of quad layers, first cell 0.02 mm (y+ about 0.3), k = 0 and `nutLowReWallFunction` (`wall_layers`). Without `wall_layers`: k-ω SST wall functions on about 0.5 mm cells (30 cells per radius) |
| Duct force | Pressure and wall-function shear integrated from the saved fields (`foam.duct_force`); the packaged OpenFOAM crashes on any function object, including `forces` |

## Outputs

Each run writes `results/<name>/`, which Git ignores.

| Path | Contents |
|------|----------|
| `summary.json` | Config, cell count, power, convergence data, final residuals |
| `velocity.png`, `pressure.png` | Mirrored cross-section near the disk |
| `case/` | OpenFOAM case, ASCII fields, and `log.*` files |

## Averaging an unsteady case

Ducted cases with wall functions and the standard SST do not settle: the duct force swings by tens of percent between saves, the thrust loop keeps adjusting, and the run ends at `max_iterations` with `converged` false. With the current duct defaults, power varies by less than 1% between saves, but the three-save test can still fail, so average every ducted case the same way. `average.py` continues a finished case at its last disk thrust and averages it:

```
./average.py results/<name> --iterations 3000 --every 50
```

It writes `results/<name>/average.json`: mean and spread of disk power, duct thrust and total thrust over the saves, `power_at_target_W`, the mean power scaled to the target thrust by `P ∝ T^1.5`, and `power_half_change`, the change in mean power from the first half of the saves to the second (near zero when the window is long enough). Averaging solver iterations estimates the mean flow; it is not a time-accurate solution.

## Reading a result

- Ideal power for thrust `T`, disk area `A`, and density `ρ` is `P = T^1.5 / sqrt(2 ρ A)`.
- Simulated power is `T` times the volume-averaged downward velocity in the disk.
- `converged` is true when power over the last three saves varies by less than 0.5%. Three points can miss a slow drift, so also read `power_history_W`.
- Ducted results add `disk_thrust_N`, `duct_thrust_N` (pressure and viscous parts), `duct_share_of_thrust`, `thrust_error` and `thrust_matched`.
- `momentum_balance_error` compares the far-field momentum flux with disk plus duct thrust. It is about −6% even for the converged open disk, so treat it as a rough check of the force integration.

## Verification before comparing designs

1. Run coarse (`--mesh-scale 0.6667`), base, and fine (`--mesh-scale 1.5`) meshes.
2. Run a larger domain: `--set 'domain_radii={"side":45,"up":45,"down":60}'`.
3. Compare power ratios and check that each run converged.

Current results are in [performance.md](performance.md).

## Studies

| Script | Writes | Results |
|--------|--------|---------|
| `validation/pereira_configs.py` | Pereira (2008) shroud configs: fixed disk, blade-element rotor, wall-resolved rotor, wall-resolved rotor without the SST limiter | Fan Shroud Simulation Investigation (wiki), Validation section |
| `studies/v3_duct.py configs` | v3 against open props at both hover thrusts, and v3 extended to 40, 55 and 70 mm below the rotor | `studies/v3_duct.py analyse` prints both tables from the averaged runs |

## Limits

The model cannot represent blades (tip loading, swirl, tip leakage), motor arms, or a duct rim that varies around the circumference. Against Pereira (2008) it matches the duct's share of thrust for a straight duct but gives about half the measured share with a 10° diffuser, because the jet separates from the diffuser wall (`validation/pereira2008.json`, `validation/pereira_configs.py`). A blade-element rotor (`rotor_disk`), rotor-wake turbulence, a smaller tip gap and a wall-resolved mesh (`wall_layers`) do not change that. Turning off SST's shear-stress limiter recovers about a third of the gap (diffuser shares 0.35 and 0.25 against 0.49 and 0.50) and keeps the straight duct at 0.36. Do not trust diffuser results until that is resolved. Confirm design rankings on a thrust stand.
