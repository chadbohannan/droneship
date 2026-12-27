# Duct Arm

How the arm that carries the motor across the bicopter's duct can lose its drag, and what its shape has to do besides.

## Overview

Each [tilt pod](bicopter-airframe.md) holds its motor on one arm across the jet. Up to airframe/12 the arm was a sharp-edged beam, 7 mm wide and 8 to 11 mm deep. With the motor's seat and the spokes it cost about 0.2 N of the 3 N of thrust in the pod's 3D airflow solve. The arm also carries the thrust, the rotor's torque and the twist from tilting the spinning rotor.

The aim, set on 2026-12-23, is the shape that gives the most net thrust and still carries its loads.

**Chosen shape: 6.5 × 26 mm, streamlined and symmetric, with no tilt and no twist, and a wider root at the wall.** It was designed in `bicopter/tilt-pod/11` and flies, in simulation, on `bicopter/airframe/13`. The three motor wires run inside it in one flat channel, and both pods use the same part. Its depth is a compromise: the 32 mm arm studied first gains a little more thrust, but hangs 6 mm lower ([Shallower, with a Wider Root](#shallower-with-a-wider-root)).

**What it saves.** In 3D the 32 mm arm costs about 0.04 N a pod where the beam cost 0.14 N, some 3 % of a rotor's 3 N in hover. For the 26 mm arm the comparison is by the share of thrust lost to all the parts under the rotor: 0.038, against 0.031 with the 32 mm arm and 0.092 with the beam and the ESC still in the jet.

**What changed on the way.** Each step below corrected the one before it, so the early sections hold estimates that later ones overturn:

| Step | It said | What overturned it |
|---|---|---|
| Hand estimate from section tables | 7 × 26 mm tilted 14° loses 0.006 N | Tunnel measurements: a section this thick separates early in smooth air |
| 2D sections in steady air | Thinner is better, still at 14° | Behind real blades the arm's lift at 14° leans backwards |
| Moving blades, 14° to 0°, and curved | No tilt and no curve is best at both slices, and the arm adds thrust | The whole pod in 3D: the arm loses less than the beam but adds no thrust ([The Air in 3D](#the-air-in-3d)) |
| The 32 mm arm in 3D | It meets the strength limits | Nothing, but the owner found it too deep and angular; 26 mm replaced it |

## Swirl Sets the Angle

The rotor leaves the air turning. For an evenly loaded disk at 3 N and 17,300 rpm, the air meets the arm at an angle that grows towards the hub:

| Distance from the axis, mm | 15 | 20 | 30 | 40 | 50 |
|---|---|---|---|---|---|
| Angle to the axis | 25° | 19° | 13° | 10° | 9° |

At a chord of 26 mm the Reynolds number is about 45,000. Published tables for a thick symmetric section (NACA 0025) at 40,000 give a drag coefficient of 0.026 on the chord head-on, 0.040 at 10° and 0.158 at 14°, where it has stalled. By that table, a streamlined arm set straight would stall over about three quarters of its length. The table is computed, and measurements contradict it in smooth air: see [Separation at This Size](#separation-at-this-size).

- **One tilt is nearly as good as a twist, by hand.** (Later runs with moving blades found no tilt better still: see [Three thinner sections, and real blade wakes](#three-thinner-sections-and-real-blade-wakes).) Set at 14° all along, the arm stays within about 11° of the air almost everywhere. Whether 11° is close enough is not settled.
- **The angle should hold as thrust changes.** With a fixed-pitch propeller, axial speed and swirl grow together. The rotor's true loading along the blade is not known, and moves the angle.
- **Left and right differ.** The rotors turn opposite ways, so a tilted arm needs mirrored prints. An untilted symmetric one does not.

## Separation at This Size

Air that starts smooth along a thick section peels away early at low Reynolds numbers, even head-on. Yarusevych, Kawall and Sullivan measured this on a NACA 0025 in a wind tunnel with less than 0.05 % turbulence:

| Reynolds number | Upper surface separated at 0° / 5° / 10° |
|---|---|
| 57,000 and 100,000 | about 40 / 50 / 60 % of the chord |
| 150,000 | none / none / 10 to 15 % |

The arm, at about 45,000, is below all of these. The extent at 57,000 is the less certain, because the tufts that showed it respond poorly at low speed.

**Disturbing the air helps.** At 57,000, sound at a chosen frequency cut the drag by 38 % at 0°, 15 % at 5° and 6 % at 10°. Sound that also shook the section cut it by 52, 51 and 64 %. The paper gives drag only as ratios, so it cannot check a drag coefficient.

**What the arm meets is not known.** Behind the blades the air is far from smooth: its speed varies by about 6 % rms in the 2D sliding-blade run. That is mostly regular passing of blades and wakes, not fine turbulence, and may not act the same way.

## What Other Studies Say

None of these is a ducted arm at our size. Each covers one part of the question.

### Passing wakes can hold the flow on

- **Turbine blades at 25,000** (Nessler; abstract only read, the full text refuses automated downloads). Bars moving ahead of a row of blades cut the profile loss by 56 % against steady air. Separation that never reattached in steady air shrank to a small bubble, which grew between wakes but never back to its full size. A blade row turns and accelerates the air, so the figure does not carry over.
- **Vanes behind a propeller at about 100,000** (Li and others). Untripped vanes gave 2.6 % of the propeller's thrust; with a trip strip they gave 2.4 %. The authors suggest that the blades' passing wakes already prevented separation, so the strip only added drag.

So the deciding run for the arm is one with moving blades. General turbulence at the inlet is not the same thing.

### Trip strips help only a section that needs them

Lyon, Selig and Broeren tested trips on three airfoils at 100,000 to 300,000. The best cut the drag of a section with large bubbles by 59 % at 200,000. The exact position mattered little if it was ahead of separation, and several strips or zigzags beat one plain strip by nothing clear. No tripped section beat a clean one designed to have small bubbles. The right shape comes first, and a strip is the repair.

### A thin symmetric section stays efficient at this size

The SD8020 is 10 % thick. Measured at 61,000 in the Illinois tunnel, untripped:

| Angle | −0.3° | 2.7° | 4.4° | 5.9° | 7.4° |
|---|---|---|---|---|---|
| Drag coefficient | 0.014 | 0.014 | 0.018 | 0.021 | 0.028 |

That is a small fraction of what the 25 % section shows in our smooth-air run (0.10 head-on at 40,000). Two layers of zigzag strip at a quarter of the chord also much improved its lift at 40,000. No measured drag was found for sections of 12 to 20 % at 40,000 to 60,000, which is the range the arm most needs.

At 26 mm deep, 10 % is only 2.6 mm thick, with about a twentieth of the 7 mm arm's sideways stiffness. A section between the two, thinner than 27 % and deeper than 26 mm, is worth adding to the shortlist.

### Swirl recovery is real but small

Li and others used four vanes behind a six-bladed, 0.41 m propeller in a 29 m/s stream. The 2.6 % is for all four, about 0.65 % each. The stator's 1 % for one arm in the shortlist is therefore on the hopeful side, though the loading and the duct differ.

## Shortlist

> **The streamlined shapes' forces below are too good** (2026-12-23). They come from a computed table or a formula for attached flow. The section solved in 2D gives the figures in the next table.

The 7 × 26 mm section in `sim/section.py`, as force on the whole arm in N, drag positive:

| Air reaching the arm | Tilted 14° | Twisted |
|---|---|---|
| Turbulent from the nose on | 0.012 | 0.013 |
| Disturbed (6 % at the inlet) | 0.003 | 0.014 |
| Calm | 0.051 | 0.034 |

So the slim arm saves about three quarters of the beam's 0.195 N at worst. Drag climbs between 5° and 10° off the air in the turbulent runs, and between 10° and 14° in the disturbed ones. The runs from 10° up and in calm air had not settled, and no blades pass in any of them. The first estimates were:

Estimated on 2026-12-23 for 3 N of thrust, over the 32 mm of arm in fast air. Stiffness is against the beam's deep part.

| Shape | Section, mm | Force along the jet, N | Stiffness along the flow / across / twist | Solid mass, g |
|-------|------|------|------|------|
| Beam as built | 7 × 11 | 0.195 drag | 1 / 1 / 1 | 3.2 |
| 1. Slim, straight (control) | 7 × 26 | 0.037 drag | 6.0 / 1.1 / 1.5 | 5.2 |
| 2. Slim, tilted 14° (first lead, since dropped) | 7 × 26 | 0.006 drag | 6.0 / 1.1 / 1.5 | 5.2 |
| 3. Stator, curved and twisted | 7 × 26 | 0.027 thrust | 6.0 / 1.2 / 1.5 | 5.2 |
| 4. Cut-off tail, tilted | 7 × 16 | about 0.02 drag | 2.1 / 0.9 / 1.2 | 3.9 |

A 9 × 22 mm fairing round the present beam was dropped: it is heavier and drags more than the slim shapes. Most of the gain comes from any attached streamlined shape. The stator's extra is about 1 % of thrust, and its lift and drag coefficients (0.4 and 0.035) are guesses.

### Three thinner sections, and real blade wakes

Solved on 2026-12-23. Force on the whole arm with one 14° tilt, in N, drag positive, from the 2D sections in steady air:

| Section, mm | Thickness over depth | Disturbed air | Calm air |
|---|---|---|---|
| 7 × 26 | 27 % | 0.008 | 0.036 |
| 6 × 30 | 20 % | −0.009 | 0.018 |
| 5 × 35 | 14 % | −0.018 | −0.005 |

The 27 % section separates even head-on in calm air. The 14 % one holds to about 5°.

Then the same slice as the beam's, 40 mm from the axis, behind moving blades of the D4-5's width, with calm air ahead of them. N per metre of arm:

| Section, mm | Along the jet | Of which its own drag | Of which its lift, leaning back |
|---|---|---|---|
| Beam, 7 × 8 | 6.8 | not split | not split |
| 6 × 30 | 1.15 | 0.47 | 0.68 |
| 6.5 × 32 | 1.32 | 0.54 | 0.77 |
| 5 × 35 | 1.09 | 0.36 | 0.73 |

- **The blades' wakes help, but do not hold the flow on to the tail.** At 14° air runs backwards along a quarter to two fifths of each side, towards the tail (last instant of each run, `sim/backflow.py`). Each arm's own drag coefficient (0.041, 0.045 and 0.027 on the chord) is near the disturbed-air figure and well under the calm one for the thicker two.
- **14° is too much tilt at this radius.** The air arrives at about 12°, so the arm lifts the wrong way, and that is more than half of what it costs. A smaller tilt should turn the lift into thrust. Aim the arm a few degrees short of the swirl, not past it.
- **Less tilt turns drag into thrust.** The 6.5 × 32 mm arm at the same slice, N per metre along the jet (minus is thrust):

| Tilt | Total | Its own drag | Its lift |
|---|---|---|---|
| 14° | 1.32 | 0.54 | 0.77 back |
| 9° | 0.22 | 0.60 | 0.38 forward |
| 5° | −0.32 | 1.04 | 1.36 forward |
| 2° | −0.40 | 1.44 | 1.84 forward |
| 0° | −0.48 | 1.81 | 2.29 forward |
| 12°, 22 mm from the axis | −0.53 | 0.78 | 1.31 forward |
| 7°, 22 mm from the axis | −1.01 | 1.24 | 2.25 forward |
| 0°, 22 mm from the axis | −1.31 | 2.57 | 3.88 forward |

  **The flow is partly separated, and more so as the tilt falls.** This page first said, from the pictures alone, that it stays attached. Measured at the wall at the last instant of each run, as the share of the upper side's length with air running backwards:

| Tilt | 14° | 9° | 5° | 2° | 0° |
|---|---|---|---|---|---|
| 40 mm from the axis | 23 % | 37 % | 42 % | 46 % | 55 % |

  At 22 mm it is 31 % at 12°, 54 % at 7° and 47 % at 0°. So the untilted arm wins while partly stalled: its lift still grows, and its own drag has more than tripled since 14°. A curved section was tried next, and did not help (below).

  At 40 mm the gain has almost levelled off below 5°. **No tilt at all is best at both slices**, so the arm needs neither tilt nor twist, and one symmetric shape serves both pods. Averaged over the two slices and 32 mm of arm, that is about 0.03 N of thrust gained, against about 0.22 N lost by the beam. The price is a steady side force of 8.7 N/m at 40 mm and 10.7 N/m at 22 mm. Tilts below 0° were not run.

  The inner blade's angle (40°) was set to give roughly the thrust wanted there and gives 16 % less; it is not measured, and the hub is left out. The split leans on the air's angle 6 mm ahead of the nose, which the arm itself bends by 1° to 2°; the totals do not.
- **Curving the section did not pay.** The nose was turned into the swirl by bowing the middle line 1 or 1.5 mm, with the tail kept straight down the jet. N per metre along the jet, minus being thrust:

| Section | 40 mm from the axis | 22 mm |
|---|---|---|
| Symmetric, 0° | −0.48 | −1.31 |
| Curved 1 mm (turned 6°) | −0.03 | −1.24 |
| Curved 1.5 mm (turned 8.9°) | 0.10 | not run |

  Own drag fell by about a third at 1 mm, but the lift fell more, and about half of the upper side still ran backwards. Keeping the tail straight turns the whole section, which gives up the angle that makes the thrust. A curved section without that turn was not run; it would still need mirrored prints.
- **Do not pick the tilt from steady-air runs.** They warned of stall once the air came more than 5° to 10° off the arm, so the arm was turned into the swirl. Behind the blades the untilted arm meets the air 16° to 22° off and does separate over half of one side, yet its lift goes on growing, and that lift is what makes the thrust. The blades' wakes may be what keeps it from stalling fully, as in the turbine studies above; no run has isolated it.
- **An arm set to dodge the swirl gives up its lift.** Lift acts across the air that arrives. When that air comes from the side, the lift leans forward and pulls the arm upstream. Own drag grows as the tilt falls, but the forward lift grows faster.
- **A 26 mm arm keeps most of the gain.** The same slice at 40 mm, untilted, behind the moving blades:

| N per metre of arm | Beam | 6.5 × 32 mm | 6.5 × 26 mm |
|---|---|---|---|
| Along the jet, minus is thrust | 6.83 | −0.48 | −0.29 |
| Steady side force | not compared | 8.7 | 7.7 |
| Swing of the side force, rms | 2.49 | 0.61 | 0.95 |

  Its side force swings at the blades' passing rate, 1,442 Hz.
- Every one of these runs has its own trial page under tilt-pod/9 in the design library.
- **Split the force before judging a shape.** The total alone looked like separated flow.

## What Else the Shape Must Do

- **Strength is not the difficulty.** Bending stress at the wall by hand is 1 to 3 MPa at 8 N, before stress concentrations; the limit across the layers is 9.5.
- **Vibration is, by hand.** (The 3D model gives lower figures: see [The Arm in 3D](#the-arm-in-3d).) As a cantilever with the motor on its end, the arm bends across the flow at about 100 Hz and along it at 150 Hz as built, or 365 Hz at 26 mm deep. The rotor turns at 288 times a second at 3 N and more slowly under the balloon, so its speed range can cross these. The spokes and the shaft's own flexibility are left out, and change the figures.
- **Mass.** The slim shapes add about 2 g an arm if solid. Channels inside could give that back.
- **Room.** The blades pass 21 mm above the shaft's axis and the duct ends 3 mm below it, so most of a deeper arm hangs below the duct's edge.
- **Not yet counted.** The change from the arm to the 12 mm tilt shaft at the wall.

## Wires Inside the Arm

**As designed (tilt-pod/11):** one flat channel, 2.8 mm wide, takes the three wires one above another. It leaves 0.8 mm of print or more beside it for 2.3 mm wire; wire 2.6 mm over the insulation would leave 0.55 mm. The three separate bores below were the first form of the idea.

The owner decided on 2026-12-23 that the three wires from the ESC to the motor run through the arm. By hand, three bare 2.3 mm wires crossing the jet over the arm's length would drag about 0.1 N, more than any slim arm here.

Three round bores in a row along the chord, near the thickest part, cost almost no stiffness, because they lie on the line the arm bends about. Estimates against the beam's deep part, with bores 0.5 mm over the wire and 1.2 mm between them:

| Section, mm | Bore for 18 AWG (about 2.3 mm over the insulation, assumed) | Thinnest side wall, mm | Stiffness along / across | Mass, g over 32 mm |
|---|---|---|---|---|
| Beam as built, 7 × 11 | none | none | 1 / 1 | 2.7 |
| 6 × 30 | 3 × 2.8 mm | 1.25 | 7.6 / 0.78 | 3.7 |
| 6.5 × 32 | 3 × 2.8 mm | 1.5 | 10.0 / 1.07 | 4.4 |
| 7 × 35 | 3 × 2.8 mm | 1.8 | 14.2 / 1.48 | 5.3 |

So 6.5 × 32 mm replaced 6 × 30 as the lead at the time: the same 20 % proportion, with the beam's sideways stiffness back.

**What the wires must get past:**

- **The wall.** The ESC sits on the bulkhead (owner, 2026-12-23), so the three motor wires cross to the pod with slack to follow the tilt. The channel and the 12 mm shaft want the same place, so the wires leave the wall below the shaft and the stop's tab.
- **The bulkhead's boss.** Its edge is 11.8 mm from the axis, and the top wire has little room to bend clear of it.

**Open:**

- **The slack.** From one end of ±95° of tilt to the other, exits at 11.5 to 19.5 mm below the axis swing about 17, 25 and 33 mm. The nearer the axis, the less slack and rubbing. Only 11.5 mm separates the bulkhead from the duct, and the loop's path through the tilt has not been drawn.
- **Heat.** Wires in ABS lose the air that cools them. Not estimated.

## The Arm in 3D

This section is about the 32 mm arm with three bores. Drawn on 2026-12-24 by `sim/arm_solid.py`, as trials of `bicopter/tilt-pod/9`. The same script checks the pod as built and gives it the figures its own check does.

| | Pod as built | Solid arm | Lightened arm | Limit |
|---|---|---|---|---|
| Printed pod, g | 22.5 | 29.4 | 27.4 | none |
| Whole craft, g | 586.9 | **600.8** | 596.8 | 600 then; 610 since 2026-12-24 |
| Largest stress, MPa | 9.6 | 9.7 | 9.7 | 19.25 |
| Pull across the layers, MPa | 3.0 | 5.0 | 4.7 | 9.5 |
| Tip gap lost at full thrust, mm | 0.26 | 0.28 | 0.28 | 0.5 |
| Lowest natural frequency, Hz | 46 | 49 | 49 | none set |

- **The arm is not what limits the pod's strength.** The highest stress sits where the thin outboard spoke meets the motor's seat, with either arm.
- **Depth does not stiffen the way it rocks.** The lowest mode is the motor moving fore and aft, across the arm's 6.5 mm width. A 32 mm depth raised the up-and-down mode from 55 to 75 Hz and left this one alone.
- **The hand estimate of 100 Hz was too high.** It left out the shaft's bending between bearing and wall, the arm's twist and the duct's mass.
- **The rotor passes every one of these modes.** They lie between 46 and 142 Hz, and it turns 288 times a second in hover. How hard the pod shakes on the way is not known, for the pod as built either.
- **Save weight under the motor and in the tail.** Within about 13 mm of the axis the arm meets no fast air. Cutting it back there and hollowing the tail took 2 g off without a change in stress. For 10 g more craft the arms should save about 0.5 N, or 50 g of thrust, by the 2D runs.
- **The stop's tab sets the bores' height.** It hangs to 9 mm under the axis, so the bores leave the wall at 11.5, 15.5 and 19.5 mm. The walls beside them are still 1.2 mm. They bend up at 60° and end beside the motor.

## The Air in 3D

Solved on 2026-12-24 with `sim/arm_flow.py`: the whole pod, steady, behind a disk that pushes the air down and round, 3 N on the disk (`bicopter/tilt-pod/9`, trial `flow3d-slim-fixed` against the design).

| N on one pod, minus: thrust lost | Beam as built | Lightened slim arm |
|---|---|---|
| Arm, from motor to wall | −0.139 | −0.037 |
| ESC in the jet | −0.088 | on the bulkhead |
| Duct's own lift | 1.108 | 1.079 |
| Rotor and pod together | 3.736 | 3.894 |

- **The slim arm loses less; it does not add thrust.** It saves about 0.10 N where the 2D slices promised 0.25 N. At 40 mm its force along the jet is 0.2 to 0.5 N per metre of loss, where 2D gave 0.5 of gain.
- **Moving the ESC is worth nearly as much as the new arm**, and works with either.
- **The spokes and the motor's seat are now the largest loss under the rotor:** about 0.13 N with either arm. The three spokes take 0.07 N of it and the hub and seat 0.06 N. The spokes are already three print lines thick, so both were left alone.
- **The swirl's strength mattered less than expected.** The first runs had it 15 to 25 % too weak. Correcting it changed neither arm by more than 0.01 N, though a hand estimate had promised the slim arm 0.01 to 0.02 N.
- **The raised nose costs.** Where the nose steps up to the motor's seat, about 25 mm from the axis, its blunt end makes about half of the arm's loss per metre there.
- **What limits these runs.** They are steady, so the beam's vortices are missing and its loss is probably larger: its drag per metre is about 40 % below 2D, which tends to overstate it. The cells at the walls are coarse. The air parts from the duct's wall at the disk and churns over the arm's outer 6 mm.

## Shallower, with a Wider Root

Tried on 2026-12-25 in `bicopter/tilt-pod/11`, after the owner found the 32 mm arm too deep and angular. The arm is now 26 mm deep with a smooth outline, and one flat channel takes the three wires.

| | 32 mm, straight cuts (`tilt-pod/10`) | 26 mm, smooth, wider root |
|---|---|---|
| Hangs below the duct, mm | 29 | 23 |
| Printed pod, g | 27.4 | 26.1 |
| Highest stress in flight, MPa (limit 17) | 9.7 | 9.7 |
| Share of the rotor's thrust taken by the parts under it (limit 0.10) | 0.031 | 0.038 |

- **26 mm is about as shallow as the wires allow.** At 22 mm the channel leaves 0.24 mm of print beside it, against 0.8.
- **Checking flight loads alone hid the arm's weak place.** A sideways push on its low edge pulls the print's layers apart where the arm hangs from the shaft. At 6.5 mm wide that neck stands 16 N.
- **A wider root helps, up to a point.** 4 mm more at the wall stands 29 N; 7 mm more stands 28 N. The old beam, which does not hang as low, stands 66 N.
- **In a knock, stiffer means a harder push.** The craft is stopped in less distance, with the push growing as the square root of the stiffness.
- **The knock's size is a guess.** At 0.45 m/s, with the pod as the only spring, the arm, the old beam and the duct's lip all fail. The owner then chose not to design for collisions at all (2026-12-26): real flights will show it. The wider root stays, as it costs 0.4 g.

## A Deep Arm on One Side Leans the Jet

The owner saw this in `bicopter/tilt-pod/11`'s airflow picture on 2026-12-25. The arm runs from the shaft to the hub only, so it slows the air on the craft's side of the jet and the jet bends that way. The pod is pushed the other way.

| 3 N on each rotor | Thin beam | 26 mm arm |
|---|---|---|
| Lean, one pod alone | 0.05° | 1.5° |
| Jet's middle moved 100 mm down, one pod alone, mm | −0.2 | 3.1 |
| The same with the whole craft, mm | 2.0 | 5.4 |
| Fastest air by the foot of the bulkhead, m/s | 6.3 | 12.7 |
| Total thrust of the craft, N | 7.58 | 7.79 |

- **In level hover it does no harm.** The body's parts feel under 0.01 N, and the two pods' sideways pushes (0.09 N each) cancel. The thrust gain comes from the pod's whole change, not from the lean.
- **One pod alone understates it.** Two jets side by side also draw together, so a jet's path near the body needs the whole craft.
- **The downwash check (K8) assumes a straight jet** and cannot see the lean.
- **Not solved:** tilted pods, unequal thrust, flight near the floor. The far wake had not settled when the solve stopped on its thrust test; the figures here, near the body, had.

## Related Concepts

- [Bicopter Airframe](bicopter-airframe.md) — the craft and its choices
- [Bicopter Frame and Landing Loads](bicopter-frame.md) — strength of the pod and joint
- [CFD Tooling](../cad-tooling/cfd-tooling.md) — shedding, passing blades and their limits
- [Fan Shroud Simulation Investigation](shroud-simulation.md) — the duct round the arm

## Sources

- Passing wakes: Nessler, [thesis, Wright State University, 2010](https://corescholar.libraries.wright.edu/etd_all/983), abstract only — 2026-12-23
- Trip strips: Lyon, Selig and Broeren, [AIAA 97-0511](https://m-selig.web.engr.illinois.edu/pubs/LyonSeligBroeren-1997-AIAA-1997-0511-BLTrips.pdf) — 2026-12-23
- Swirl recovery vanes: Li and others, [AIAA Journal, 2018](https://pure.tudelft.nl/ws/portalfiles/portal/52024444/1.j057113.pdf) — 2026-12-23
- SD8020: Selig and others, [Summary of Low-Speed Airfoil Data, volume 1](https://m-selig.ae.illinois.edu/uiuc_lsat/Low-Speed-Airfoil-Data-V1.pdf), run 252 in appendix B — 2026-12-23
- Measured separation and the effect of sound: Yarusevych, Kawall and Sullivan, [Airfoil performance at low Reynolds numbers, ICAS 2002](https://icas.org/icas_archive/ICAS2002/PAPERS/R68.PDF), text and table 2 — 2026-12-23
- Section tables: Sheldahl and Klimas, [SAND80-2114](https://www.osti.gov/servlets/purl/6548367), 1981, tables 3 to 6 — 2026-12-23. At these Reynolds numbers the values are computed up to the stall, and past it come from measurements at higher ones
- Attached drag of struts: Hoerner's formula from *Fluid-Dynamic Drag*, quoted from memory and not rechecked. It gives 0.008 to 0.011 N for the 26 mm section head-on, against 0.009 N from the table
- `sim/arm.py`, `sim/arm_solid.py`, `sim/arm_flow.py`; store iterations `bicopter/tilt-pod/8` to `/11` and `bicopter/airframe/13` (local database, not in git) — 2026-12-26

<!-- linted: 2026-12-27 -->
