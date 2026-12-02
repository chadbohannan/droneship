# Tilt-twin airframe plan

Airframe for a wingless two-rotor craft with each rotor on a servo-driven tilt axis, flown by ArduCopter's bicopter frame (`FRAME_CLASS` 10). The simulation model is `sim/bicopter/`; its findings set the requirements here.

Scope: the no-balloon craft first, because stock ArduCopter flies it in SITL. The balloon mount and load hook are listed as later fixtures and must not change the parts below.

## Conventions

Body frame FRD, origin at the midpoint of the two tilt axes, as in `sim/bicopter/bicopter.json`: x forward, y right, z down. The tilt axes lie on the y axis.

## Requirements

| # | Requirement | Value | Source |
|---|-------------|-------|--------|
| R1 | Rotor centre span | 266 mm (±133 mm) | Test-bench build; `bicopter.json` |
| R2 | Tilt range, commanded | ±40° | `bicopter.json` `tilt.max_deg` |
| R3 | Tilt range, mechanical stops | ±45° | Margin over R2 so a servo overshoot hits a stop, not the frame |
| R4 | Tilt rate | 600°/s or more | `bicopter.json` (estimate) |
| R5 | Servo torque | 3 kg·cm or more, metal gears | Gyroscopic torque about 1.3 kg·cm at hover and 600°/s, estimated prop inertia |
| R6 | Tilt play at the pod | As small as the servo gears allow | Backlash makes the controller hunt |
| R7 | Centre of mass below tilt axis | 30–50 mm, adjustable | SITL flew well at 39 mm |
| R8 | IMU position | Near the tilt axis | Less lever-arm acceleration |
| R9 | Shroud clearance at ±45° | No contact with boom, block, body, gear | The printed shroud swung to about 51 mm below the axis at 40°; recompute for the v3 duct in V3 |
| R10 | Landing gear | Below the lowest part (battery, about 95 mm), clear of R9 | `bicopter.json` `gear_pos_m` 100 mm |
| R11 | Boom | Stiff in torsion | Differential tilt for yaw twists the boom |
| R12 | Access | Battery swap, Pi SD card and USB, antenna placement without disassembly | |
| R13 | Later fixtures | Balloon mount about 150 mm above the axis; load hook below with adjustable hang | `bicopter.json` `balloon.mount_gap_m`, `load.hang_m` |

## Reused parts

The current generation of the CAD is the square body (commit `ea43c43`, "square body; 16mm motor mount", merged in `f0997a8`). It sits in `CAD/` with `parts/`, `models/` and a shared `params.scad`. The merge removed the earlier generation (`motor_mount_arm_v1`–`v3`, the 80 × 110 mm box), whose 12 mm motor pattern was for a 3800 kV motor, not the 2207.

| Part | File in `CAD/` | Use |
|------|------|-----|
| Flight-controller box | `parts/flight_controller_*` with `params.scad` `flight_controller_box_params()`: 110 × 110 mm hole pattern, 120 × 120 mm outside, 45 mm tall, 3 mm floor with Pi mounts | Body. Unchanged; it now hangs below the boom instead of carrying arms at its floor. |
| Duct | v3 duct from `CAD/solidcraft/gen_ducted_mount.py` (`V3`, script `CAD/solidcraft/ducted_motor_mount_v3_duct.json`): 51.5 mm inner radius at the rotor (1 mm tip gap), 10 mm inlet lip reaching 61.5 mm radius, 6° flared exit, 41 mm tall, 1 mm wall, 19.2 g solid PLA | Tilt pod duct. The printed `fan_shroud()` (trimmed rim, narrowing exit) did worst in quad-0003 and is retired |
| Motor model | `models/stealth_2207_2450kV.scad`: 27 mm housing, 16 mm M3 pattern with counterbores | Subtracted from the tilt pod motor seat, as the arm does now |
| Battery model | `models/ovonic_1550mAh_4S_lipo.scad`: 74 × 34 × 35 mm with lead | Sizing the battery rail |

The pod is drawn in SolidCraft from `gen_ducted_mount.py`'s duct commands, as the v3 quad mount is, so the duct and its CFD profile keep one source. The motor model stays in OpenSCAD; take its 16 mm M3 pattern and counterbores from `models/stealth_2207_2450kV.scad`.

## Layout

Top to bottom, viewed from the front:

```
 [ pod ]═axle═[bush bush]─servo   servo─[bush bush]═axle═[ pod ]   z = 0, tilt axis
               └──────── boom over the box ────────┘
                              ┌─────────────────────┐
                              │ Navio2 + Pi (box)   │   z ≈ 15–60 mm
                              ├─────────────────────┤
                              │ ESCs, receiver      │
                              ├─────────────────────┤
                              │ battery on a rail   │   z ≈ 65–95 mm
                              └──┬───────────────┬──┘
                               gear             gear   z ≈ 100 mm
```

