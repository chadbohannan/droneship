# Tilt-twin airframe plan

Airframe for a wingless two-rotor craft with each rotor on a servo-driven tilt axis, flown by ArduCopter's bicopter frame (`FRAME_CLASS` 10). The simulation model is `sim/bicopter/`; its findings set the requirements here.

Scope: the no-balloon craft first, because stock ArduCopter flies it in SITL. The balloon mount and load hook are later fixtures and must not change the parts below, so they are built with the balloon craft in mind: clearance and room in the joint for ±90° tilt (R3), and power for a landing after balloon loss (R15, R16).

## Conventions

Body frame FRD, origin at the midpoint of the two tilt axes, as in the simulator (`sim/bicopter/`): x forward, y right, z down. The tilt axes lie on the y axis.

## Design driver: mass

Two 4 in rotors carry the whole craft, so the disk loading is 350–420 N/m² (a 650 g 5 in quad carries about 125 N/m²). Ideal hover power per rotor is P = T^1.5 / √(2ρA), so power grows with mass to the power 1.5. Electrical hover estimates below assume a figure of merit of 0.55, 80% motor and ESC efficiency and 80% of the 22.9 Wh pack used:

| All-up mass | Hover power | Hover current at 14.8 V | Hover time |
|-------------|-------------|-------------------------|------------|
| 565 g (budget below) | About 150 W | About 10 A | About 7 min |
| 680 g (previous plan: square box, boom uncounted) | About 200 W | About 13 A | About 5.5 min |

The balloon later carries most of the weight (see Balloon craft); until then every gram costs hover time, and with the balloon every gram still costs balloon size. Mass is requirement R0.

## Requirements

| # | Requirement | Value | Source |
|---|-------------|-------|--------|
| R0 | All-up mass without balloon | 600 g or less for now; the budget below targets 580 g | Mass budget; hover power ∝ mass^1.5 |
| R1 | Rotor centre span | 266 mm (±133 mm) | Test-bench build; `params.py` |
| R2 | Tilt range, commanded | ±40° without balloon; a software setting | `params.py` `tilt_max` |
| R3 | Tilt range, hardware | First craft: ±60°, the servo's travel. Balloon craft: ±90° with mechanical stops at ±95°, by a gear pair added to the joint; clearance, wiring loop and room for the gears are provided now | With the balloon, sideways force at ±40° is limited to net weight × tan 40°, about 0.58 N at 90% buoyancy (wind hold about 1.6 m/s). Tilting toward ±90° turns spare rotor thrust into sideways force. See Balloon craft |
| R4 | Tilt rate | 300°/s or more under load | SITL sweep in `bicopter/airframe/7`: flights are unchanged from 600 down to 30°/s, and the fastest tilt movement logged was 160°/s, in a 10 m/s gust. 300°/s leaves room for sharper tuning. The servo gives about 500–435°/s at 8.2 V |
| R5 | Servo torque about the tilt axis | 3 kg·cm or more, metal gears, rated speed reached at the servo supply voltage | See Loads and Servo choice |
| R6 | Tilt play at the pod | As small as the servo gears allow | Backlash makes the controller hunt |
| R7 | Centre of mass below tilt axis | 30–50 mm, adjustable | SITL flew well at 39 mm; budget gives 33 mm |
| R8 | IMU position | Near the tilt axis, on soft mounts | Less lever-arm acceleration and vibration |
| R9 | Pod clearance at ±95° | No contact with boom, joint, tray, gear | The v3 duct reaches about 62 mm below the axis (its 61.5 mm lip radius) at ±90°; V3 confirms |
| R10 | Landing gear | Below the lowest part (battery, about 95 mm), clear of R9 | Gear stand-in in `params.py` |
| R11 | Boom | Stiff in torsion and in bending about x | Differential tilt twists it; pod gyroscopic torques bend it |
| R12 | Access | Battery swap, Pi SD card and USB, antenna placement without disassembly | |
| R13 | Compass | Away from battery and motor current | Navio2's onboard compass sits in the current path |
| R14 | Later fixtures | Balloon mount about 150 mm above the axis; load hook below with adjustable hang | `bicopter.json` `balloon.mount_gap_m`, `load.hang_m`. A 0.9 m balloon leaves about 170 mm above each duct inlet |
| R15 | Landing after balloon loss | Rotors alone land the craft, envelope and full payload under control, at the battery reserve voltage. Thrust-to-weight 1.5 is a placeholder | Set by V2 (thrust at reserve voltage) and V11 (balloon-drop SITL). See Balloon craft |
| R16 | Battery reserve | Energy for a powered landing from the highest operating altitude at no-balloon power, held by the low-battery failsafe | About 2.2 Wh (10% of the pack) for 30 m at 1.5 m/s and about 400 W. With the balloon the craft draws about 20 W, so an ordinary failsafe would leave too little |

