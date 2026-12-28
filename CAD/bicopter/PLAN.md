# Bicopter airframe specification

What the airframe must be and do. This is the input to the design process: a person owns it, and agents design to it and challenge it (see `CLAUDE.md`). How the design meets it is in `params.py`, the part folders and the iteration store. Why the choices were made is in the wiki: [Bicopter Airframe](../../wiki/wiki/articles/builds/bicopter-airframe.md) and [Bicopter Design](../../wiki/wiki/articles/airframes/bicopter-design.md). Wiring, bench tests and build order wait in [BUILD.md](BUILD.md) until a candidate airframe is selected.

## Craft

A wingless craft with two ducted rotors side by side, each tilted by its own servo, flown by ArduCopter's bicopter frame (`FRAME_CLASS` 10). A helium balloon carries most of the craft's own weight, about 90% as a working target. Thrust lifts the payload, so the craft stays heavier than air with or without it.

## Mission

- **Normal flight is with the balloon**, carrying some payload. The payload's size is flexible: it is a result to report and trade, not a fixed requirement.
- **The prototype flies indoors in a large hangar**, in draughts below 3 mph (1.3 m/s). Treat the space as unlimited: it restricts neither balloon size nor height.
- **Without the balloon the craft only has to make a controlled emergency landing.** Hover time without it is not a requirement.

## Given

Fixed for this craft. Changing one is the person's decision.

| Item | Choice |
|------|--------|
| Rotors | Two, ducted: Gemfan D4-5 (4 in, 5 blades) in the v3 duct profile |
| Motors | XILO Stealth 2207, 2450 KV |
| Battery | Ovonic 4S 1550 mAh 100C LiPo, 22.94 Wh (owner, 2026-12-23). Listed at 184 g ±20 g, 72 × 37 × 35 mm; the design up to airframe/12 has 167 g, 76 × 38 × 30 mm |
| Flight controller | Raspberry Pi 3B with Navio2. No external GPS; an indoor position source is still to be chosen |
| Tilt | One servo per rotor, KST X08 Plus series at 8.2 V |
| ESCs | Two Lumenier 36 A BLHeli_32, 2–6S (owner, 2026-12-23, if they suit the motor: they do on current and voltage; plain PWM input is not stated by the shop). Listed at 6 g without motor wires, 32 × 19 × 6 mm; the design up to airframe/12 has 8 g, 30 × 10 × 5 mm |
| Structure | Printed ABS and glass fibre; no carbon or metal in the frame. Axles and bearings are steel |

### Decisions to keep

Settled by the owner. Design to them, and do not reopen them unless asked.

- The props stay ducted (Gemfan D4-5). Do not recommend open props as the default.
- The balloon carries about 90% of the craft's own weight, as a working target, not a requirement. Thrust lifts the payload: never size the balloon for it. Without the balloon the craft only has to make a controlled emergency landing; that landing, with payload, sizes thrust and mass.
- The structure is non-conductive: printed ABS parts and a glass-fibre tie tube (ABS replaced PETG on 2026-12-16). Small steel parts such as the axles and wire feet are allowed.
- **Motor wires inside the arm** (2026-12-23): the arm that carries the motor has bores for the three wires from the ESC, so that no wiring lies in the rotor's wash.
- **Nothing of the motor arm below the duct's rim** (2026-12-27): the arm fits between the blades and the rim, with the wires still inside it. The same day the owner extended this to the tilt shaft: nothing of the pod is below the rim, and the pod prints standing on it, lip up.
- **ESCs on the bulkheads** (2026-12-23), not on the pods: the three motor wires cross from bulkhead to pod with enough slack to follow the tilt. They leave the pod down through the tilt shaft, towards the ESC (2026-12-27).

## Requirements

"Checked by" names the criterion in `requirements.json` that every iteration inherits. A dash means that no craft-wide check covers the requirement yet.

