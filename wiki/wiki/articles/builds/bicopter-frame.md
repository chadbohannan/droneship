# Bicopter Frame and Landing Loads

How the bicopter's pods, joints, bulkheads, battery bay and wire feet carry thrust and landings, and where they fail first.

## Overview

The frame is two printed bulkheads joined by a tie tube, with the enclosure and battery bay between them. Each bulkhead carries a tilting pod outside and stands on wire feet. Two loads decide its size: full thrust while tilting, and landing without the balloon.

The owner set the landing case on 2026-12-21: 0.6 m/s down and 0.45 m/s sideways. Figures quoted at 1.0 m/s are from before that. By touchdown speed the first limit passed in airframe/12 is a leg's root at about 0.9 m/s (a hand check), then the enclosure at about 1.1 m/s. In airframe/15 the leg's root is still the highest stress, 12.4 MPa of 17. All figures are calculated, not measured.

## Pod and Joint Strength

**The present parts, in ABS** (`bicopter/tilt-pod/13`, `tilt-joint/10`, 2026-12-27): the pod reaches 9.1 MPa of 17, pulls 3.0 MPa of 9.5 across its layers, and loses 0.26 mm of the 0.5 mm of tip gap allowed. The joint's boss reaches 1.9 MPa.

**The first parts, in PETG.** The axle and joint block below are no longer used, and the pod had the thin beam. The lessons under the table still hold. FEM of the printed PETG parts at 8 N of thrust, with the gyroscopic moment of tilting at 600°/s (store iterations `bicopter/tilt-pod/6` and `tilt-joint/4`, 2026-12-16). The stress limits are half of what UltiMaker's datasheet gives for PETG at break, 38.5 MPa along the layers and 19 MPa across them, as read from a reseller's copy.

| Quantity | Limit | Estimates as they stand | Every load and stiffness estimate at its bad end |
|----------|-------|-------------------------|--------------------------------------------------|
| Tip gap lost, pod | 0.5 mm (a choice: half the gap) | 0.29 mm | 0.50 mm, just over |
| Stress, pod | 19.25 MPa | 9.8 MPa | 12.7 MPa |
| Pull across layers, pod | 9.5 MPa | 3.2 MPa | 4.0 MPa |
| Bending stress, axle | 137 MPa (a choice, for annealed stainless) | 97 MPa | 130 MPa |
| Stress, joint block | 19.25 MPa | 4.5 MPa | Not run |

- **Stiffness sizes the pod, not strength.** The tip gap runs out while the print is at two thirds of its stress limit. Thinner spokes or duct would need stiffness from elsewhere.
- **Compare stress with the strength in its own direction.** The pod's peak is in a spoke that bends along the layers. Judging it by the strength across them would have failed a sound part.
- Not checked: a crash or hard landing, for which the specification gives no load; vibration; creep; motor heat.

## Bulkheads

Designed in store iteration `bicopter/boom/6` (2026-12-16) as open printed trusses with 3 mm members, 15.1 g each. Every variant carries the same loads: full thrust from both pods alike, from one alone, or opposed; and the craft with 250 g set down at 1 m/s on one side's two feet, stopped in 5 mm. That landing load was an assumption, made before the feet existed; gear/5 replaced it with the wire feet's own loads (23 N a foot over about 11 mm of travel) and boom/7 rechecked the bulkheads with them, below. boom/6 was checked in PETG.

| Variant | Mass of one | First mode | Stress, limit 19.25 MPa | Buckling factor, limit 1.5 |
|---------|-------------|------------|-------------------------|----------------------------|
| Truss, 3 mm members, 3 mm thick (chosen) | 15.1 g | 45 Hz | 13.9 MPa | 1.76 |
| Truss, 5 mm members | 17.8 g | 45 Hz | 8.3 MPa | 2.15 |
| Truss, 4 mm members, 2 mm thick | 13.2 g | 40 Hz | 20.6 MPa | 0.58 |
| Ribs on a 0.6 mm skin | 18.6 g | 45 Hz | 9.4 MPa | 1.76 |
| Solid plate, 1.2 mm | 17.0 g | 36 Hz | 18.5 MPa | 2.58, unsuited to a wide plate |
| Solid plate, 2 mm | 24.0 g | 41 Hz | 8.7 MPa | 11.9, unsuited to a wide plate |