## Loads

Estimates from `FLIGHT` in `params.py`: rotor inertia 7 × 10⁻⁶ kg·m², hover speed about 1790 rad/s, so rotor angular momentum H is about 0.0125 N·m·s.

| Load | Axis | Size | Carried by |
|------|------|------|-----------|
| Thrust | z | 8 N maximum per rotor | Axle and bearings; no moment about the tilt axis because the axle line crosses the motor axis |
| Gyroscopic torque from tilting (H × tilt rate) | x | 0.13 N·m at 600°/s | Axle, bearings and boom. Not the servo |
| Same, differential tilt for yaw | x, both pods same sign | 0.26 N·m on the body at 600°/s | Boom; the craft sees it as a roll disturbance (modelled in `sim/bicopter/`) |
| Gyroscopic torque from body roll rate | y (tilt axis) | 0.044 N·m (0.45 kg·cm) at 200°/s | Servo |
| Pod weight offset | y | 0.1 kg·cm | Servo |
| Duct moment in edgewise flow | y | Unmeasured; likely the largest servo load in wind | Servo; V7 measures it |
| Crash | any | Unknown | Pod boss and axle (V5); the pod duct is expendable |
| Thrust in powered landing after balloon loss | z | About two-thirds of maximum per rotor, sustained | Axle and bearings; ESCs and power module carry about 27 A total (Electrical) |

R5's 3 kg·cm is a margin over the known servo loads, held until V7 measures the duct moment. A rough estimate of the total on one servo is 1.1 kg·cm in a 5 m/s wind and 1.6 kg·cm at 10 m/s: the two loads above, 0.2 kg·cm to bring the pod to 600°/s in 20 ms, and the duct's momentum drag acting 35–50 mm from the axis.

## Servo choice