| # | Requirement | Value | Basis | Checked by |
|---|-------------|-------|-------|------------|
| R0 | Mass without balloon or payload, before wiring | 610 g or less | Owner, 2026-12-24; it was 600 g with wiring. Set by the emergency landing (R15): each gram saved is about a gram of payload. The check counts the wiring (about 46 g) too, so it is stricter than this: see Requirements in question | `craft-mass` |
| R1 | Rotor centre span | 266 mm | Carried over from the test-bench quad | Set in `params.py` |
| R2 | Tilt range, commanded | ±40° on the rotors alone and below 2 m; all of R3 under the balloon above 2 m | Holding station empty in a draught needs ±60°. In simulation a burst 1–1.5 m up at ±60° gave a few landings too fast sideways; at ±40°, or from 2 m up, none | `craft-station`, `craft-burst` |
| R3 | Tilt range, hardware | ±60°, no mechanical stops | The servo's travel. Relaxed from ±90° on 2026-12-15: outdoor wind no longer applies. Stops at ±65° dropped by the owner on 2026-12-27: the servo ends its travel before them, and the tab spoils the pod's print. The craft up to airframe/14 still has them | Clearance only, by `craft-sweep` and `craft-gap` |
| R4 | Tilt rate under load | 300°/s or more | Simulated flights were unchanged down to 30°/s; the rest is margin | — |
| R5 | Servo torque about the tilt axis | 2 kg·cm or more at stall, 1.1 kg·cm continuous | The estimated load at 5 m/s wind is 1.1 kg·cm, well above indoor draughts. Relaxed from 3 kg·cm on 2026-12-15 | — |
| R6 | Tilt play at the pod | As small as the servo gears allow | Backlash makes the controller hunt. No number yet | — |
| R7 | Centre of mass below the tilt axis, without balloon | 30–50 mm, adjustable | Emergency landing: simulated flight was good at 39 mm | `craft-com` |
| R8 | Flight controller position | Near the tilt axis, on soft mounts | Less lever-arm acceleration and vibration. No number yet | — |
| R9 | Pod clearance over ±65° | No contact with any other part | R3, and 5° past it | `craft-sweep`, `craft-gap` |
| R10 | Landing gear | Lowest part of the craft, clear of the pods; stance at least 120 mm in x and 150 mm in y; not on the pods | Chosen | Clearance only |
| R11 | Frame between the rotors | Stiff in torsion and in bending about x | Differential tilt twists it. No number yet; `boom/6` was held to a first mode of 30 Hz, chosen by the agent | — |
| R12 | Access | Battery swap without tools; SD card and USB without disassembly | Chosen | — |
| R13 | Compass | Clear of battery, motor and servo currents | The onboard compass is the one used. No number yet | Distance is measured, no limit |
| R14 | Later fixtures | Balloon mount about 150 mm above the axis; load hook below, adjustable | Simulated balloon layout | — |
| R15 | Emergency landing after balloon loss | Rotors alone land the craft, envelope and full payload under control, at the battery's reserve voltage, with a thrust-to-weight of 1.5 or more | The mission. In simulation ArduCopter needed 1.2–1.3 from 30 m up, and a dedicated controller landed with less, from 1 m | `craft-burst`, with envelope and up to 250 g, at full voltage; `craft-thrust`, without payload; `craft-flies` |
| R16 | Battery reserve | Energy for that landing from the highest operating altitude | About 2.2 Wh (10% of the pack) from 30 m, at 1.5 m/s and about 400 W. 30 m is an assumed height, as the space sets none | — |
| R17 | Holding position with the balloon | In a steady 1.3 m/s draught, from any side. How closely is not specified | The mission | `craft-station` (0.5 m), `craft-balloon` |
| R18 | Payload | Some; report what R15 allows | The mission; flexible | Reported by `balloon_flights.py` |

### Not specified yet

- **Flight time with the balloon.**
- **Collisions are not designed for** (owner, 2026-12-26): what happens when the craft hits something is left to real flights.
- **Strength:** the hard-landing load to survive. The bulkheads assume 1 m/s onto one side's feet, stopped in 5 mm (97 N).

### Requirements in question