- **Put the enclosure's upper screws right under the joint.** With screws at the enclosure's corners the plate between bent like a beam. Moving them inward cut the joint's lean from about 1.4° to 0.9° while taking mass off (explored, not kept as a trial).
- **One rotor idle is the hard case for stiffness.** When both sides pull alike, the tie tube takes the bending and the lean is a fifth as large.
- **Landing sizes the legs, flight sizes the top.** With boom/6's assumed 5 mm stop, the legs would buckle if the feet stopped the craft in under about 4.2 mm. The wire feet give about 11 mm, which retires that concern: boom/7's buckling factor is 3.6.
- **Check slender members for buckling by hand.** Linear FEM showed the 2 mm truss only just over its stress limit, when its legs would have buckled at about half the landing load.
- **A stiffness limit for the frame.** R11 gives none. 30 Hz was chosen as 1.5 times ArduPilot's default 20 Hz gyro filter. boom/6 and boom/7 took the enclosure as rigid and found 45 Hz. With the enclosure's own give (tray/6) it fell to 32 Hz; with the battery floor and fore web also in the model (battery-rail/6) it is 38 Hz. Taking a connected part as rigid overstated the frame's stiffness by about a fifth.

### Bulkheads with the wire feet (boom/7)

**Splayed feet load the bulkheads out of plane.** The stance needs the wire tips about 37 mm outboard of the bulkhead's plane (see [the feet](#landing-gear-spring-wire-feet)). So each foot's floor push, about 23 N, puts about 0.85 N·m into the bulkhead out of its plane, and floor friction while sliding adds more. A flat 3 mm truss is weakest that way. With only the enclosure screws holding it, a leg hangs as a 55 mm cantilever and reaches 181 MPa, ten times ABS's limit. boom/6 never saw this: its landing load was straight up and in the plane, so the out-of-plane bending was invisible.

Two things together fix it, and neither works alone:

- **The battery floor must tie the two bottom rails across**, bolted along them. Without it: 181 MPa.
- **Each leg column must reach up to the enclosure's lower screw**, so the moment travels up the column and not through the truss. A short 11 mm leg with the floor tie still gives 71 MPa, and a 5 mm truss instead of 3 mm only 47.

An 8 × 8 mm column 52 mm tall gives 12.9 MPa (layer pull 7.0) for 19.6 g a bulkhead. It is sensitive: ending 8 mm lower gives 22.8 MPa. The general lesson is that a load applied outside a flat printed part's plane has to be given a stiff path to a hold point. Check where each load's moment goes, not only the size of the force.

## Enclosure and Battery Bay

Designed in store iterations `bicopter/tray/6` and `bicopter/battery-rail/6` (2026-12-17); both in ABS.

**Enclosure.** An open-top printed box between the bulkheads, which are its sides, screwed to it at eight bosses. The Pi with its Navio2 stands on four printed standoffs; the USB end faces forward and the SD card aft, each reached through an opening (R12). Each side has a flat rail, 8 mm wide and 2 mm high, joining the upper bosses to the end walls: the bulkhead's top pulls those bosses sideways, and a narrow 3 × 4 mm rail bent under it, costing about 2 Hz of the pod's first mode. The lower bosses are joined to the end walls, and the floor is 1.5 mm with only a middle opening: at 1 mm, and with bays cut beside the standoffs, the floor bent at its corners where the leg columns lift the bosses on landing (18–27 MPa at the corners of the bays). 16.2 g.