Chosen for the bench test: **KST X08 Plus series**, two at 8.2 V ([datasheet](https://cdn.shopify.com/s/files/1/0759/8009/files/KST_X08_20210614.pdf)). No light servo found meets R0, R4, R5 and ±90° travel together, so ±90° waits for the balloon craft.

| Property | Datasheet | Consequence |
|----------|-----------|-------------|
| Mass | 9 g | 12 g under the former budget for the pair |
| Stall torque | 4.8 kg·cm at 7.4 V, 5.3 at 8.4 V; about 5.2 at 8.2 V | Estimated load is 20% of stall at 5 m/s wind and 31% at 10 m/s |
| Continuous load | Up to about 1.3 kg·cm (read from the 7.4 V chart); above that, under 10 s at a time | Steady 10 m/s wind is above it. V7 decides whether that matters |
| Speed | 0.09 s/60° at 8.4 V, 0.12 s/60° at 7.4 V | About 500–435°/s under the estimated load at 8.2 V (interpolated), about 390–330°/s at 7.4 V |
| Travel | ±60° at 1000–2000 µs | Limit to R2's ±40° with `SERVO3_MIN`, `SERVO4_MIN` about 1167 and `_MAX` about 1833 |
| Current | Just under 1 A near stall at 7.4 V (read from the chart) | Two servos draw about 2 A at worst; a 3 A BEC is enough |
| Signal | High 3.3–5 V | The wiki lists the Navio2's outputs as 5 V; measure in V8 |
| Size | Case 23.5 × 8 × 16.8 mm; 27.1 mm along the shaft with the motor; shaft 6.1 mm from the case's end | Stand-in in `params.py` |
| Spline | 15 teeth, 3.9 mm | The clamping horn must be a KST 15T one |

Three versions share these figures and differ in their mounts: the X08H Plus has two side lugs whose screws run across the shaft, the X08 Plus a flange with four screws parallel to the shaft, and the X08N Plus none. The joint screws the servo to the bulkhead's face, which suits the X08 Plus; the X08H Plus needs a bracket.

Speed is settled by the SITL sweep in `bicopter/airframe/7` (R4). The simulated servo has no torque limit, play or delay, so order one and run V7 (play, speed under load, current and temperature) before ordering the second. If V7 shows too little torque, the fallback is the KST X12-508 (20 g, 6.2 kg·cm, 0.07 s/60°), which takes the stand-in mass from 578 g to 600 g, R0's limit.

For ±90° later, a gear pair of 1.6:1 turns ±60° into ±96°. It divides torque by 1.6, to about 3.3 kg·cm at stall, and adds play (R6).

## Parts carried over

| Part | Source | Use |
|------|--------|-----|
| Duct | v3 from `CAD/quad/ducted-motor-mount/gen_ducted_mount.py` (`V3`; `ducted_motor_mount_v3_duct.json`): 51.5 mm inner radius at the rotor (1 mm tip gap), 10 mm inlet lip reaching 61.5 mm radius, 6° flared exit, 41 mm tall, 1 mm wall, 19.2 g solid PLA | Tilt pod duct. The printed `fan_shroud()` is retired |
| Motor model | `CAD/models/stealth_2207_2450kV.scad`: 27 mm housing, 16 mm M3 pattern with counterbores | Dimension reference for the pod motor seat |
| Battery model | `CAD/models/ovonic_1550mAh_4S_lipo.scad`: 74 × 34 × 35 mm with lead | Dimension reference for the battery rail |

Not carried over: the square flight-controller box (`CAD/parts/flight_controller_*`, 120 × 120 × 45 mm, up to 140 g). It was built for a quad with arms at its corners. On the bicopter it would be the heaviest structural part, it leaves 11 mm to the duct lips, and its shape is square where the craft is long in y and narrow in x. It stays in `CAD/` for the quad.

## CAD source

Every part has a folder, `CAD/bicopter/PART/`, named as the part is in the report store (`tool iter new CAD/bicopter/PART`), and every new part is a SolidCraft script in it, as the wiki's [OpenSCAD vs SolidCraft](../../wiki/wiki/articles/cad-tooling/openscad-vs-solidcraft.md) recommends for parts that go through FEM: pod, joint block, boom clamps and tray. Shared numbers live in one Python module, `CAD/bicopter/params.py`, imported by the generators; the duct profile stays `V3` in `gen_ducted_mount.py`. The OpenSCAD motor and battery models are dimension references only. Write scripts with named parameters, not fixed coordinates.

## Layout

Front view:

```
 [ pod ]═axle═[brg brg]─cpl─servo  ESC ═══ boom ═══ ESC  servo─cpl─[brg brg]═axle═[ pod ]  z ≈ 0
                                     GPS stuck to a flat pad on the boom centre
                              ┌──────────────┐
                              │ Navio2 + Pi  │   z ≈ 20–55 mm, soft mounts
                              │ PM, BEC, Rx  │
                              ├──────────────┤
                              │ battery rail │   z ≈ 65–95 mm, adjustable
                              └──┬────────┬──┘
                           skid ─┴────────┴─ skid   z ≈ 100 mm
```

At axle height the v3 duct's inboard wall is at y = 133 − 55 ≈ 78 mm; the lip above it reaches y = 71.5 mm. Each joint (bearing block, coupling, servo) and ESC fits inboard of that. With no box at the axis, everything inboard of ±70 mm is free for the joints, ESCs and the boom clamps.

## Subassemblies

### 1. Tilt pod

- Duct from the v3 profile. Motor seat is a 24 mm plate taking the 2207's 16 mm M3 pattern, on a beam along y, so the axle enters along the same line.
- A boss on the inboard duct wall takes the axle; the duct wall alone is 1 mm thick.
- The axle is fixed to the pod with a clamp in the boss on a flat.
- The axle is at beam height, about 15 mm below the pod's centre of mass.
- Mechanical stops at ±95° (R3), on the joint block, striking the boss. Only the balloon craft's gear pair can reach them.

### 2. Tilt joint (one per side)

Stack from the servo outward:

```
servo ─ spline ─ aluminium clamping horn ═bolts═ beam coupling ─ axle (flat) ─ F684ZZ ─ F684ZZ ─ pod boss
```

| Item | Choice |
|------|--------|
| Axle | 4 mm hardened, ground, chrome-plated linear shaft (h6). Cut with an abrasive wheel; grind flats for the clamps. |
| Bearings | Two F684ZZ flanged ball bearings (4 × 9 × 4 mm, flange 10.3 × 0.6 mm), at least 12 mm apart, pressed into the printed block. Less play than sintered bushings and dimensions known before purchase. |
| Axial location | Collar on the axle against a bearing flange; small gap between coupling and bearing so the servo carries no end load. |
| Servo to axle | Aluminium clamping horn on the servo's 15T spline, bolted to the hub of a 4 mm aluminium beam coupling. The coupling takes the misalignment between the servo's own bearings and the two printed-in bearings; a rigid coupling across three supports would bind. Blue threadlocker on clamp screws. |
| Block | Servo pocket and both bearing bores in one printed block on a shared axis; clamps to the boom; carries the ±95° stops and leaves room for a 1.6:1 gear pair (Servo choice). |
| Load paths | Bearings carry thrust, weight, crash and gyroscopic loads. The servo only turns the pod. |
| Motor wires | Three short phase wires from the boom-mounted ESC, in a service loop around the axle with room for ±95° without rubbing. |

### 3. Boom

- 10 mm OD carbon tube (about 13 g at 300 mm), parallel to the tilt axis a little above it. The joint blocks clamp its ends; the tray hangs from its centre.
- A carbon tube is far stiffer in torsion than a printed boom of the same mass, so R11 needs no FEM pass for the boom itself.
- The ESCs ride on it beside each joint; the battery leads run along it.

### 4. Tray

- Printed, narrow in x, hung from the boom centre by two clamps.
- Top: Raspberry Pi with Navio2 on soft mounts, Navio2 nearest the axis (R8). SD card and USB face an open side (R12).
- Middle: power module, servo BEC, receiver.
- Bottom: battery rail (subassembly 5).

### 5. Battery rail

- Under the tray, adjustable fore/aft (pitch trim) and in height (R7), with a strap. Battery removable without tools (R12).
- Replaces `parts/undermount_battery_part.scad` for this craft.

### 6. Landing gear

- Two skids at z ≈ 100 mm on the tray, below the pods' swept volume (R9), so they may run under the pods for stance.
- Stance at least 120 mm in x and 150 mm in y; the CoM sits about 67 mm above the ground.
- Never mounted on the pods.

### 7. Later: balloon and load fixtures

- Balloon mount on the boom centre, about 150 mm above the axis (R14); shares the boom centre with the GPS pad, so the GPS moves to the balloon mount's top.
- Load hook under the battery rail with adjustable hang.
- Both bolt to existing parts.

## Electrical

```
 4S 1550 ─ XT60 ─ power module ─┬─ 5.3 V ─ Navio2 + Pi
                                ├─ 16 AWG pair along boom ─ cap ─ ESC R ─ 3 phase wires ─ motor R
                                ├─ 16 AWG pair along boom ─ cap ─ ESC L ─ 3 phase wires ─ motor L
                                └─ servo BEC (8.2 V) ─ servo R, servo L power and ground
 Navio2 rail: ESC signals (ch 1, 2), servo signals and ground (ch 3, 4); no BEC on the rail, its + pins unused
 Navio2 serial: external GPS on the boom pad
```

| Item | Choice | Reason |
|------|--------|--------|
| Power module | Navio2's, 60 A current sense, 5.3 V / 2.25 A out | Powers the Pi and Navio2. Peak current is about 2 × 30 A, at the module's limit; hover is about 10.5 A without balloon, about 1.5 A with it, and about 27 A in a powered landing at full payload after balloon loss (R15) |
| ESCs | Two single 35 A BLHeli_32 or AM32 ESCs, PWM protocol | Navio2 outputs analog PWM only. Single ESCs sit beside each joint so only three short phase wires cross the tilt axis and their heat stays out of the tray. The test-bench ESC model is unrecorded; check whether it qualifies |
| ESC capacitor | One low-ESR capacitor (about 470 µF, 35 V) at each ESC | Battery leads are about 150 mm long |
| Wire | 16 AWG battery leads, 18 AWG phase wires, silicone insulation | Flexes in the tilt service loop |
| Servo supply | Dedicated adjustable switching BEC: 4S input (16.8 V full), 3 A continuous or more, about 10 g, set to 8.2 V. See Servo wiring | The servo's maximum is 8.4 V, so 8.2 V leaves room for error; 7.4 V would still meet R4 but with less torque and speed to spare. A separate supply keeps servo current spikes off the Pi |
| Compass | Navio2's onboard compass, the flight controller hung below the battery, away from the servos and ESCs; GPS adhesive-mounted on the boom-top pad | R13. The onboard compass sits about 30 mm from 10–60 A of battery current |
| Receiver | In the tray, antennas out the sides clear of the ducts | |
| First power-up | Through a smoke stopper, props off | |
| Low-battery failsafe | ArduPilot battery failsafe set to keep the R16 reserve | Set from the no-balloon power, not the balloon cruise power |

### Servo wiring

| Servo wire (KST colours) | Connects to |
|--------------------------|-------------|
| Orange, signal | Navio2 signal pin, channel 3 (right) or 4 (left) |
| Red, power | BEC +, never the Navio2 |
| Brown, ground | BEC − and a Navio2 ground pin; the signal needs the shared ground |

The + pins of the Navio2's servo rail are joined and can feed the Navio2 and the Pi, which take 4.8–5.3 V ([Emlid](https://docs.emlid.com/navio2/hardware-setup)); 8.2 V there could destroy both. Take the red pin out of every servo plug that goes into the Navio2.

Before a servo is connected, power the BEC alone from the battery and check its voltage and polarity with a meter. Then, with the servo plugs in the Navio2, check that the rail's + pins do not carry the BEC's voltage.

## Mass budget

| Item | Mass | Basis |
|------|------|-------|
| Pods: duct, spokes, motor seat, boss (2) | 50 g | Solid PLA: v3 duct 19.2 g, duct and spokes 20.9 g (quad-0004), plus seat and boss. The largest lever on hover power; see Duct decision |
| Motors (2) | 66 g | XILO Stealth 2207 2450 kV, 33 g each est. Weigh them |
| Props (2) | 11 g | Gemfan D4-5, 5.5 g each, retailer |
| Tilt joints: axle, 2 bearings, coupling, horn, block (2) | 30 g | Estimate |
| Servos (2) | 18 g | KST X08 Plus series, 9 g each, datasheet. Second one after V7 |
| Boom and clamps | 25 g | 10 mm carbon tube about 13 g |
| Tray with soft mounts | 25 g | Estimate |
| Raspberry Pi 3B and Navio2 | 69 g | Estimate. Weigh them |
| ESCs (2) | 16 g | Estimate |
| Receiver; GPS with pad | 25 g | Estimate |
| Power module, servo BEC, XT60, leads | 35 g | Estimate |
| Battery 4S 1550 | 180 g | Estimate. Weigh it |
| Landing gear | 15 g | Estimate |
| **Total** | **565 g** | R0: 600 g or less for now (580 g target) |

`STANDINS` in `params.py` carries these items at their positions, or the designed part where there is one, and both the layout check and the simulator (through `craft.py`) use them. Each weighed value replaces its estimate there and narrows its range in `estimates.json`.

## Balloon craft

Working target: the balloon carries about 90% of the craft's weight, which keeps the craft negatively buoyant so it returns to the ground (unverified; the best fraction is found later). Estimates with an envelope of 30 g at 0.9 m, growing with surface area:

| Item | Value at 90% buoyancy, no payload |
|------|-----------------------------------|
| Balloon diameter | About 0.99 m |
| Net weight | About 0.69 N |
| Electrical power | About 15–20 W including the Pi; roughly an hour of flight, depending on motor and ESC efficiency at about 20% throttle |
| Unpowered descent | About 1.75 m/s, slowed by balloon drag |
| Wind hold at ±40° tilt | About 1.6 m/s; the reason for R3 |

The 10% margin shrinks with sun on the envelope (about 3.5% more lift per 10 K of gas warming) and vanishes if a payload heavier than 10% of the weight is released in flight; set the fraction against the craft without a releasable payload.

If the balloon fails, the rotors must land everything (R15, R16). With the estimated 8 N per rotor and the 1.5 placeholder:

| Thrust-to-weight after balloon loss | Max payload | Balloon diameter at 90% | Power in powered landing |
|-------------------------------------|-------------|-------------------------|--------------------------|
| 2.0 | About 180 g | 1.09 m | About 260 W |
| 1.5 | About 440 g | 1.20 m | About 400 W |
| 1.3 | About 600 g | 1.26 m | About 500 W |

Each newton of thrust per rotor that V2 does not find costs about 135 g of payload at 1.5. The SITL findings in `sim/bicopter/README.md` show stock ArduCopter cannot station-keep with the balloon; the balloon craft needs a controller that commands horizontal force, and its gains must stay stable when the balloon is lost and net weight rises tenfold.

## Duct decision

The pods keep the ducted Gemfan D4-5 (4 in, 5 blades) instead of a larger open 2-blade prop. The duct guards the blades from the balloon envelope and people, and the 5-blade rotor's gyroscopic torque stays steady while tilting, where a 2-blade prop's pulses twice per turn. See [Why Ducted](../../wiki/wiki/articles/builds/shroud-simulation.md#why-ducted).

This supersedes quad-0003's suggestion to consider open props. The cost is hover power: in the current fluid model (which matches a published straight duct) the v3 duct saves 5% at equal thrust (a lower bound; the model understates flared exits) but its weight makes the quad need 12% more hover power than open props. At a 5% saving the duct breaks even at about 6 g per rotor. Treat duct weight as the design lever and V2 as the measurement that settles it.

## Shared parameters

In `CAD/bicopter/params.py`:

| Parameter | Value |
|-----------|-------|
| `rotor_span` | 266 mm |
| `tilt_max`, `tilt_range`, `tilt_stop` | 40° commanded, 90° hardware, 95° stops |
| `axle_d` | 4 mm |
| `bearing_d`, `bearing_w`, `bearing_flange_d`, `bearing_flange_w` | 9, 4, 10.3, 0.6 mm (F684ZZ) |
| `bearing_spacing` | 12 mm minimum |
| `boom_od` | 10 mm |
| `motor_pattern`, `motor_screw` | 16 mm, M3 (from `CAD/models/stealth_2207_2450kV.scad`) |
| `servo_*`, `coupling_*`, `horn_*` | From the chosen parts' datasheets |
| `battery_*`, `rail_travel` | From the battery; travel set by R7 |
| `gear_z` | Derived from R9 and R10 |
| Duct profile | `V3` in `gen_ducted_mount.py`, imported |

## Verification

| Step | Check | Pass |
|------|-------|------|
| V1 | Weigh the parts on hand; update `params.py` and `estimates.json`; run `craft.py` and `sim/bicopter/check.py` | R0 projected; thrust-to-weight at least 2; all tests pass |
| V2 | Thrust-stand one motor and prop with the v3 duct, then with an open prop on the same motor: thrust and current over the throttle range, on a full pack and at the reserve voltage; set `FLIGHT.max_thrust_N` in `params.py` | Same as V1 with measured thrust; record the duct's power saving at equal thrust against the CFD lower bound (5%); record full-throttle thrust at reserve voltage for R15 |
| V3 | CAD clearance sweep in SolidCraft: assembly at −95°, −45°, 0°, +45°, +95° tilt | Intersection of each pod with the rest has zero volume |
| V4 | Mass properties of the CAD assembly (with weighed masses) into the simulator, which `craft.py` does | CoM 30–50 mm below the axis |
| V5 | FEM: pod boss, axle and joint block under 8 N thrust plus 0.13 N·m gyroscopic torque, and a crash load | Stress within material limits; pod deflection keeps the 1 mm tip gap |
| V6 | SITL: `sim/bicopter/sitl.sh` with the updated parameters | Hover and move errors comparable to the no-balloon run (under 0.1 m) |
| V7 | Bench: one joint on its block with the rotor spinning, servo commanded through ±60°; then at hover throttle with a box fan blowing edgewise across the duct. Log servo current and tilt speed | No binding; play not felt by hand; servo current below a third of its stall current and, with the fan, within its continuous load; R4 met; servo not hot |
| V8 | Bench electrical, props off, through a smoke stopper: power module voltage and current readings, servo BEC voltage and polarity before a servo is connected, no BEC voltage on the Navio2 rail, servo signal level, ESC direction, compass interference (ArduPilot `compassmot`) | Readings match a meter; servo supply 8.2 V and never above 8.4 V; signal high 3.3–5 V; compass interference under 30% at full throttle |
| V9 | Bench: bifilar pendulum for inertia; compare with `craft.json` | Re-run V6 |
| V10 | Tethered hover | Stable in stock ArduCopter `FRAME_CLASS` 10 |
| V11 | Later, balloon craft. SITL: release the balloon partway through a flight, with payload attached and thrust at the reserve voltage from V2. Repeat with heavier payloads | The craft detects the loss, holds attitude and lands. The heaviest payload that passes is the payload rating; R15's ratio follows from it |

## Build order

1. Choose the ESCs (open question 2). Order one servo (X08 Plus, the flange version), axle stock, F684ZZ bearings, beam couplings, horns, carbon tube and servo BEC.
2. V1, V2.
3. `params.py`.
4. Tilt pod and joint block; print one side; V7. This is the riskiest part.
5. Boom clamps and tray; V3, V5.
6. Battery rail; V4, V6.
7. Wiring; V8.
8. Landing gear; V3 again.
9. Assemble; V9, V10.
10. Later: balloon mount and load hook.

## Open questions

1. **Servo.** KST X08 Plus series, fast enough in SITL. Open: its torque, play and temperature in wind (V7), and whether the flange version fits the block (`bicopter/airframe/8`).
2. **ESCs.** Whether the test-bench ESCs are single units that accept PWM; otherwise two 35 A BLHeli_32 or AM32 singles.
3. **Printed masses.** Infill and material of the pods, joint blocks and tray.
4. **Thrust.** The simulation's 8 N per rotor for the 2207 with the 4″ five-blade prop in the duct is an estimate; V2 measures it.
5. **Duct weight.** How light can the duct and spokes print while holding the tip gap under thrust? V2's measured saving sets the target.
6. **Duct moment.** The aerodynamic moment of the duct about the tilt axis in edgewise flow; V7 measures it and confirms R5.
7. **Payload rating and thrust-to-weight after balloon loss.** 1.5 is a placeholder from the common multirotor guidance of 2 or more. Battery sag can cut full-throttle thrust by up to about 30% between a full pack and the reserve voltage, and the bicopter rolls only by differential thrust, so the margin must hold at reserve voltage. V2 and V11 set it.
8. **Buoyancy fraction.** About 90% of the weight carried by the balloon is the working target; the best fraction between flight time and control is found later. Trim the fraction with ballast on the load hook: lift goes as diameter cubed, so 80–95% spans only 0.95–1.02 m.