**Space at the axis is the tight dimension.** The v3 duct's outer radius is 61.5 mm at the lip (top 10 mm), 52.5 mm at the rotor and 54.9 mm at the flared exit, so its inboard wall is at about y = 133 − 61.5 = 71.5 mm at lip height and 78–80.5 mm below it. Each bushing block and servo must fit inboard of that, on the axle line, or below the lip. The 120 mm box reaches y = ±60 mm, which leaves about 11 mm at lip height. With the box below the boom layer, the servos and blocks sit over the box and do not compete with it for width. The `bicopter.json` servo position (y = 100 mm) is inside the shroud and must move to the real servo position once it is drawn.

## Subassemblies

### 1. Tilt pod

- Duct from the v3 profile (Reused parts); motor seat is a 24 mm plate with the `stealth_2207_2450kV_motor()` model subtracted (16 mm M3 pattern). The beam that carries the motor runs along y, so the axle enters along the same line.
- A boss on the inboard duct wall takes the axle; the duct wall alone is 1 mm thick.
- The axle is fixed to the pod with a clamp in the boss plus a flat on the axle.
- The axle sits at the beam height, about 15 mm below the pod's centre of mass. The weight torque is about 0.1 kg·cm. Thrust makes no moment because the axle crosses the motor axis.
- Mechanical stops at ±45° (R3).

### 2. Tilt joint (one per side)

Stack from the servo outward:

```
servo ─ spline ─ aluminium clamping horn ═bolts═ 4 mm clamping flange coupling ─ axle (flat) ─ bushing ─ bushing ─ pod boss
```

| Item | Choice |
|------|--------|
| Axle | 4 mm hardened, ground, chrome-plated linear shaft (h6). Cut with an abrasive wheel; grind flats for the clamps. |
| Bushings | Two flanged sintered-bronze (oilite), 4 mm bore, at least 12 mm apart. Press-fit holes are a parameter until the received bushings are measured. |
| Axial location | Collar on the axle against a bushing flange; small gap between coupling and bushing so the servo carries no end load. |
| Servo to axle | Aluminium clamping horn matched to the servo spline, bolted to a 4 mm clamping (split-hub) flange coupling. Blue threadlocker on clamp screws. |
| Alignment | Servo pocket and both bushing bores in one printed block on a shared axis. If the joint binds, replace the rigid coupling with a bellows or beam coupling, never a jaw coupling with a rubber spider. |
| Load paths | Bushings carry thrust, weight, crash and gyroscopic side loads. The servo only turns the pod. |
| Motor wires | Service loop along the axle with room for ±45° without rubbing. |

### 3. Boom

- Joins the two bushing blocks across the top of the box and bolts to the box's top-panel holes (110 × 110 mm pattern).
- Printed first, sized by the FEM check for torsion (R11). Change to a carbon tube with printed clamps only if the check or the bench test shows twist.

### 4. Body

- The flight-controller box, unchanged, hanging from the boom with the Navio2 nearest the axis (R8).
- Antenna and GPS mounts on the boom layer, clear of the props.

### 5. Battery rail

- Replaces `parts/undermount_battery_part.scad`, which places two battery models as a placeholder; its TODO is a basket slung under the box.
- Rail under the box floor, adjustable fore/aft (pitch trim) and in height (R7), with a strap. Battery removable without tools (R12).

### 6. Landing gear

- Derived last from the pod, body and battery dimensions (R9, R10).
- Mounts on the box or boom, never on the pods.
- Stance wide enough that the craft does not tip sideways on the ground, with legs outside the shrouds' swept volume.

### 7. Later: balloon and load fixtures

- Balloon mount on the boom, about 150 mm above the axis (R13).
- Load hook under the battery rail with adjustable hang.
- Both bolt to existing parts.

## Duct decision