- **R0, what "before wiring" leaves out:** read as the 45.8 g of power module, regulator and leads, it allows about 656 g in flight. Until the owner says so, designs are held to 610 g with the wiring counted.
- **V6, position error of 0.1 m:** asked of flight without the balloon, where only a controlled landing is needed. `craft-station` now checks the normal state, with the balloon.
- **R7, centre of mass:** has no limit fore-aft or sideways. In simulation, landing after a balloon burst 1 m up or lower needs the centre known to about 1 mm. Proposed: within 1 mm of the place given to the controller, in x and y, with payload.
- **R15, thrust-to-weight of 1.5:** simulation supports 1.3, which allows about 115 g more payload at reserve voltage.
- **R17, how closely to hold:** with small sensor errors the controller holds within 0.1 m in draughts from most sides, but 0.12 m from the east with 125 g, and 0.21 m when the rotors are 25% weaker than it was told. The airframe has the force; the rest is control. A number is needed if 0.1 m matters.

### Assumed until chosen

- **Position source for R17.** The external GPS was dropped on 2026-12-15. An optical-flow and range sensor of about 5.5 g with its lead (MicoAir MTF-01 assumed) sits under the battery floor (`position_sensor`). Optical flow with a rangefinder works to about 3 m above the floor; higher flight needs something else, such as beacons or cameras.

`requirements.json` also checks two things that no requirement here asks for: a downwash keep-out below each duct (`craft-wash`) and a 1 mm minimum gap (`craft-gap`).

## Acceptance

The airframe is a candidate to build when it meets every requirement in CAD and simulation, with no stand-in parts left, and a person selects it.

| # | Check | Pass |
|---|-------|------|
| V1 | Thrust-to-weight from the parts' masses and the assumed thrust | 1.5 or more without balloon or payload, at full voltage (`craft-thrust`) |
| V3 | Assembly swept at −65°, −45°, 0°, +45° and +65° | No pod overlaps another part (`craft-sweep`) |
| V4 | Mass properties of the assembly, passed to the simulator by `craft.py` | R0 and R7 met (`craft-mass`, `craft-com`) |
| V5 | FEM of the pod, axle, joint and bulkheads under 8 N thrust with 0.13 N·m gyroscopic torque, and under the landing load | Stress within the material's limit; the 1 mm propeller tip gap is kept |
| V6 | Simulated flight without balloon in stock ArduCopter: hover, 5 m out and back, land | No failures; settled position error 0.1 m or less (`craft-flies`, `craft-holds`) |
| V12 | Simulated flight with the balloon in a 1.3 m/s draught, and landings after a burst from 1, 2 and 10 m, with 0–250 g (`sim/bicopter/balloon_flights.py`) | R15, R17 (`craft-station`, `craft-balloon`, `craft-burst`). Not yet at reserve voltage |

V2 and V7–V11 are in [BUILD.md](BUILD.md). What the results assume, and by how much each guess may be off, is in `estimates.json`.

## Parts

Each part has a folder here, named as it is in the iteration store.

1. **Tilt pod** (`tilt-pod/`): duct, motor seat, ESC and axle. Designed.
2. **Tilt joint** (`tilt-joint/`): bearing block, coupling and servo. Designed.
3. **Frame** (`boom/`): two bulkheads joined by a tie tube. Designed, on the assumption that the enclosure is rigid.
4. **Enclosure** (`tray/`): flight controller, power and receiver. Stand-in.
5. **Battery floor** (`battery-rail/`): battery and bracing webs. Stand-in.
6. **Landing gear** (`gear/`): four steel spring-wire feet in the bulkhead legs. Designed (gear/5); the bulkheads are not yet checked with the wire's loads.
7. **Balloon mount and load hook**: not started.

## Conventions

This document and the simulator use the body frame: origin at the midpoint of the two tilt axes, x forward, y right, z down. The CAD files use the same origin with z up.

### Shared parameters

Every shared number is in `params.py`. Parts are SolidCraft scripts written by Python generators that import it. The duct profile is `V3` in `CAD/quad/ducted-motor-mount/gen_ducted_mount.py`.
