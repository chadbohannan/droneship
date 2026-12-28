# Duct Arm

How the arm that carries the motor across the bicopter's duct can lose its drag, and what its shape has to do besides.

## Overview

Each [tilt pod](bicopter-airframe.md) holds its motor on one arm across the jet. Up to airframe/12 the arm was a sharp-edged beam, 7 mm wide and 8 to 11 mm deep. With the motor's seat and the spokes it cost about 0.2 N of the 3 N of thrust in the pod's 3D airflow solve. The arm also carries the thrust, the rotor's torque and the twist from tilting the spinning rotor.

The aim, set on 2026-12-23, is the shape that gives the most net thrust and still carries its loads.

**Chosen shape: 5.4 × 19 mm, streamlined and symmetric, with no tilt and no twist, wholly inside the duct.** It was designed in `bicopter/tilt-pod/12` after the owner asked on 2026-12-27 that no part of the arm go below the duct's rim ([Inside the Duct](#inside-the-duct)). The three motor wires still run inside it, and leave down through the tilt shaft ([since tilt-pod/13](#wires-down-through-the-shaft)), and both pods use the same part. It replaced a 6.5 × 26 mm arm that hung 23 mm below the rim (`bicopter/tilt-pod/11`, on airframe/13).

**What it saves.** The parts under the rotor take 0.028 of its thrust in tilt-pod/13 (0.033 in tilt-pod/12, before the shaft was raised), against 0.038 with the 26 mm arm, 0.031 with the 32 mm arm studied first, and 0.092 with the beam and the ESC still in the jet.

**What changed on the way.** Each step below corrected the one before it, so the early parts of [Duct Arm Studies](duct-arm-studies.md) hold estimates that later ones overturn:

