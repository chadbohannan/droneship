# Fan Shroud Simulation Investigation

An investigation into the droneship fan shroud and a simulation pipeline for comparing designs, validated against published shrouded-rotor tests; the ducted v3 design is kept, with its weight as the open problem.

## Overview

The [test-bench build](droneship-test-bench.md) flew with printed fan shrouds. A review of the CAD raised concerns about those shrouds, which led to a pipeline in `sim/` that is meant to rank shroud profiles in hover before printing them.

The pipeline simulates an actuator disk, a thin zone that pushes air without modeling blades, either bare or inside a duct wall given as a cross-section. It ran first on a Raspberry Pi Compute Module 5 and now runs on x86_64. Iteration quad-0003 used it to compare the printed duct, a revised duct and open props at hover (see [Duct Comparison](#duct-comparison-quad-0003)), and quad-0004 tested a 10 mm lip on a longer arm (see [Longer Arm and 10 mm Lip](#longer-arm-and-10-mm-lip-quad-0004)).

A check against published shrouded-rotor tests then showed that the model gave about half the measured duct thrust whenever the duct has a flared exit (see [Validation Against Pereira (2008)](#validation-against-pereira-2008)). Resolving the wall boundary layer and turning off the k-omega SST shear-stress limiter closed about a third of that gap and is now the default for duct runs. It still matches a straight duct, but flared exits remain 30–50% low. The quad-0004 duct and the duct-length sweep both have a 6° flared exit, so read their results as a lower bound on the duct's benefit. The duct's power case is weak; it is kept for other reasons (see [Why Ducted](#why-ducted)).

## Shroud Analysis

These findings come from CAD dimensions and general ducted-fan principles, assuming the motors sit on top of the arms and push air downward. No thrust was measured. The printed shroud is `CAD/parts/ducted_motor_mount_4in_prop.scad`, whose shroud geometry is the same as `v3`.

| Concern | Detail | Candidate change |
|---------|--------|------------------|
| Low rim on `v3` | A curved cut leaves 28 mm outboard and 43 mm inboard; the modeled blade spans 20–26 mm | Measure the real prop height; keep the rim above the prop all round |
| No inlet lip | Both versions have a square edge | Rounded lip, starting near 10 mm radius |
| Narrowing exit on `v3` | Inner diameter falls from 106 mm to 102 mm toward the exit | Straight or mildly expanding exit |
| Tip clearance | Nominal 1.4–1.8% of diameter near the blade | About 1% or less, with a stiffer shroud |
| Thin wall | 1 mm | Stiffening ring |

For an ideal duct at equal power, static thrust relative to an open prop is:

```
T_ducted / T_open = (2σ)^(1/3)
```

where `σ` is exit area divided by prop disk area. The ratio is 1.26 for a straight duct (σ = 1) and 1.34 for σ = 1.2. Real gains are smaller because of losses, tip clearance, and flow separation. A flare of 5–7° per side over the roughly 20 mm below the modeled blade gives σ near 1.1, about 3% more ideal thrust than a straight exit. The lip radius, clearance, and flare figures are starting points that have not been verified for this build.

## Why Ducted

The build uses the ducted Gemfan D4-5 (4 in, 5 blades) instead of a larger open 2-blade prop, on the quad and on the planned balloon-assisted tilt-rotor [bicopter](bicopter-airframe.md). The reasons were chosen by intuition; this section records how each holds up against general rotor principles and the simulations on this page. None of them has been measured on this build.

| Reason | Holds? | Basis |
|--------|--------|-------|
| Safety: the duct guards the blades | Yes | The duct keeps blades away from people, objects and, on the bicopter, the balloon envelope. An open prop of larger diameter sweeps a larger exposed disk. |
| Smoother gyroscopic behaviour when tilting | Yes | A 2-blade prop's inertia differs along and across the blades, so the precession torque during a tilt pulses at twice the rotation rate. Three or more blades have the same inertia in every direction in the rotor plane, so the torque is steady. |
| Better throttle response | Yes, but not from the duct | Response depends on how fast the motor can change rotor speed, which favours a small, light rotor. The small diameter gives it; the duct and blade count do not. |
| Lower noise | Mostly no | Rotor noise rises steeply with tip speed. At equal thrust a larger prop turns slower with a lower tip speed, so it is usually quieter. A duct can block some blade noise to the side, but the blade tips passing close to the wall can add tonal noise. |

The cost is hover power. Ideal induced power at thrust `T` is:

```
P = T^1.5 / sqrt(2 ρ A)
```

where `ρ` is air density and `A` is rotor disk area. At equal thrust, power scales with 1/D, so an open prop 25% larger in diameter needs 0.8 times the ideal power. The duct recovers part of this. In the current model it saves at least 5% at equal thrust, and more in reality because the model understates flared exits. But the v3 duct and spokes weigh about 21 g per motor, and a 5% saving breaks even at about 6 g (see [Longer Arm and 10 mm Lip](#longer-arm-and-10-mm-lip-quad-0004)).

Keep the duct for safety and tilt behaviour, treat its weight as the main design lever, and settle the power cost on a thrust stand against an open prop of the same motor.

## Simulation Pipeline

```
config -> mesh (Gmsh) -> solve (OpenFOAM simpleFoam) -> score and images (Python)
```

| Topic | Document |
|-------|----------|
| Quick start | [sim/README.md](../../../../sim/README.md) |
| Tool versions and known problems | [Tools](../../../../sim/docs/tools.md) |
| Commands, settings, model, and limits | [Workflow](../../../../sim/docs/workflow.md) |
| Timings and validation data | [Performance](../../../../sim/docs/performance.md) |
| Porting steps and GPU notes | [Moving to x86_64](../../../../sim/docs/porting-x86.md) |

One source of geometry feeds both models: [`CAD/quad/ducted-motor-mount/gen_ducted_mount.py`](../../../../CAD/quad/ducted-motor-mount/gen_ducted_mount.py) writes the SolidCraft scripts of the mount and the duct cross-sections in `sim/configs/`. A ducted config meshes a structured column over the disk radius and a mixed mesh around the duct wall. It resolves the wall boundary layer with thin cell layers (first cell y+ about 0.3), runs k-omega SST without its shear-stress limiter, integrates the duct's pressure and shear force from the saved fields, and adjusts the disk thrust until disk plus duct thrust meets a target.

The model cannot judge blade-tip effects or motor arm blockage, and it brackets the uneven `v3` rim by running its lowest and highest sections. Check design rankings on a thrust stand.

## Findings

### Bare-Disk Validation

Ideal power at 3 N thrust is 37.09 W. The thrust is a test value, not a measurement.

| Case | Cells | Simulated power | Above ideal | Converged |
|------|-------|-----------------|-------------|-----------|
| Coarse | 10,070 | 39.42 W | 6.3% | Yes |
| Base | 22,594 | 38.22 W | 3.1% | No (0.60% drift, limit 0.5%) |
| Fine | 50,813 | 38.38 W | 3.5% | Yes |
| Large domain | 31,296 | 38.35 W | 3.4% | Yes |

The cause of the gap to momentum theory is not identified. The abrupt edge of the uniform disk force and the turbulence model are untested candidates.

### Duct Comparison (quad-0003)

Ducted cases do not settle in the steady solver: the duct force swings by tens of percent between saves. The table uses `average.py` means over 60 saves, with power scaled to each design's hover thrust. Hover thrust comes from an estimated 750 g all-up weight, with the mounts swapped for each design. These are post-hoc estimates from an unvalidated model.

| Design | Mount mass | Hover thrust | Power | Over open props |
|--------|-----------|--------------|-------|-----------------|
| Open props on the revised arm | 12.1 g | 1.74 N | 16.7 W | 1.00 |
| Printed duct, 28 mm rim section | 22.3 g | 1.84 N | 19.6 W | 1.17 |
| Printed duct, 42 mm rim section | 22.3 g | 1.84 N | 20.2 W | 1.21 |
| Revised duct: 6 mm lip, 1.0 mm gap | 28.0 g | 1.90 N | 19.9 W | 1.19 |
| Revised duct at open-prop thrust | — | 1.74 N | 17.4 W | 1.04 |

The jet leaves the inner wall just below the disk and narrows inside the duct, so neither duct gets the full-exit flow that makes ideal ducts efficient. The lip is limited to 6 mm by the top-plate post at the mounting pin, and the exit can't flare without reaching the box corner post. A larger lip needs the motor moved out from the pin. The full report is [`report/iterations/quad-0003/`](../../../../report/iterations/quad-0003/run.sh).

> **Superseded:** quad-0003 recommended deciding whether the duct is worth keeping, leaning toward open props with a light guard. The duct is kept for safety and tilt behaviour ([Why Ducted](#why-ducted)); quad-0004 gave it room for a 10 mm lip, and the current model, checked against a published straight duct, shows it saving at least 5% at equal thrust. Its weight, not its shape, is now the problem.

### Longer Arm and 10 mm Lip (quad-0004)

Iteration quad-0004 moved the motor from 58 to 67 mm from the mounting pin. That made room for a 10 mm inlet lip and a 6° flared exit. Two 2 mm side spokes and a root web stiffen the mount (`CAD/quad/ducted-motor-mount/ducted_motor_mount_v3.json`). Its criteria used the averaged power from the start, so these numbers are locked results, not post-hoc estimates. They used the model before validation (wall functions, standard SST); the rerun below uses the current setting.

| Design | Mount mass | Hover thrust | Power | Over open props |
|--------|-----------|--------------|-------|-----------------|
| Open props on the 67 mm arm | 15.8 g | 1.78 N | 17.2 W | 1.00 |
| v3 duct: 10 mm lip, 6° exit flare | 36.7 g | 1.98 N | 19.7 W | 1.14 |
| v3 duct at open-prop thrust | — | 1.78 N | 16.7 W | 0.97 |

The jet now stays on the duct wall down to the exit. At equal thrust the duct saves about 3% (the fine mesh suggests up to about 6%), and the averaged solution is steady. The duct and spokes add about 21 g per motor, which costs about 18% in hover power. Against the ideal open disk, the duct breaks even only at about 4 g per motor. Structurally the 67 mm arm is stiffer than the 58 mm one: 0.37° motor tilt and 4.9 MPa at 8 N, against 0.43° and 5.5 MPa. The full report is [`report/iterations/quad-0004/`](../../../../report/iterations/quad-0004/run.sh).

Rerun on 2026-12-02 with the setting closest to Pereira (2008) (wall-resolved duct wall and SST without its shear-stress limiter, see [Validation](#validation-against-pereira-2008)), same thrusts, averaging and base mesh, outside the locked report. [`sim/studies/v3_duct.py`](../../../../sim/studies/v3_duct.py) writes these configs and the sweep below, and prints both tables:

| Design | Duct share | Power | Over open props | quad-0004 |
|--------|-----------|-------|-----------------|-----------|
| Open props on the 67 mm arm | — | 17.25 W | 1.00 | 1.00 |
| v3 duct at its hover thrust (1.98 N) | 0.221 | 19.31 W | 1.12 | 1.14 |
| v3 duct at open-prop thrust (1.78 N) | 0.221 | 16.38 W | 0.950 | 0.969 |

The duct's share rises from 0.189 to 0.221 and the saving at equal thrust from 3% to 5%. The open disk's power is unchanged to four figures, so the change comes from the duct wall. With power scaling as thrust to the 1.5 power, a 5% saving breaks even at about 6 g of duct and spokes per motor, against 21 g now. The model still understates a flared exit, so the true saving is likely larger; the fine-mesh check has not been repeated with the new setting.

The "open props" rows in both tables are an ideal open actuator disk, not the Gemfan D4-5 run without its duct. The D4-5 is a five-blade prop designed for a duct, with heavily loaded tips that rely on the duct wall. Open, it would lose more to tip vortices than the uniform disk, by an amount the model can't estimate. The tables therefore overstate the duct's penalty. A fair open alternative needs a different prop designed for unducted use; on the 58 mm arm it is limited to 4 in, because the box corner is about 51 mm from the motor axis.

The duct stays the working design, for the quad and for the tilt-rotor pods. Its weight is the lever to work on, and a thrust-stand test of the D4-5 with and without the duct settles the question.

### Duct Length Sweep

In ideal momentum theory a duct helps by stopping the wake from contracting: the rotor moves more air, more slowly, for the same thrust, and the lip suction that results carries part of the thrust. Theory gives the v3 duct (exit area 1.14 × disk area) a 56% duct share of thrust and 0.66 × the open rotor's power. The model gave 19.5% and 0.97. The jet leaves the v3 duct only 27 mm (0.53 R) below the disk with the pressure still above ambient, and keeps contracting afterwards.

To test whether a longer duct fixes this, the v3 wall was extended below the rotor at the same 6° flare, at the open rotor's hover thrust (1.78 N). Results are exploratory, not a locked iteration:

| Wall below rotor | Exit / disk area | Duct share | Air through disk (as wake area / disk) | Power vs ideal open, equal thrust | Added wall | Hover power vs ideal open, with weight |
|------------------|------------------|------------|-----------------------------------------|-------------------------------------|-----------|-----------------------------------------|
| 27 mm (v3) | 1.14 | 19.5% | 0.76 | 0.969 | — | 1.14 |
| 40 mm | 1.20 | 20.2% | 0.79 | 0.983 | +5.6 g | 1.21 |
| 55 mm | 1.27 | 22.4% | 0.99 | 1.071 | +12.3 g | 1.38 |
| 70 mm | 1.34 | 20.4% | 0.90 | 1.043 | +19.1 g | 1.41 |

A longer duct pulled more air through the disk, but the duct's share stayed near 20%, so power rose instead of falling. The extra air was lost to separation along the wall and a vortex ring at the exit edge. Added wall mass assumes a 1 mm polylactic acid (PLA) wall at 1.24 g/cm³. The longer cases were less steady (power swings 3–6% between saves) and stopped up to 3.8% off the target thrust, so 40 mm is indistinguishable from 27 mm. The validation below shows the cause is in the model, so these numbers are not a reason to rule out a longer duct.

Rerun on 2026-12-02 with the wall-resolved, limiter-off setting (same thrust, averaging and wall mass):

| Wall below rotor | Duct share | Wake area / disk | Power vs open, equal thrust | Hover power vs open, with weight |
|------------------|------------|------------------|-----------------------------|----------------------------------|
| 27 mm (v3) | 22.0% | 0.77 | 0.950 | 1.12 |
| 40 mm | 22.4% | 0.80 | 0.959 | 1.18 |
| 55 mm | 24.2% | 0.87 | 0.979 | 1.26 |
| 70 mm | 24.7% | 0.91 | 0.993 | 1.34 |

All four runs are steady (power within 1% across the averaged saves) and within 0.3% of the target thrust. The ranking is now monotonic: every added length costs power, at equal thrust and more so with the wall's weight. The wake still contracts below the disk area even with a 1.34 exit area ratio, so the diffuser is not filling, which is the same failure the Pereira validation shows. The trend therefore still says more about the model than the duct, and a thrust stand is the way to settle duct length.

### Validation Against Pereira (2008)

Pereira's University of Maryland dissertation tested 17 shrouds on a 16 cm, three-blade, flat-plate rotor in hover. The shrouds have a semicircular lip, a conical diffuser and a cylindrical outer wall, with the rotor at the throat. The tests varied lip radius (6.5–13% of throat diameter Dt), diffuser included angle (0–20°), diffuser length (31–72% Dt) and tip clearance (0.1–1.6% Dt). The shroud's share of thrust was found by integrating measured wall pressure, which makes it an upper bound because it omits skin friction and strut download. The extracted geometry and digitized results are in [`sim/validation/pereira2008.json`](../../../../sim/validation/pereira2008.json), and [`sim/validation/pereira_configs.py`](../../../../sim/validation/pereira_configs.py) writes the configs for every variant below. Total power is not comparable with an actuator disk, because the flat-plate blades' profile drag dominates it.

Three of the shrouds were rebuilt from their published dimensions by [`sim/validation/pereira_configs.py`](../../../../sim/validation/pereira_configs.py) and run at 0.30 N. That thrust assumes 3000 rpm, the middle of the 2000–4000 rpm tested. The 0.6% and 0.8% tip-clearance models were used because a 0.1% (0.16 mm) gap is smaller than the wall cells.

| Pereira model | Measured duct share (collective 20°) | Model | Model with disk turbulence | Model with `rotorDisk` |
|---------------|--------------------------------------|-------|-----------------------------|------------------------|
| 9% lip, straight (0°) duct, 0.6% gap | 0.35 | 0.335 | 0.338 | 0.350 |
| 13% lip, 10° diffuser, 72% length, 0.6% gap | 0.49 | 0.263 | 0.283 | 0.271 |
| 13% lip, 10° diffuser, 31% length, 0.8% gap | 0.50 | 0.222 | 0.214 | 0.195 |

The model matches the straight duct but gives about half the measured share with a diffuser. In the model the jet separates from the diffuser wall just below the disk and narrows to about 0.7 R at the exit. Pereira measured the jet filling the exit, with average exit velocity within about 15% of momentum theory. The straight-duct run's far-field momentum balance is off by 13%, so its match is less certain than the table suggests. The measured shares were read off plots by eye, to about ±0.0007 in thrust coefficient.

Holding the turbulence in the disk at a rotor-wake level (10% intensity, 1 cm length scale, the `disk_turbulence` option) did not change the result, so a near-laminar jet is not the cause.

The `rotorDisk` column replaces the uniform disk with OpenFOAM's blade-element rotor (the `rotor_disk` option): Pereira's three untwisted flat-plate blades, 1 cm chord, 18% root cutout, 20° pitch, 3000 rpm, and an assumed low-Reynolds flat-plate polar. The rotor sets its own thrust, so the runs also test the rotor model. Its rotor thrust coefficient matches the diffuser tests (0.0096–0.0098 against 0.0098–0.0104 measured) and is 25% low on the straight duct (0.0098 against 0.0130). The runs settle better than the fixed disk, and the far-field momentum balance is within 2–6%.

The duct share does not improve, so swirl and radial loading are ruled out as the cause. In every run, including the straight duct, a band of reversed flow about 5–8 mm wide runs along the wall from the throat to the exit. A rerun of the 10° diffuser with the tip gap cut from 0.95 mm to 0.3 mm gave the same share (0.271), so the unloaded gap ring is ruled out too. What remains is how steady, axisymmetric k-omega SST (shear stress transport) with wall functions predicts separation in an adverse pressure gradient at this low Reynolds number (about 50,000 on the throat diameter):

- **Wall treatment (ruled out).** The base meshes already put the first wall cell at a median y+ of about 1.5 (at most 5), so the wall functions were mostly running in their low-Reynolds mode. A rerun of the 10° diffuser with 20 quad layers on the wall (the `wall_layers` option), first cell centre at 0.01 mm (y+ ≈ 0.3), and low-Reynolds wall conditions gave a duct share of 0.266, averaged over saves from 1500 to 4000 iterations, against 0.276 with wall functions. The reversed band stayed 8–10 mm wide. The straight duct with the same treatment kept its share of 0.350.
- **Turbulence model (part of the gap).** k-omega SST caps eddy viscosity in adverse pressure gradients with its shear-stress limiter, and is known to separate early in some diffusers. Turning the limiter off (`b1` = 1e-6 through the `turbulence` option, which leaves eddy viscosity as k/ω) on the wall-resolved mesh gave the results below. The runs settle, and the far-field momentum balance is within 1%. Spalart–Allmaras, tried as a low-Reynolds alternative to realizable k-epsilon (whose OpenFOAM wall treatment needs log-law wall functions), diverged in its `nuTilda` equation before iteration 1200 twice, the second time with relaxation 0.3, and gave no result.

  | Pereira model | Measured | SST, wall-resolved | SST without limiter, wall-resolved |
  |---------------|----------|--------------------|------------------------------------|
  | 9% lip, straight duct | 0.35 | 0.352 | 0.360 |
  | 13% lip, 10° diffuser, 72% length | 0.49 | 0.266 | 0.347 |
  | 13% lip, 10° diffuser, 31% length | 0.50 | — | 0.245 (0.195 with standard SST and wall functions) |

  Without the limiter the reversed band in the long diffuser narrows from 8–10 mm to 5 mm and closes to about 1 mm at the exit. The limiter accounts for roughly a third of the gap; diffuser shares are still 30–50% low.
- **Blade unsteadiness.** Tip vortices passing the wall mix momentum into the boundary layer. No steady axisymmetric model represents that. Resolving it needs a 3D, time-accurate model of the blades, which the installed `snappyHexMesh`, MPI and `pimpleFoam` support. That takes days of setup, hours per case, and a 3D blade model of the D4-5, which does not exist yet. Since then the bicopter's work has added a 3D steady solve of the whole pod with a disk, and 2D slices with moving blades of the D4-5's measured width ([CFD Tooling](../cad-tooling/cfd-tooling.md)); neither resolves tip vortices at the wall.

### Fine-Mesh Crash with Wall Layers

On 2026-12-02 the v3 duct config (`sim/configs/duct_v3.json`) crashed Gmsh at 45 cells per radius, the mesh check that quad-0004 criterion C7 depends on. Gmsh 4.12.1 segfaulted (exit −11) in 0.7 s and 70 MB at "Meshing surface 600", every time and with nothing else running. The backtrace is in quad recombination (`removeTwoQuadsNodes` ← `recombineIntoQuads`). The same config at the base 30 cells per radius meshes and runs.

The trigger is the `wall_layers` boundary-layer field (`Field[7]`, written by `sim/mesh.py`) that commit 254cc3d added to the duct configs: first cell 2e-5 m, growth ratio 1.15, total thickness 0.002 m, with layers around the fan corners. The earlier fine-mesh run of v3, without wall layers (`sim/results/duct_v3_d8486c09`), meshed. Results from varying the field on the crashing `.geo`:

| Change | Result |
|--------|--------|
| None | Segfault, every run |
| `BoundaryLayer Field` removed | Meshes |
| Layer thickness 2.5, 2, 1.5, 1 or 0.4 mm | Segfault |
| Layer thickness 0.3 mm | Meshes |
| Recombination off, or `RecombinationAlgorithm` 0 | No segfault; fails with 3 intersections in the 1D mesh on the boundary-layer curves and "Edge not recovered" |
| Fan points removed | No segfault; fails with 132 intersections |
| `Mesh.Algorithm` 5 or 8, growth ratio 1.2, no 3D extrude | Segfault |

The layers intersect themselves, and recombination crashes on the broken mesh. The likely cause, not yet confirmed, is that the 2 mm layers are thicker than the duct lip, which is about 1 mm thick in the profile (r = 52.95 to 53.95 mm). Layers from both faces and the fan corners then overlap. At the base resolution the overlap happens to leave a valid mesh; the finer wall spacing at 45 cells per radius breaks it. The 44 and 46 cells-per-radius cases have not been tried. See [Meshing](../cad-tooling/meshing.md#boundary-layer-fields) for the general failure and checks.

Two consequences follow. A wall-layer thickness of 0.3 mm meshes and is still about 15–20 cells at this first-cell height and growth ratio, but the thickness that meets the y+ target has not been chosen, and both resolutions need rechecking with it. Also, quad-0004's cached CFD results cannot be regenerated from the current configs: the configs changed in 254cc3d, so a rerun computes new cases rather than reusing the cache. The variant `.geo` files and logs are not kept in the repository.

### Raspberry Pi Performance

- One base case takes an estimated 17 minutes for 4000 iterations.
- Four different cases run together took up to 110 minutes.
- In a 40-iteration test, total solver throughput was 1.02× with two copies and 0.82× with four, relative to one.
- Shared memory-system contention is the most plausible cause. RAM bandwidth and L3 cache contention were not separated.

### GPU

The pipeline runs on CPU only. GPU offload is unlikely to help meshes of this size, based on search summaries of sources that were not read directly. See [Moving to x86_64](../../../../sim/docs/porting-x86.md).

## Resume on the New Machine

1. Get the repository, including `sim/`, onto the machine. `sim/results/` is not tracked, so Raspberry Pi fields and images do not transfer through Git.
2. Install Gmsh, OpenFOAM, NumPy, and Matplotlib as described in [Tools](../../../../sim/docs/tools.md).
3. From `sim/`, run a short case: `./run.py configs/bare_disk.json --set iterations=300 --set write_interval=100 --tag smoke`.
4. Benchmark: `./bench.py --label <machine-name> --concurrency 1 2 4 8`, limited to the physical core count.
5. Repeat the [verification runs](../../../../sim/docs/workflow.md#verification-before-comparing-designs) and compare power with the table above.

## Open Tasks

- [x] Confirm the pipeline runs on x86_64.
- [ ] Stop runs automatically when power settles, with a stronger convergence test than three saved values.
- [ ] Compute mesh geometry once per run to shorten post-processing.
- [ ] Explain the 3.5% gap: taper the disk force at the edge and try a run without the turbulence model.
- [x] Add parametric shroud geometry (SolidCraft, not `.scad`).
- [x] Simulate the printed shroud revision (quad-0003).
- [x] Validate a ducted case against published ducted-fan data (Pereira 2008: straight duct matches, diffusers give half the measured duct share).
- [x] Rerun the Pereira cases with the `rotorDisk` source (works on the wedge mesh; rotor thrust matches, duct share does not improve; tip gap ruled out).
- [x] Rerun the 10° Pereira diffuser with a wall-resolved mesh (y+ ≈ 0.3): share 0.266 against 0.276; wall functions ruled out.
- [x] Rerun the Pereira diffusers with the SST limiter off (0.347 and 0.245 against 0.49 and 0.50; straight duct 0.360) and with Spalart–Allmaras (diverged).
- [x] Rerun v3 with the wall-resolved, limiter-off setting (equal-thrust saving 5% against 3%).
- [x] Rerun the duct-length sweep with the same setting (steady; longer ducts cost power, but the diffuser still does not fill).
- [ ] Fix the v3 fine-mesh Gmsh crash: limit `wall_layers` thickness to under half the thinnest duct wall (0.3 mm meshes), choose the value from the y+ target, recheck at 30 and 45 cells per radius, and add a 2D intersection check before 3D meshing in `sim/mesh.py` / `sim/foam.py`.
- [x] Lock the averaging window in the criteria (quad-0004).
- [ ] Replace iteration averaging with a transient solver.
- [x] Try a lip larger than 6 mm with the motor moved out (quad-0004: 10 mm lip on a 67 mm arm).
- [ ] Reduce duct and spoke weight (about 21 g per motor in quad-0004).
- [ ] Thrust-stand the D4-5 in the v3 duct and open, thrust against current, to measure the open-prop tip-loss penalty the model leaves out.
- [ ] Measure prop height above the arm and the all-up weight.
- [ ] Compare thrust and current with and without a shroud on a thrust stand.

## Related Concepts

- [Droneship Test-Bench Build](droneship-test-bench.md)
- [Propellers](../propulsion/propellers.md)
- [Propulsion System Design](../propulsion/propulsion-system-design.md)
- [Agentic CAD Tooling](../cad-tooling/agentic-cad-landscape.md) — candidate tools that could generate the shroud geometry
- [FEM Solvers](../cad-tooling/fem-solvers.md) — structural solvers, used for the duct's and arm's stress and tip gap
- [Agent Design Loop](../cad-tooling/agent-design-loop.md) — how this pipeline fits an agent-driven design loop
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — OpenFOAM editions, agent systems and result extraction

## Sources

- Project CAD files `CAD/motor_mount_arm_v2.scad` and `CAD/motor_mount_arm_v3.scad` (in git history before `f0997a8`) — 2026-11-29
- Project CAD file `CAD/parts/ducted_motor_mount_4in_prop.scad` — 2026-11-30
- [Raspberry Pi simulation performance and validation](../../../../sim/docs/performance.md) — 2026-11-29
- [Design iteration quad-0003](../../../../report/iterations/quad-0003/run.sh) and its PDF report — 2026-12-01
- [Design iteration quad-0004](../../../../report/iterations/quad-0004/run.sh) and its PDF report — 2026-12-01
- [Pereira, J. L., *Hover and Wind-Tunnel Testing of Shrouded Rotors for Improved Micro Air Vehicle Design*, PhD dissertation, University of Maryland, 2008](https://drum.lib.umd.edu/handle/1903/8752) — 2026-12-01

<!-- linted: 2026-12-27 -->