**Lightened within its budget (tray/8, 2026-12-22).** As built for airframe/11 the enclosure printed 16.3 g against its 12 g line (tray/7), but once the bulkheads and battery floor carried the frame it had wide margins (4.6 of 17 MPa, 75 Hz of 30), so what tray/6 had added for stiffness could come out. A 1.0 mm floor, 0.8 mm walls, 4.5 × 2 mm rails and 5.5 mm bosses give 11.8 g at 8.0 MPa and 67 Hz. The 1 mm floor that had bent at its corners did so before the lower bosses were tied to the walls; with them it peaks at 8 MPa. Two lessons: a margin found after the parts around a part are designed is mass that part can give back; and a boss must stay longer than its heat-set insert (5 mm bosses passed every check at 11.7 g but left the insert's hole open through the boss, which no check looks for).

**Battery bay.** The floor is a flat truss solvent-welded (ABS to ABS) along both bulkheads' bottom rails: a lip on each rail, two 5 × 5 mm cross beams under the battery, end bars, and an X across the whole floor. The X makes the floor a diaphragm, which carries the sway of the open aft end forward to an X-braced web at the fore end, and the web carries it up to the bulkheads' mid rail. The aft end is open so the battery slides out once its strap is undone (R12). The position sensor hangs under a plate between the beams. 11.9 g.

**Sliding sideways is its own load case.** A craft sliding outward or inward on landing pushes the two sides' feet apart or together, which a floor that ties the bottom rails answers. Sliding sideways pushes both sides' feet the same way: the rails do not move relative to each other, so a tie does nothing, and only bracing between the bay and the enclosure's level stops the sway. boom/7 held the bottom rail sideways as if it were fixed in space, which hid the case. With half-models at a plane of symmetry, the sideways slide is the antisymmetric half and needs its own run.

### Landing strength

**Marginal or failing (battery-rail/6, airframe/8):**

- The enclosure's pull across its layers in the sideways slide is 9.8 MPa against 9.5. Narrowing the floor's middle opening fixes it (9.2 MPa) but brings the craft to 600.3 g.
- airframe/9's 9.2 MPa for that pull was mesh scatter, not a margin: small changes to the floor moved it between 9.5 and 10.2 MPa in no order (airframe/10). The peak sits at the lower aft screw boss. Bosses of 4.2 mm radius on 4.5 mm bulkhead pads (from 3.5 and 3.8) bring it to 8.0 MPa for 0.8 g. Growing the boss alone moved the failure into the bulkhead (11.7 MPa), as it then overhung the pad.
- **The landing case was relaxed (owner, 2026-12-21; `bicopter/airframe/11`).** It had been 1.0 m/s down with full sliding friction at every foot, the landing controller's own limits, chosen before any flight was simulated. Simulated bursts under the balloon land at 0.35 m/s down and at most 0.14–0.43 m/s sideways (0.57 only with a slow servo and every joint-play estimate at its worst). The case is now 0.6 m/s down and 0.45 m/s sideways, and the controller is held to the same limits. A foot's sideways force is the smaller of what the drift's energy gives on the foot as a spring and what friction allows; the foot's sideways stiffness is an estimate (×0.5–2 its vertical one). The foot force fell from 23 to 15 N, the legs went from 11 to 10 mm (the craft from 596.4 to 591.5 g), and the frame passes at any floor friction up to 0.8 alone. With friction 0.8 and the foot twice as stiff together, the bulkhead's layer pull is 10.6 MPa against 9.5.
- **Superseded by the relaxed case:** floor friction decides the landing strength. Over 0.2–0.8 (design 0.5), the bulkhead's layer pull passes its limit from about 0.53 and the enclosure's from 0.57; at 0.8 they reach 15.6 and 14.4 MPa against 9.5.
- **The joint failures at friction 0.8 no longer matter.** With friction capped by the legs' spring, a sideways fault (0.9 m/s) changed nothing in the welds (F7): the frame's sideways load is set by the friction cap, and its stresses by the landing's push. Faults for those checks must raise the touchdown speed, not the drift.
- **Still open:** with a 1.3 mm mesh instead of 1.5 mm the same design gives 9.2 MPa in the enclosure and 9.7 in the bulkhead, over the 9.5 limit (at airframe/10's 1.0 m/s case; at 0.6 m/s the bulkhead's margin is 3.4 MPa, four times what the finer mesh added, but only 0.8 with the estimates at their worse ends, and the enclosure's 0.4). The peak is at a sharp inside corner, where stress keeps rising as the mesh is refined. It needs a fillet, or a stress read a set distance from the corner, before the landing strength is shown.
- The weld's traction is 8.4 MPa against 9.5, taken as strong as a layer bond: an estimate with no test behind it.
- The gear's hand check of the leg root (G6) gives 37.7 MPa against 17 for the 8 mm leg columns that boom/7 chose. boom/7's FEM of the same legs gives about 15. The hand check holds the whole moment at the root of a free post and adds every moment at its worst; the FEM has the column tied at the screw and the floor. Until the two are reconciled, the legs are not shown to be sound. airframe/9 (2026-12-19) took the conservative answer and widened the columns to 11 × 11 mm, which gives 14.5 MPa by hand. The stress falls with about the cube of the side: 10 mm gives 19.3 and 10.5 mm 16.6. A rectangle saves almost nothing (9 × 13 mm, 117 mm², gives 15.6), because the floor's push acting off the plate's middle bends it about both axes. The cost is about 3 g a leg, 12 g for the craft, which brought the all-up mass to about 595 g against R0's 600.

## Landing Gear: Spring-Wire Feet

From gear/5 (2026-12-16). Each foot is a 90° arc of music wire glued into a blind hole drilled up into a bulkhead leg. The wire leaves the leg straight down and meets the floor level. The vertical hole carries the landing load as bearing on the hole's bottom, so the glue only has to resist twisting and pull-out. The owner chose this over printed or bolted gear; replacing a bent foot is a pull and a re-glue.

**Landing method.** The landing check of the balloon-loss controller caps touchdown at 1 m/s, and 0.5 m/s sideways. Each foot stores its share of the kinetic energy plus the work its weight does over the travel. The arc is solved as a large-deflection elastica. At 10–20 mm of travel on a 50–60 mm radius, the linear spring k = 4EI/(πR³) is off by 15–40% and softens with load, because the arc swings out and the lever grows.

**The level landing is the worst case, not a tilted one.** A craft landing rolled, pitched or on a corner turns as it lands, so its feet stop only an effective mass, 1/(1/m + d²/I). For this craft (0.88 kg with payload) that is 0.38 kg rolled, 0.13 kg pitched and 0.11 kg on a corner. The wide pods give it a large roll inertia. The bulkheads were sized for the full mass on one side's two feet (97 N), which is about twice what any physical case delivers: the level case puts 23 N on each foot, 47 N on a bulkhead.

**Friction decides the wire size.** Sliding sideways at touchdown, floor friction at the tip (μ ≈ 0.5, an estimate: `floor-friction` in `estimates.json`, 0.2–0.8) bends the wire across its plane and twists it at the leg, each by μ·F·R. That adds about 15% to the equivalent stress. Without friction 2.0 mm wire would pass; with it 2.0 mm sets (1.03–1.08 of the allowance) and 2.5 mm at R 60 uses 0.79. The stress scales about as 1/(d·√R) and the force as d²/R^1.5, so a thicker wire lowers the stress but raises the force on the frame. The energy a wire can store per gram is fixed by σ²/(Eρ). Glass-fibre rod stores about nine times more per gram than steel and is non-magnetic, but it cannot be bent into an arc.

**The tips had almost no room, on the craft 266 mm across.** The owner has since excused the feet from the downwash keep-out (2026-12-19) and the span is 222 mm, so this no longer bounds them. R10's 150 mm stance needs the tips at |y| ≥ 75 mm, and the ducts' downwash keep-out starts at |y| = 79.1 mm (133 − 53.9). That leaves a band 2.6 mm wide for a 2.5 mm wire's tip: a swivel of about 1.5° in the hole, or a bending error of that size, puts it out. The keep-out is a cylinder of the duct exit carried 216 mm down. Its y stays put but its slant does not: the tips come closest at about 30° of tilt, which the first sweep (0°, 45° and the stops) stepped over. Since gear/5 the layout check samples every 15° (`tilt_sweep` in `params.py`).

Sample a sweep finely enough to find the worst case between its samples, not only at its ends. Relaxing the stance to 140 mm, or allowing a wire tip at the keep-out's edge, would give a real tolerance.

**Legs.** The leg is a column printed flat, so its length lies in the layers. gear/5's hand estimate, which ignores the plate beside it, asked for 11 × 11 mm. The wire's whole moment at the hole is about 1.5 N·m: the floor push times the tip's reach of about 66 mm, of which 0.85 N·m acts out of the bulkhead's plane. boom/7's FEM of the bulkhead with these loads settled on an 8 × 8 mm column, 52 mm tall ([above](#bulkheads-with-the-wire-feet-boom7)).

| Wire, radius | Wire stress / allowance | Force per foot | Gear mass |
|---|---|---|---|
| 2.0 mm, R 50 | 1.08 (fails) | 20 N | ~10 g |
| 2.0 mm, R 60 | 1.03 (fails) | 16 N | ~12 g |
| 2.2 mm, R 60 | 0.92 | 19 N | ~14 g |
| 2.5 mm, R 60 (chosen) | 0.79 | 23 N | ~16 g |
| 3.0 mm, R 60 | 0.66 | 33 N | ~23 g |

**Tool behaviour.** Two SolidCraft quirks met while modelling the feet, a lost inertia on a thin boolean join and the revolve's direction, are in [SolidCraft vs OpenSCAD](../cad-tooling/openscad-vs-solidcraft.md#known-quirks).

## Related Concepts

- [Bicopter Airframe](bicopter-airframe.md) — the craft's layout, mass and state
- [Bicopter Under Its Balloon](bicopter-balloon-flight.md) — holding position, buoyancy and losing the balloon
- [Bearings for Tilt Joints](../airframes/bearings-for-tilt-joints.md) — the shaft's bearings
- [Lessons from Developing Parts](../cad-tooling/part-development-lessons.md) — checks and faults behind these figures
- [FEM Solvers](../cad-tooling/fem-solvers.md) — the solver used

## Sources

- Strength scripts `CAD/bicopter/tilt-pod/strength.py`, `tilt-joint/strength.py` and `fea.py`; store iterations `bicopter/tilt-pod/6` and `tilt-joint/4` (local database, not in git) — 2026-12-16
- [UltiMaker ABS technical data sheet v5.00](https://www.alloys.com.au/Documents/Ultimaker-ABS-TDS-v5.00.pdf): printed pieces, ASTM D3039; density from the [v3 sheet](https://www.utwente.nl/en/rpl/Data%20sheets/Ultimaker%203/ABS.pdf) — 2026-12-16
- Bending limit of music wire, Sy ≈ 0.78 Sut (Shigley, torsion springs), as applied in a [Purdue ME 354 exam solution, link unreachable when checked on 2026-12-16](https://purdue.edu/freeform/me354/wp-content/uploads/sites/28/2022/07/ME_354___Spring_2021___Exam_3_Solution.pdf); textbook page not rechecked — 2026-12-16
- Music wire, ASTM A228: 1950–2200 MPa at 2.0 mm, from a [preview of the standard, link unreachable when checked on 2026-12-16; range unverified](https://cdn.standards.iteh.ai/samples/96199/a4bab791d99946ecbc1334ff30d89f58/ASTM-A228-A228M-16.pdf) — 2026-12-16
- Store iterations `bicopter/boom/6` (bulkheads), `bicopter/gear/5` (wire feet) and `bicopter/boom/7` (bulkheads with the feet's loads), local database, not in git — 2026-12-16
- Store iterations `bicopter/tray/6` (enclosure), `bicopter/battery-rail/6` (floor and fore web) and `bicopter/airframe/8` (the complete airframe), local database, not in git; scripts `CAD/bicopter/tray/`, `battery-rail/` — 2026-12-17

<!-- linted: 2026-12-27 -->