| Step | It said | What overturned it |
|---|---|---|
| Hand estimate from section tables | 7 × 26 mm tilted 14° loses 0.006 N | Tunnel measurements: a section this thick separates early in smooth air |
| 2D sections in steady air | Thinner is better, still at 14° | Behind real blades the arm's lift at 14° leans backwards |
| Moving blades, 14° to 0°, and curved | No tilt and no curve is best at both slices, and the arm adds thrust | The whole pod in 3D: the arm loses less than the beam but adds no thrust ([The Air in 3D](duct-arm-studies.md#the-air-in-3d)) |
| The 32 mm arm in 3D | It meets the strength limits | Nothing, but the owner found it too deep and angular; 26 mm replaced it |
| "26 mm is about as shallow as the wires allow" | An arm hanging below the duct | True only while the wires cross the wall below the shaft. Over the shaft, or down through it, 19 mm is enough |

## What Else the Shape Must Do

- **Strength is not the difficulty.** Bending stress at the wall by hand is 1 to 3 MPa at 8 N, before stress concentrations; the limit across the layers is 9.5.
- **Vibration is, by hand.** (The 3D model gives lower figures: see [The Arm in 3D](duct-arm-studies.md#the-arm-in-3d).) As a cantilever with the motor on its end, the arm bends across the flow at about 100 Hz and along it at 150 Hz as built, or 365 Hz at 26 mm deep. The rotor turns at 288 times a second at 3 N and more slowly under the balloon, so its speed range can cross these. The spokes and the shaft's own flexibility are left out, and change the figures.
- **Mass.** The slim shapes add about 2 g an arm if solid. Channels inside could give that back.
- **Room.** There are 24 mm between the duct's rim and the blades. Any arm deeper than about 19 mm comes within 5 mm of the blades or hangs below the rim.

## Wires Inside the Arm

**In tilt-pod/11** (the present route is [Wires Down Through the Shaft](#wires-down-through-the-shaft)): one flat channel, 2.8 mm wide, takes the three wires one above another. It leaves 0.8 mm of print or more beside it for 2.3 mm wire; wire 2.6 mm over the insulation would leave 0.55 mm.

The owner decided on 2026-12-23 that the three wires from the ESC to the motor run through the arm. By hand, three bare 2.3 mm wires crossing the jet over the arm's length would drag about 0.1 N, more than any slim arm here.

- **Heat, by hand.** Three 18 AWG wires in the slot warm by about 4 °C in hover (8 A) and 23 °C at full thrust (20 A) over the air outside, well short of the 100 °C where ABS softens. The currents are guesses, and the motor's own heat is left out.
- **The first form** was three round bores in a deeper arm: see [Three Bores](duct-arm-studies.md#three-bores-the-first-wire-route).

## Inside the Duct

Designed on 2026-12-27 in `bicopter/tilt-pod/12`. Between the rim and the blades there are 24 mm of height, and the tilt shaft crosses the lower part of it.

Behind moving blades, 40 mm from the axis, N per metre of arm:

| Section, mm | 6.5 × 26, hanging | 5.4 × 19 | 5.4 × 17 | 5.4 × 17, cut-off tail | 6.5 × 15 |
|---|---|---|---|---|---|
| Along the jet, minus is thrust | −0.29 | −0.27 | −0.07 | −0.06 | 1.33 |
| Swing of the side force, rms | 0.95 | 0.84 | 1.37 | 1.06 | 1.72 |

- **Keep the proportion, not the distance from the blades.** The deepest arm wins although its nose is 5 mm under the blades. The blunt one, 9 mm under them, loses its lift: thickness over depth is 28 % for 5.4 × 19 and 43 % for 6.5 × 15.
- **Being close did not cost the blades thrust** in this slice. Noise is not modelled, and is the likely price.
- **Wires went over the shaft, lying flat, then turned upright** (replaced the same day by tilt-pod/13). They cross the wall side by side at 13.5 mm over the axis, 0.55 mm clear of the bulkhead's boss, make a quarter turn within 11 mm, and run one above another down to the motor. The loop outside needs only 6 mm of slack, against 17 to 33 mm for wires leaving below the shaft, because they lie close to the axis and wrap over the boss.
- **A shallow arm bends at its shallowest place.** First drawn, it dropped to the motor's seat beside the motor, just where the wires come out, and the tip gap closed by 0.62 mm (limit 0.5). Running it on to the motor between two cheeks gave 0.44, and a seat thick down to the rim 0.29. Deeper spokes did nothing. Both cures lie in the motor's shadow, where the air is slow.
- **It is lighter,** 23.1 g for the printed pod against 26.1, and as strong: 8.9 MPa against 9.7 (limit 17).
- **What the rim costs.** In 3D with swirling air (steady, 3 N on the disk) the arm loses 0.058 N, against 0.037 for the 32 mm arm and 0.139 for the beam; rotor and pod together give 3.84 N against 3.89 and 3.74. So staying inside the duct costs about 1.5 % of thrust against the deepest arm. The 26 mm arm was not solved with swirl.
- **Less margin on the tip gap.** With every estimate at its worse end at once, 0.66 mm is lost, against 0.44 with the 26 mm arm. The limit is 0.5 and the gap 1.0.
- **The jet leans less:** 0.9° against 1.5°, with one pod alone, and the air at the lower bulkhead slows from 4.3 to 0.6 m/s.

## Wires Down Through the Shaft

Designed on 2026-12-27 in `bicopter/tilt-pod/13`, from the owner's idea: the ESC is below the tilt joint, so the wires should leave downwards and not up over the joint's boss. It became possible when the mechanical tilt stops went ([Bicopter Airframe](bicopter-airframe.md)), because the stop's tab had filled the space.

- **One bend in one plane.** The three wires lie one above another in the arm. Outside the duct's wall they turn down through a flat slot in the shaft, still in that row, so nothing twists. Three 2.3 mm wires in a row need 7.4 mm along the shaft; without the stop, 8 mm is free between the duct and the bearing.
- **The slot does not weaken the pod where it matters.** By hand it was put at 40 % of the shaft's up-down stiffness, which suggested it might rule the idea out. Solved, the highest stress stays on the arm beside the motor, and a plain 12 mm shaft, a 14 mm root and a 16 mm root give the same stress and tip gap. The slot is upright, so most of the shaft's height is left on both sides of it, and it is short.
- **Do not tie the wires at the nearest point.** The ESC's top edge is only 22 mm under the shaft. The exit swings with the shaft's surface and also turns by the tilt angle, so a short wire must make an S within that height, and it kinks near 60°. Led past the ESC's front to a tie 44 mm under the shaft, 57 mm of wire follows ±65° with no bend sharper than 8.8 mm in radius. With 4 mm less it falls to 4.7 mm, and with 9 mm less the wires would have to stretch.
- **Level with the rim.** The shaft first hung 3 mm below the duct, because the tilt axis had been set by the middle of an old 8 mm beam and never looked at again. The owner asked on 2026-12-27 to raise it 3 mm and make it plain. The axis is now 6 mm above the rim, the shaft's underside is level with it, and the arm, seat and spokes all start on the same plane. Stress stays at 9.1 MPa (limit 17) and the tip gap lost at 0.26 mm (limit 0.5).
- **The air does not notice.** Solved again with the shaft raised, one pod gives 3.835 N in swirling air against 3.836 N for tilt-pod/12, for 3 N on the rotor. The pod's parts take 0.028 of the thrust against 0.033 before.
- **Swirl is settled** (owner, 2026-12-27). The solve with swirling air takes about 2.5 hours, has no limit and changed nothing here, so it is no longer a standard step for the pod (`sim/arm_flow.py` remains).
- **The slot is drawn to the wire.** For 2.3 mm wire the wall beside it is 0.88 mm. Wire over about 2.4 mm across takes it under 0.8 mm, so the slot must follow the real wire's size.
- **Shallower spokes are worse.** On the rim, spokes 4 mm deep in place of 5 raised the tip gap lost from 0.26 to 0.44 mm.
- **What the tie is for** (reasoning, not tested). It keeps the flexing in the free loop and away from the solder joints at the ESC, and it fixes the loop's lower end, without which the worked-out slack and bend do not hold.
- **The tie is not drawn yet** (as of airframe/15). Its place, 44 mm under the shaft, is an assumption of the loop's calculation. Still to draw: what holds it on the bulkhead, the wires from there to the ESC's end, and the loop's clearance to the bulkhead, clip and duct through the tilt.
- **Slack is greatest when level.** There the wires bow up to 18 mm fore or aft and can lie against the ESC's clip.
- **How it was worked out:** each wire as a springy rod of fixed length that takes its least bent shape (`CAD/bicopter/tilt-pod/wire.py`). Smooth cubic curves gave bends several times too sharp when level, because they are not the shape a wire settles into. Weight, air, contact between the wires and the set they take in storage are left out.

## A Deep Arm on One Side Leans the Jet

The owner saw this in `bicopter/tilt-pod/11`'s airflow picture on 2026-12-25. The arm runs from the shaft to the hub only, so it slows the air on the craft's side of the jet and the jet bends that way. The pod is pushed the other way.

| 3 N on each rotor | Thin beam | 26 mm arm | 19 mm arm, inside the duct | The same arm, shaft raised 3 mm |
|---|---|---|---|---|
| Lean, one pod alone | 0.05° | 1.5° | 0.9° | not worked out |
| Jet's middle moved 100 mm down, one pod alone, mm | −0.2 | 3.1 | 1.8 | not worked out |
| The same with the whole craft, mm | 2.0 | 5.4 | 3.8 | 4.6 |
| Fastest air by the foot of the bulkhead, m/s | 6.3 | 12.7 | 5.3 | 7.5 |
| Total thrust of the craft, N | 7.58 | 7.79 | 7.84 | 7.86 |

- **In level hover it does no harm.** The body's parts feel under 0.01 N, and the two pods' sideways pushes (0.09 N each with the 26 mm arm, 0.04 N with the 19 mm one) cancel. The thrust gain comes from the pod's whole change, not from the lean.
- **One pod alone understates it.** Two jets side by side also draw together, so a jet's path near the body needs the whole craft.
- **The downwash check (K8) assumes a straight jet** and cannot see the lean.
- **Not solved:** tilted pods, unequal thrust, flight near the floor. The far wake had not settled when the solve stopped on its thrust test; the figures here, near the body, had.

## Related Concepts

- [Duct Arm Studies](duct-arm-studies.md) — the published work, 2D runs and 3D solves behind the shape
- [Bicopter Airframe](bicopter-airframe.md) — the craft and its choices
- [Bicopter Frame and Landing Loads](bicopter-frame.md) — strength of the pod and joint
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — shedding, passing blades and their limits
- [Fan Shroud Simulation Investigation](shroud-simulation.md) — the duct round the arm

## Sources

- `sim/arm.py`, `sim/arm_solid.py`, `sim/arm_flow.py`; store iterations `bicopter/tilt-pod/8` to `/13`, `bicopter/airframe/13` to `/15` (local database, not in git) — 2026-12-27

<!-- linted: 2026-12-27 -->
