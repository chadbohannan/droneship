# Bicopter Airframe

Why this project's two-rotor tilting craft is laid out as it is: the choices made, what was rejected, and what each rests on.

## Overview

The bicopter reuses the propulsion and electronics of the [test-bench quad](droneship-test-bench.md) in a craft with two ducted rotors, each on a servo-driven tilt axis. It normally flies under a helium balloon with some payload, and the prototype flies indoors, in a hangar large enough not to limit balloon size or height. Without the balloon it only has to make a controlled emergency landing. Both versions fly in simulation: without the balloon on stock ArduCopter, and under it on a [dedicated controller](bicopter-balloon-flight.md#balloon-flight-controller).

Its requirements are in the [airframe specification](../../../../CAD/bicopter/PLAN.md). This page records the reasoning, so that a choice can be questioned without being rediscovered. The airframe exists only in CAD and simulation; masses, thrust and servo loads are estimates.

## Current State

The newest complete craft is `bicopter/airframe/15` (2026-12-27). All 55 criteria pass at the design figures and every fault is caught. Its [motor arms](duct-arm.md) and tilt shafts end level with the ducts' rims, the motor wires leave down through the shafts, and it has no tilt stops. It has an ESC on each bulkhead and the owner's Ovonic battery, as airframe/13 had.

| Quantity | Value | Limit | Notes |
|----------|-------|-------|-------|
| Mass | 601.0 g | ≤ 610 g | 628 g with the estimates as independent errors; 661 g with every estimate heavy |
| Thrust over weight | 2.71 | ≥ 1.5 | No payload; 1.77 with the estimates worse; full thrust is an estimate |
| Tip gap lost at full thrust | 0.26 mm | ≤ 0.5 mm | 0.65 mm with every estimate at its worse end, of a 1.0 mm gap; no single one breaks the limit |
| Highest stress | 12.4 MPa | ≤ 17 MPa | A leg's root in the landing case (G6) |
| Worst layer pull, landing | 6.5 MPa | ≤ 9.5 MPa | Enclosure; 7.7 with the estimates worse, and 8.4 in the bulkhead |
| Settled hold, no balloon | 0.038 m | ≤ 0.1 m | Furthest off position, simulated |
| Holding under the balloon | 0.23 m | ≤ 0.5 m | In a 1.3 m/s draught; 0.42 with the estimates worse |
| Push of the jet on the pod's parts | 0.028 | ≤ 0.10 | Share of the disk's thrust, from tilt-pod/13 |

Two margins are thin: the mass, and the feet's stance sideways (150.5 mm against 150). Not checked: the airflow with tilted pods or near the floor, the motor wires' weight, rubbing and life as they flex, noise from the blades passing 4.9 mm over the arms, vibration, and heat in the battery leads and ESCs.

### How it got here

- **Result of airframe/11:** every criterion passes and every fault is caught. The bulkhead's layer pull is 6.0 MPa (F11), and the ranges, each estimate at its worse end, give at most 8.6. The frame first fails at about 1.7 m/s down (F3, F7, F9, F11 together). Mass (591.5 g; 644.9 g all heavy, 612 g as independent errors) is now the only result the estimates overturn.
- **Result of airframe/12 (2026-12-23):** the craft rebuilt from six part iterations (tilt-joint/9, tray/8, boom/9, gear/7, battery-rail/8, tilt-pod/8). All 53 criteria pass and all 53 faults are caught. Mass 586.9 g, 4.6 g lighter, mostly the tray; still overturned by the wiring estimate alone (600 g at 59 g), 640 g all heavy, 608 g as independent errors. By touchdown speed the first limit passed is a leg's root, at about 0.9 m/s down (G6, by hand), then the enclosure at about 1.1 (F8, F9), not 1.7: about 1.5 times the 0.6 m/s landing case. The jet's push on everything under the disk, solved over the full domain (the pod is not symmetric about the plane the half domain assumed), is 0.092 of the disk's thrust against 0.10: beam, seat and spokes 0.20 N (72 %), ESC 0.07 N (24 %), motor 0.01 N, at 3 N. The pod's beam reaches from the duct to the motor; vortex shedding from it was studied in tilt-pod/9 ([CFD Tooling](../cad-tooling/cfd-tooling.md)).
- **Result of airframe/13 (2026-12-26):** three part iterations under it: tilt-pod/11 (slim arm), boom/10 (ESC clips) and battery-rail/9 (Ovonic battery). The mass limit was raised to 610 g by the owner. Moving the ESCs inboard and making the pods and battery heavier did not need a new flight tune.
- **Result of airframe/14 (2026-12-27):** one part iteration under it, tilt-pod/12. The owner asked that nothing of the motor arm go below the duct's rim. The craft lost 6 g and flies the same on the same tune. In the airflow of the whole craft, now with the ESCs and battery in it, the fastest air by the foot of the bulkhead fell from 12.7 to 5.3 m/s.
- **Result of airframe/15 (2026-12-27):** three part iterations under it: tilt-pod/13, tilt-joint/10 and boom/11. The motor wires go down through the tilt shafts, the stops are gone, and the shafts were raised 3 mm so that the pods stand on their rims. With the stop's tab gone the pods come no nearer than 7.1 mm to the rest of the craft, against 4.2. Thrust in the whole craft's airflow is unchanged (7.86 N against 7.84); the fastest air by the foot of the bulkhead is 7.5 m/s against 5.3.

## Choices

| Choice | Reason | Rejected |
|--------|--------|----------|
| Ducted 4 in, 5-blade rotors | Guards the blades from people and the balloon envelope; steady gyroscopic torque while tilting. See [Why Ducted](shroud-simulation.md#why-ducted) | Larger open 2-blade props, which need less hover power |
| 0.8 mm duct wall | Duct weight costs hover power. A 1 mm wall brought the craft of the time to 601.8 g, over its 600 g limit | 1 mm wall |
| Non-conductive frame: printed ABS bulkheads and a glass-fibre tie tube | Keeps the compass clear. It was also chosen for the GPS's sky view, which no longer matters | Carbon boom with clamps and a hung tray |
| Bulkheads, with enclosure and battery between them | A connected structure that carries the joints directly | Separate tray hung from the boom |
| New narrow enclosure | The craft is long across and narrow fore-aft | The quad's 120 × 120 × 45 mm box: up to 140 g, and 11 mm from the duct lips |
| ESC in a clip on each bulkhead, below the joint (owner, 2026-12-23; since airframe/13) | Out of the jet, and off the tilting mass | On the pod against the outboard spoke, as up to airframe/12: further from the compass and with short phase wires, but in the jet |
| Tilt shaft at the motor arm's height, printed as one piece with it | The arm carries straight on into the shaft | Shaft at the duct's mid-height, where it would end under the blades |

## Mass

The first craft with every part designed weighed 599.8 g against a limit of 600 g (store iteration `bicopter/airframe/8`, 2026-12-17). It had been 592 g in boom/7, when the enclosure and battery bay were still stand-ins budgeted at 19 g together. Designed for their real loads they weigh 28 g (enclosure 16.2 g, floor and web 11.9 g), so the stand-in budget was about 50% low, like the joints' first budget. The battery (180 g), pods (157 g for two) and Raspberry Pi with Navio2 (69 g) make up two-thirds of it. The original budget was 565 g with a target of 580 g; 600 g was allowed while the layout settled. The first budgets were off in both directions: the two joints came out at 50 g against 30 g, and the printed pods at 46 g against 50 g.

**Bought parts, listed one by one (`bicopter/airframe/10`, 2026-12-21).** Guessed masses were replaced by named parts. The craft came out at 596.4 g, almost as before, because the errors cancelled: the battery and sensor were guessed too heavy, the wiring much too light.

| Part | Was | Now | Basis |
|------|-----|-----|-------|
| Battery | 180 g | 167 g | Tattu R-Line V4 4S 1550 mAh; retailers agree on 167 g, most with ±10 g |
| Position sensor | 8 g | 5.5 g | MicoAir MTF-01, optical flow and range to 8 m: 4.5 g listed (one shop says 8), 1 g of lead. ArduPilot supports it. Needs more than 60 lux |
| Wiring | 35 g | 45.8 g | Navio2 power module 26 g (one owner's weighing), ESC leads 10.8, servo regulator 4 (estimated), small leads and solder 5 (estimated) |
| ESC capacitors | Left out | 5.4 g for two | Listings of 470 µF 35 V parts, 2.0 and 2.7 g |

- **ESC leads are 18 AWG, not 16.** 16 AWG weighs 21 g/m against 15, which adds 4.3 g over four 0.18 m leads and brings the craft to 599.9 g before the boss fix below.
- **The largest savings left are bought parts.** A 17 g power module saves 9 g, and a 1300 mAh pack (150 g) saves 17 g but cuts the energy from 22.9 to about 19 Wh.
- **The 600 g limit of the time did not hold over the estimates.** All at their heavy ends the craft is 650 g; as independent errors, 617 g.
- **The lesson:** a lump called "wiring" hides its largest item. List it before spending effort on grams of printed structure.

### The owner's battery and ESCs (2026-12-23)

The owner chose the Ovonic battery and, if they suit the motor, a pair of Lumenier ESCs already in hand. A HAKRC 35 A ESC, also photographed, belongs to the old quad. Both are in the CAD since 2026-12-26. The battery bay takes the Ovonic pack unchanged (`bicopter/battery-rail/9`). Each ESC sits in a printed clip on its bulkhead's outer face, just below the joint, at the owner's request (`bicopter/boom/10`).

**Why the clip is shaped as it is.** The bulkhead prints flat, so a snap finger standing out from it would bend across the print's layers, its weak direction. The clip's bar runs along the plate and bends within the layers instead. Its stress while snapping on, 1.5 E t d / L² for a bar of thickness t and length L lifted by d, grows with its thickness: 2.0 mm gave 19 MPa against 17, 1.6 mm gives 15.2.

| Part | Listed | airframe/12 has | Effect |
|------|--------|--------------------|--------|
| Ovonic 4S 1550 mAh 100C | 184 g (±20 g), 72 × 37 × 35 mm | 167 g, 76 × 38 × 30 mm | +17 g, and about 5 mm taller |
| Lumenier 36 A BLHeli_32, 2–6S, two | 6 g without motor wires, 32 × 19 × 6 mm | 8 g, 30 × 10 × 5 mm | −4 g for two, and 9 mm wider |

- **Mass:** with these parts and the slim-arm pods airframe/13 weighed 609.3 g (airframe/15: 601.0 g). The owner raised the limit to 610 g; the battery's listed tolerance alone is ±20 g, so it is not safely met.
- **Current:** the Lumenier is rated 36 A continuous, 50 A in bursts. A rotor at the assumed full thrust of 8 N needs about 160 W of ideal power, so about 22 A from 14.8 V if half of the electrical power becomes useful; at 10 N, the top of the range, about 31 A. No thrust test of this motor with this prop was found.
- **Signal:** the Navio2 drives the ESCs with PWM. The shop names Oneshot125, Oneshot42, Multishot and DShot, not plain PWM. The general BLHeli_32 manual covers 1–2 ms PWM, so it very likely works, but the shop also says that current stock has custom, locked firmware. Whether this pair has it is unknown.
- **Locked settings:** with that firmware the motor's direction is changed by swapping two motor wires, and ArduPilot's `MOT_PWM_MIN` and `MOT_PWM_MAX` are fitted to the ESC, not the other way round.
- **Place:** at 19 mm wide it did not fit the old slot against the outboard spoke, a further reason for the bulkhead. Its cooling there has not been checked.

Sources, read 2026-12-23: [Ovonic](https://us.ovonicshop.com/products/ovonic-100c-14-8v-1550mah-4s1p-xt60-lipo-battery) (search extract), [Lumenier](https://www.lumenier.com/products/lumenier-36a-blheli-32-32bit-2-6s-w-telemetry), [BLHeli_32 manual](https://git.bertfpv.com/englebert/BLHeli/raw/branch/master/BLHeli_32%20ARM/BLHeli_32%20manual%20ARM%20Rev32.x.pdf) (search extract; link unreachable, 2026-12-27).

## Tilt Servo

The KST X08 Plus series at 8.2 V was chosen. No light servo found met the mass limit, speed, torque and ±90° travel together, and ±90° was later dropped as unnecessary indoors.

| Property | Datasheet | Consequence |
|----------|-----------|-------------|
| Mass | 9 g | 12 g under the former budget for the pair |
| Stall torque | 4.8 kg·cm at 7.4 V, 5.3 at 8.4 V | Estimated load is 20% of stall in 5 m/s wind (1.1 kg·cm) and 31% at 10 m/s (1.6 kg·cm) |
| Continuous load | About 1.3 kg·cm (read from the 7.4 V chart) | Steady 10 m/s wind exceeds it |
| Speed | 0.09 s/60° at 8.4 V, 0.12 s/60° at 7.4 V | About 500–435°/s under load at 8.2 V; 390–330°/s at 7.4 V |
| Travel | ±60° at 1000–2000 µs | Enough for the ±60° needed empty under the balloon. The stops at ±65° were dropped on 2026-12-27; airframe/14 is the last craft with them; airframe/15 flies the same without |
| Current | Just under 1 A near stall | A 3 A regulator feeds both |
| Size | Case 23.5 × 8 × 16.8 mm; shaft 6.1 mm from the end; 15-tooth, 3.9 mm spline | The servo's horn sits on this spline and is screwed to the end of the pod's shaft |

Three versions differ in their mounts: the X08H Plus has side lugs with screws across the shaft, the X08 Plus a flange with screws parallel to it, and the X08N Plus none. The flange suits a bulkhead mount. The fallback with more torque is the KST X12-508 (20 g, 6.2 kg·cm, 0.07 s/60°), which would add about 22 g for the pair.

The duct's moment in edgewise wind is included only as a rough estimate and is probably the largest servo load. It is the main uncertainty in this choice.

**Free play and dead band: large with perfect sensors, modest with the modelled ones.** The craft yaws by tilting the two pods opposite ways, so an angle the servo cannot hold precisely becomes yaw. With ideal sensors (one hold, 125 g, 1.3 m/s draught from the east; 2026-12-18, a smoke test) the effect is large:

| Joint | Hold error, m | Yaw turned, ° | Checks failed |
|-------|---------------|---------------|---------------|
| Ideal | 0.007 | 0.8 | none |
| 0.5° free play | 0.017 | 8 | none |
| 1° free play | 0.034 | 17 | overshoot |
| 2° free play | 0.107 | 33 | hold, overshoot, yaw |
| 2° dead band | 0.121 | 34 | hold, overshoot, yaw |

The balloon check flies with the modelled sensor errors instead, and they already make the craft wander: with an ideal joint the twelve holds drift up to 26° in yaw and 0.2 m in position. In tilt-joint/6's trials, 1° of free play (the high end of the servo's estimate) raised yaw drift in some holds (3° to 18° in one with weak rotors) but left the worst of all twelve unchanged. So the joint's play matters less than the sensors for now, and more once they improve; do not size a joint to the ideal-sensor tolerance above. The servo's backlash is not published; a servo maker gives metal gears within 0.2° and counts 0.5° as worn.

**A shorter reach: move the servo inboard, not the bearings apart (tilt-joint/7 trials, 2026-12-19).** This and the next paragraph are about the block, axle and coupling that airframe/9 replaced. The 19 mm coupling was most of the 33.4 mm reach. Moving the servo, coupling and bearings 10 mm inboard, so the coupling sits inside the body, cuts the reach to 23.4 mm (R1 266 → 246) with the same 12 parts. Two fits had to follow: the coupling's axle clamp then lies in the block's plate, so its driver window is cut through the plate, and the coupling runs under the bulkhead's tube socket, so the bulkhead's clearance cut runs inboard along it (a bulkhead change). Every joint and craft check then passes except the downwash keep-out, which only the wire feet enter (60 mm³ each at ±30°). The two servo motors meet at the centreline at about 10.9 mm inboard, which bounds this route.

Shortening the reach does not lower the bearing loads: the outer seat carries the rotor's moment about the inner one, and most of that arm is the pod's own 58.6 mm from boss to rotor axis, so the load stays about 60 N whatever the reach. Plain bushings 20 mm apart (9 parts, 12 steps) still leave a 0.77° dead band and about 2.4 MPa on ABS.

**A simpler joint: count before simplifying (tilt-joint/6, 2026-12-18).** The joint looked complex, and the drive (coupling, axle, two bearings, collar) drew the eye, but counting showed fasteners were 12 of its 18 parts and 16 of its 22 assembly steps. Holding the servo by two screws across a diagonal and the block by four M2.5 thread-forming screws driven from inside the bulkhead into its plate (no nuts) cut it to 12 parts and 16 steps with every check kept. A thread-forming screw in the block's 4.5 mm plate holds about 190 N by a hand model (half the engaged ABS sheared across the layers, at 19 MPa / √3) against 23 N of tension at full thrust, a factor of 8.6. Replacing the drive's coupling by the servo's horn would have added parts (horn, screws, a hub), not removed them.

Plain bushings in the printed block were the other simplification. The pod's thrust acts 74 mm out from bearings 12 mm apart, so the seats carry about 52 and 60 N; dry ABS on steel (friction about 0.35) at the 2 mm axle radius makes 0.08 N·m, 15 % of the servo's stall torque, and a position servo answers friction with a dead band, about 1.2° if it reaches stall 4° off its target. Ball bearings make 0.01°. In the flights with modelled sensors the bushings cost about 0.04 m of worst hold error, and ABS at nearly 4 MPa bearing pressure would wear and creep; the bearings stayed. The airframe/9 trial of the pod's printed arm as a 12 mm shaft in a greased boss (1.34° modelled dead band) diverged in 4 of 15 simulated flights where the axle flew 12 of 12 cleanly; dead band scales with μ·r, so a large shaft needs a far slipperier bushing ([Bearings for Tilt Joints](../airframes/bearings-for-tilt-joints.md)). airframe/9's design, chosen by the owner on 2026-12-19, keeps the printed shaft but runs it in two 6701 ball bearings pressed into a boss printed with the bulkhead. The block, the steel axle and the coupling are gone.

The reach is 11.5 mm and the rotor span 222 mm, unchanged up to airframe/15. In airframe/9 every criterion passed: a 0.03° dead band, rotor power while holding of about 122 W (the axle's 119 W), the pod's first mode 84 Hz (the axle's 43 Hz), and 1.9 MPa in the boss. The pod's sweep then had under 0.5 mm of margin: at 11.0 mm it hit the joint. (Since the stop's tab went, in airframe/15, the nearest approach is 7.1 mm.) Three margins were thin, each overturned by one estimate at its range's end: mass (595 g against 600), floor friction at 0.8 in landings, and the stock flight tuning at a 0.08 s rotor time constant or a 300 °/s servo.

## Duct Weight

In the current flow model the v3 duct saves 5% of power at equal thrust, a lower bound, but its weight made the quad need 12% more hover power than open props. At a 5% saving the duct breaks even at about 6 g per rotor; the 0.8 mm duct weighs 15.8 g. Duct weight is therefore the lever to work on, not its shape.

## Rotor Span

R1's 266 mm came from the test-bench quad, not from the bicopter, and the owner dropped it as a requirement on 2026-12-27: the span follows from the design. In December 2026 the owner chose to shorten the **reach**: the distance from the bulkhead's outer face to the duct's inner edge. It was about 30 mm and has been 11.5 mm since airframe/9, which puts the rotor centres 222 mm apart. The body stayed as it was; the span fell by twice the cut. The rest of this section is the reasoning on the way there.

A shorter reach also costs control authority in proportion: about 9 % of roll and yaw moment for 12 mm off each side. Yaw drift was already 26° against a 30° limit (airframe/9).

R10's sideways stance meets the downwash first. The feet's tips must be at y ≥ 75 (a 150 mm stance), while the downwash's edge is at `rotor_span/2 − 53.9`. Bringing each duct in by more than about 4 mm puts the feet in the downwash at ±30° tilt. The owner ruled on 2026-12-19 that the round-wire feet's drag there is negligible, so this overlap does not bound the reach; whatever else enters the jet at tilt still does.

A first attempt (airframe/9) misread span as the body's width and moved the bulkheads in with the ducts. That showed the Pi (56 mm wide, 2 mm from the enclosure's side rails) would limit any narrower body, but it is not the question asked. In `params.py` the body is now placed from `wall_y`, and the span follows from the reach.

## Airflow Round the Craft

A 3D simulation of the half craft in hover (pods level, 3 N on each disk, 2.9 million cells; `sim/results/craft3d_266`, December 2026) gave these results. It is of an early craft, 266 mm across, with the thin beam and the ESCs on the pods; for the present one see [Duct Arm](duct-arm.md#a-deep-arm-on-one-side-leans-the-jet). They come from the actuator-disk model, which underpredicts a flared duct's thrust, so read them as comparisons, not absolute values.

- **The body takes no measurable force from the downwash with the pods level.** The joints, bulkheads, enclosure, bay and feet each carry under 0.5 mN, against 7.6 N of thrust. The jets fall clear of the body, as the downwash keep-out check assumed. A shorter reach therefore changes hover thrust only once a jet reaches the body. Tilt and the feet are where to look.
- **The pod's own parts cost more than the body.** Each installed duct gives 0.80 N against 0.95 N for the bare duct at the same disk thrust: about 0.15 N, or 4 % of a rotor's thrust. That is the motor, beam, spokes and ESC in the jet. It is a net loss of duct thrust, so it is smaller than the 0.28 N the jet pushes down on those parts in the pod's own solve (tilt-pod/8, 9 % of the disk's thrust). Disk power is 59 W against 54 W (+10 %), partly because the motor's hub blocks the disk's centre.

Every report of the whole craft shows two slices of this solve, made by a project check (`sim/bicopter/flow.py`). The first, for airframe/11 (2.8 million cells, `sim/results/craftflow_032fb935d66e`), shows the same thing: with the pods level both jets fall clear of the body and its feet. Drawing a slice of a snappyHexMesh solve: a gap in the cells is not a part. A part has no cells, but gaps also appear where cell sizes change and where the plane lies on cell faces. Draw the parts from the solver's own wall faces cut by the plane, and leave a gap grey only inside a closed outline of them.

Plotting the cell values alone fills colour across thin walls and blanks open air as if it were a part (airframe/11's first two drawings). Key a kept solve on what decides it (surfaces, config, settings, a solve version), not on the Python's source: an edit that only changed the drawing started an identical two-hour solve.

The 3D model was first checked against the axisymmetric one on the bare v3 duct (`sim/results/duct3d_v3`). It agreed within 0.7 % on power and 2.9 % on duct thrust, and its momentum balance closed to 0.1 %.

## PETG or ABS

Compared on 2026-12-16 from UltiMaker's data sheets, which test printed pieces flat, on edge and upright. **The owner chose ABS for every printed part on 2026-12-16.** Parts designed before then were checked in PETG; the ones in the present craft are checked in ABS.

| Property | PETG | ABS |
|----------|------|-----|
| Density | 1.27 g/cm³ | 1.10 g/cm³ (UltiMaker v3 sheet; generic ABS is often 1.04) |
| Stiffness, flat / upright | 1939 / 1711 MPa | 1962 / 1699 MPa |
| Strength at break, along / across the layers | 38.5 / 19 MPa | 33.9 / 19.0 MPa |
| Softens | Glass transition about 77 °C (distributor's figure) | About 100 °C (typical, not from this sheet) |

- **Stiffness and strength across the layers are the same within the data,** so the stiffness and gap results carry over. Only the limit for stress along the layers falls, from 19.25 to 17 MPa.
- **ABS would save about 13 g:** the printed parts are 99 g of PETG (two ducts and pods, two joint blocks, two bulkheads). Generic ABS at 1.04 g/cm³ would save about 18 g.
- **Every printed part as designed then was within the lower ABS limit:** pod 9.8, joint 4.4, bulkhead 13.9 MPa. The present parts are checked in ABS.
- **ABS also stands the motor's heat better.** PETG's softening point is near what a motor seat can reach; it has not been estimated.
- **The figures come from UltiMaker's printers.** Strength across the layers depends on the printer, and ABS needs an enclosure against draughts to reach it.

## Printability

Measured on 2026-12-18 with `report/printable.py` on airframe/8's parts, each in the pose its notes give, on an assumed 220 × 220 × 250 mm bed (the printer is not yet named). Overhang is area facing down more steeply than 45° from the vertical, above the first layer.

The pod and joint block of this table are no longer in the craft; the present pod is below.

| Part | Footprint, mm | Overhang, mm² (largest patch) | Thinnest wall, mm | What needs support |
|------|---------------|-------------------------------|-------------------|--------------------|
| Pod, on its axis | 123 × 123 × 47 | ~2,900 (~1,900) | 0.79 (the 0.8 duct) | The duct's flared lip, all round; the other way up the beam and boss hang instead |
| Bulkhead, flat | 124 × 90 × 17 | ~3,200 (~2,700) | 2.4 | It stands only on its two bosses: the truss and joint plate float above the bed |
| Joint block, nose down | 40 × 28 × 41 | ~750 (~630) | 1.5 | Flat ceilings inside |
| Tray, floor down | 90 × 76 × 34 | ~1,600 (~630) | 1.0 | The rails along the top of the side walls |
| Bay floor | 86 × 76 × 7 | ~1,700 (~430) | 1.0 | Ribs or rails off the bed side |
| Bay web, on its face | 76 × 44 × 1.5 | 0 | 1.5 | None |

All fit the bed with room to spare (the largest uses 56 % of its width) and each is one solid. Support costs material, print time and a rough face, and the bulkhead's and tray's would sit under load paths. The cheaper fix is in the design: make the bulkhead's truss and plate flush with one face so that it lies flat on it, chamfer the tray's rails to 45°, and shape the pod's lip so that it prints from its own wall. Not measured: whether small holes and slots resolve, bridge lengths, and warping, which in ABS matters most for the large flat bulkhead and tray floor.

**The pod with the slim arm (tilt-pod/11, 2026-12-26).** Measured with `CAD/bicopter/tilt-pod/printing.py`, which also sums the support as columns 15 % solid (a rough rule, not a slicer's figure).

- **The pod stands on the duct's rim, lip up** (owner, 2026-12-27). Since `bicopter/tilt-pod/13` the arm, seat, spokes and shaft all start on that plane. Support is about 17 g, nearly all a ring under the lip's outside; the inlet's inner surface stays clean. Lip down would take 6 g, but on the inlet lip, the shaft and the seat. For the pod of airframe/13 the figures were 29 g and 6 g.
- Area is the wrong thing to judge by. What matters is which faces the support touches: the underside of the tilt shaft, the motor's seat and the inlet lip.
- The shaft's underside is a rough face, and a slip fit in the 6701 bearing leaves only 0.015 mm all round. The owner settled it on 2026-12-26: the bearings are glued to the printed shaft. The inner ring does not turn on the shaft, so a bond suits it, fills the roughness, and also stops the fretting and holds the bearing along the shaft. No separate shaft or sleeve is needed.
- **The stop's tab was hard to print, and is gone** (owner, 2026-12-27; removed in `bicopter/tilt-pod/13` and `tilt-joint/10`). Its tip reached 3.4 mm along the shaft with a 0.4 mm gap to it, beside the bearing's seat. Support could not be put in or taken out there, so it would probably have drooped or fused. The printing check looks at overhang, support and wall thickness, not at narrow gaps, and passed it. The servo's 60° of travel ends before the stop at 65°, so nothing in normal flight used it. Nothing printed now limits the tilt if a horn slips, so the motor wires are sized to follow 65°. The space it freed is where [the wires now go down](duct-arm.md#wires-down-through-the-shaft).

## Open Questions

1. Which indoor position source meets the [sensor needs](bicopter-balloon-flight.md#what-the-position-sensor-must-do)? Next step: test errors of position, speed, attitude, turn rate and delay one at a time, to find which does the damage.
2. How is a slow leak noticed? A burst is covered by [Losing the Balloon](bicopter-balloon-flight.md#losing-the-balloon). The thrust needed to hold height rises as gas is lost, which could serve.
3. How light can the duct and spokes be while the 1 mm tip gap holds under thrust? The present pod loses 0.26 mm of the 0.5 allowed, and 0.65 with every estimate at its worse end, so there is nothing to give until the loads and stiffness are better known.
4. What is the duct's moment in edgewise flow? The flow model is axisymmetric and cannot give it.
5. What full thrust does the motor give? 8 N per rotor is a guess, with a range of 6–10 N.
6. How much flight time does lifting the payload by thrust cost?
7. Do the owner's Lumenier ESCs accept the Navio2's plain PWM? See [The owner's battery and ESCs](#the-owners-battery-and-escs-2026-12-23).
8. What replaces GPS indoors above about 3 m? Not needed for this airframe: the owner set about 3 m as its flying height on 2026-12-27, within the assumed MTF-01's reach (see [Mass](#mass)).
9. Can the payload hang on a line? See [Payload on a Line](bicopter-balloon-flight.md#suggested-next-payload-on-a-line).

## Related Concepts

- [Duct Arm](duct-arm.md) — the pod's motor arm: its shape, drag and wires, with the evidence in [Duct Arm Studies](duct-arm-studies.md)
- [Bicopter Under Its Balloon](bicopter-balloon-flight.md) — holding position, buoyancy and losing the balloon
- [Bicopter Frame and Landing Loads](bicopter-frame.md) — strength of the pods, bulkheads, bay and feet
- [Bicopter Design](../airframes/bicopter-design.md) — the sizing relations behind these choices
- [Droneship Test-Bench Build](droneship-test-bench.md) — source of the propulsion and electronics
- [Fan Shroud Simulation Investigation](shroud-simulation.md) — duct analysis
- [Design Iteration Store](../cad-tooling/design-iteration-store.md) — how the parts are developed
- [Navio2](../flight-controller-hardware/navio2/navio2.md) — flight controller
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — OpenFOAM, and vortex shedding from the pod's beam

## Sources

- Part masses, read 2026-12-21: battery from [Progressive RC](https://www.progressiverc.com/products/tattu-r-line-v4-4s-1550mah-130c) and [Rotor Riot](https://rotorriot.com/products/r-line-4s-1550mah-130c-battery-xt60) (search extracts); sensor from [its maker's shop](https://www.tindie.com/products/adz1122/optical-flow-lidar-sensor-mtf-01-with-px4inav); power module and Navio2 weighed by [an owner on the Emlid forum](https://community.emlid.com/t/full-navio-weight-with-accessories/1665); Raspberry Pi 3B 42 g from [Pololu](https://www.pololu.com/product/2759/specs); silicone wire from [Letronic](https://letronic.de/de/produkte/kabel/pdf/773/silicone-ul-3132-awg-16-awg-24.pdf); capacitors from [element14](https://my.element14.com/rubycon/35zlk470m10x20/cap-470-f-35v-20/dp/1831292)
- Simulated flights: `sim/bicopter/mission.py` with `mission.json` (82 flights) — 2026-12-15
- [KST X08 datasheet](https://cdn.shopify.com/s/files/1/0759/8009/files/KST_X08_20210614.pdf) — figures as recorded in the design notes, 2026-12-15
- Strength scripts `CAD/bicopter/tilt-pod/strength.py`, `tilt-joint/strength.py` and `fea.py`; store iterations `bicopter/tilt-pod/6` and `tilt-joint/4` (local database, not in git) — 2026-12-16
- [UltiMaker ABS technical data sheet v5.00](https://www.alloys.com.au/Documents/Ultimaker-ABS-TDS-v5.00.pdf): printed pieces, ASTM D3039; density from the [v3 sheet](https://www.utwente.nl/en/rpl/Data%20sheets/Ultimaker%203/ABS.pdf) — 2026-12-16
- PETG glass transition 77.4 °C, from a [distributor's listing](https://www.knowde.com:443/stores/ultimaker/products/ultimaker-petg) of UltiMaker PETG, unverified — 2026-12-16
- Bending limit of music wire, Sy ≈ 0.78 Sut (Shigley, torsion springs), as applied in a [Purdue ME 354 exam solution, link unreachable when checked on 2026-12-16](https://purdue.edu/freeform/me354/wp-content/uploads/sites/28/2022/07/ME_354___Spring_2021___Exam_3_Solution.pdf); textbook page not rechecked — 2026-12-16
- Music wire, ASTM A228: 1950–2200 MPa at 2.0 mm, from a [preview of the standard, link unreachable when checked on 2026-12-16; range unverified](https://cdn.standards.iteh.ai/samples/96199/a4bab791d99946ecbc1334ff30d89f58/ASTM-A228-A228M-16.pdf) — 2026-12-16
- UltiMaker PETG datasheet, strength at break, from a search summary of [a reseller's copy](https://matterhackers.com/r/kD1Ehx); not checked against the official file — 2026-12-16
- Project design notes, `CAD/bicopter/PLAN.md` before it became a specification (git commit `cbbb934`) — 2026-12-15
- Owner's statement of the mission: balloon flight indoors, emergency landing without it — 2026-12-15
- Calculated with the simulator's self-check, `sim/bicopter/check.py`, with a 1.01 m balloon and no payload, and from thrust and weight — 2026-12-15
- Craft files `CAD/bicopter/params.py`, `estimates.json` and `craft.json` — 2026-12-16
- Store iterations `bicopter/boom/6` (bulkheads), `bicopter/gear/5` (wire feet) and `bicopter/boom/7` (bulkheads with the feet's loads), local database, not in git — 2026-12-16
- Store iterations `bicopter/airframe/15`, `tilt-pod/13`, `tilt-joint/10`, `boom/11`, `airframe/14`, `airframe/13`, `tilt-pod/12`, `tilt-pod/11`, `boom/10` and `battery-rail/9`, local database, not in git — 2026-12-27
- Store iterations `bicopter/tray/6` (enclosure), `bicopter/battery-rail/6` (floor and fore web) and `bicopter/airframe/8` (the complete airframe), local database, not in git; scripts `CAD/bicopter/tray/`, `battery-rail/` — 2026-12-17

<!-- linted: 2026-12-27 -->