The pods keep the ducted Gemfan D4-5 (4 in, 5 blades) instead of a larger open 2-blade prop. The duct guards the blades from the balloon envelope and people, and the 5-blade rotor's gyroscopic torque stays steady while tilting, where a 2-blade prop's pulses twice per turn. See [Why Ducted](../../wiki/wiki/articles/builds/shroud-simulation.md#why-ducted).

This supersedes quad-0003's suggestion to consider open props. The cost is hover power: in the current fluid model (which matches a published straight duct) the v3 duct saves 5% at equal thrust (a lower bound; the model understates flared exits) but its weight makes the quad need 12% more hover power than open props. Treat duct weight as the design lever and V2 as the measurement that settles it.

## Shared parameters

Defined once as a `bicopter_params()` function added to `params.scad`, next to `ducted_motor_mount_params()` and `flight_controller_box_params()`:

| Parameter | Value |
|-----------|-------|
| `rotor_span` | 266 mm |
| `tilt_max`, `tilt_stop` | 40°, 45° |
| `axle_d` | 4 mm |
| `bushing_od`, `bushing_len`, `bushing_flange_od`, `bushing_flange_t` | Measured from the received bushings |
| `bushing_spacing` | 12 mm minimum |
| Duct profile | 51.5 mm inner, 10 mm lip, 6° flare, 41 mm tall; `V3` in `gen_ducted_mount.py`, not `params.scad` |
| Motor pattern | 16 mm, M3; in `models/stealth_2207_2450kV.scad` |
| `hole_x`, `hole_y`, `case_z` | 110, 110, 45 mm; already in `flight_controller_box_params()` |
| `servo_*` | From the chosen servo's datasheet |
| `battery_*`, `rail_travel` | From the battery; travel set by R7 |
| `gear_z` | Derived |

## Mass budget

| Item | Mass | Basis |
|------|------|-------|
| Flight-controller box (printed) | up to about 140 g | Solid-PLA volume of the square-body floor (50 g), top (18 g) and wall (61 g) rendered, plus four pillars; less with infill. Weigh it. |
| Duct, spokes and motor seat (each) | About 25 g | Solid PLA: v3 duct 19.2 g, duct and spokes 20.9 g (quad-0004), plus seat and boss. The largest lever on hover power; see Duct decision. |
| Motor (each) | About 33 g | XILO Stealth 2207 2450 kV; `bicopter.json` estimate. Weigh it. |
| Prop (each) | 5.5 g | Retailer |
| Axle, bushings, coupling, horn (each side) | About 10 g | Estimate |
| Servo (each) | 15 g | Estimate until chosen |
| Navio2, Pi, ESCs, receiver, GPS, wiring | About 150 g | `bicopter.json` estimates |
| Battery 4S 1550 | About 180 g | Estimate; weigh it |

Each weighed value replaces its estimate in `sim/bicopter/bicopter.json`.

## Verification

| Step | Check | Pass |
|------|-------|------|
| V1 | Weigh the parts on hand; update `bicopter.json`; run `sim/bicopter/check.py` | Thrust-to-weight at least 2; all tests pass |
| V2 | Thrust-stand one motor and prop with the v3 duct, then with an open prop on the same motor: thrust and current over the throttle range; set `max_thrust_N` | Same as V1 with measured thrust; record the duct's power saving at equal thrust against the CFD lower bound (5%) |
| V3 | CAD clearance sweep: render the assembly at −45°, 0°, +45° tilt | No intersections (OpenSCAD `intersection()` of pod with the rest is empty) |
| V4 | Mass properties of the CAD assembly (scaled to weighed masses) into `bicopter.json` | CoM 30–50 mm below the axis |
| V5 | FEM: boom torsion under full differential tilt; pod boss and axle under 8 N thrust and a crash load | Stress within material limits, twist under 1° |
| V6 | SITL: `sim/bicopter/sitl.sh` with the updated parameters | Hover and move errors comparable to the no-balloon run (under 0.1 m) |
| V7 | Bench: tilt joint on the block with the rotor spinning, servo commanded through ±40° | No binding, play not felt by hand, servo not hot |
| V8 | Bench: bifilar pendulum for inertia; update `bicopter.json` | Re-run V6 |
| V9 | Tethered hover | Stable in stock ArduCopter `FRAME_CLASS` 10 |

## Build order

1. Choose the servo (open question 1). Order axle stock, bushings, couplings and horns.
2. V1, V2.
3. `bicopter_params.scad`.
4. Tilt pod and tilt joint block; print one side; V7. This is the riskiest part.
5. Boom; V3, V5.
6. Battery rail; V4, V6.
7. Landing gear; V3 again.
8. Assemble; V8, V9.
9. Later: balloon mount and load hook.

## Open questions

1. **Servo.** Metal-gear, at least 3 kg·cm, 600°/s or faster, low gear play. Its spline sets the horn; its size sets the block.
2. **Bushing dimensions.** Outer diameter, length and flange, measured on receipt.
3. **Printed masses.** Infill and material of the printed box and shrouds.
4. **Thrust.** The simulation's 8 N per rotor for the 2207 with the 4″ five-blade prop in the duct is an estimate; V2 measures it.
5. **Duct weight.** How light can the duct and spokes print while holding the tip gap under thrust? At a 5% saving the duct breaks even on hover power at about 6 g per rotor; V2's measured saving sets the real target.
