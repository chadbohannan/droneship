# Bicopter Airframe

Why this project's two-rotor tilting craft is laid out as it is: the choices made, what was rejected, and what each rests on.

## Overview

The bicopter reuses the propulsion and electronics of the [test-bench quad](droneship-test-bench.md) in a craft with two ducted rotors, each on a servo-driven tilt axis. It normally flies under a helium balloon with some payload, and the prototype flies indoors, in a hangar large enough not to limit balloon size or height. Without the balloon it only has to make a controlled emergency landing. Work so far has been on the craft without its balloon, because stock ArduCopter already flies that version in simulation.

Its requirements are in the [airframe specification](../../../../CAD/bicopter/PLAN.md). This page records the reasoning, so that a choice can be questioned without being rediscovered. The airframe exists only in CAD and simulation; masses, thrust and servo loads are estimates.

## Mass

The layout weighs 594 g against a limit of 600 g (2026-12-16). The battery (180 g), pods (157 g for two) and Raspberry Pi with Navio2 (69 g) make up two-thirds of it. The original budget was 565 g with a target of 580 g; 600 g was allowed while the layout settled. The first budgets were off in both directions: the two joints came out at 50 g against 30 g, and the printed pods at 46 g against 50 g.

## Sizing Case: Emergency Landing

With the balloon the rotors idle: hover needs about 18% throttle. Thrust and mass are set by the landing after balloon loss, when the rotors must carry the craft, the envelope and the payload, possibly on a nearly empty battery. Every gram saved in the craft is about a gram of payload.

Payload that the 594 g craft can land, with the 38 g envelope of a balloon that carries 90% of the craft:

| Full thrust per rotor | Battery | At thrust-to-weight 1.5 | At 1.3 |
|-----------------------|---------|-------------------------|--------|
| 8 N (working value) | Full | About 455 g | About 620 g |
| 8 N | Reserve, 30% less thrust | About 130 g | About 245 g |
| 6 N (low end of the estimate) | Reserve | None: about 60 g too heavy | About 25 g |

The balloon's size does not limit payload, since the hangar has room for a larger one; the emergency landing does. So some payload is realistic at the working thrust, and almost none at the low end of the thrust estimate.

### Simulated Balloon Loss

These flights had the balloon sized for craft and payload together, so the envelope aboard was slightly heavier than it would be now.

On 2026-12-15 the balloon was burst 30 m up in simulation, with the envelope left aboard, and landing was commanded 3 s later. The flights used ArduCopter with half the default yaw gain, at 8, 5.6 and 4.2 N per rotor, in calm air and in a 1.3 m/s draught from ahead and from the side.

| Thrust-to-weight | Landed | Height lost in the first 3 s, calm | Same, in a draught |
|------------------|--------|------------------------------------|--------------------|
| 1.5 and above | 30 of 30 | Up to 2.3 m | Up to 5.6 m |
| About 1.3 | 18 of 18 | Up to 3.2 m | Up to 10.3 m |
| About 1.2 | 12 of 12 | Up to 4.9 m | Up to 12.3 m |
| 1.1–1.2 | 13 of 18; all failures in a headwind | Up to 7.2 m | Up to 14.8 m |

- **Thrust-to-weight of 1.3 is enough to land** in these conditions, which supports about 240 g of payload at the working thrust on a nearly empty battery. 1.5 is cautious.
- **Height matters as much as thrust.** A loss close to the ground in a draught would end in an impact. Reacting sooner than 3 s was not tested with the working gains.
- **The draught flights tipped 27–64°** just after the loss, because the controller had built up corrections against the balloon.
- **Not modelled:** the envelope's drag or its falling into the rotors, tipping over on touchdown, and voltage falling during the landing. Nothing aboard detected the loss; the script commanded the landing. A later controller does, see [Losing the Balloon](#losing-the-balloon).

## Holding Position Indoors

Indoor draughts are below 1.3 m/s (3 mph). With payload the craft holds against them at ±40° of tilt, because thrust lifts all of the payload and can then push harder sideways. Empty it needs ±60°: at ±40° the simulated craft is blown away (an earlier estimate here, that ±40° would do up to 1.4–1.5 m/s, was wrong for the balloon sized to the craft alone). The hardware tilt range was relaxed from ±90° to ±60° on 2026-12-15, which removes the need for a gear pair and lets the stops and clearances shrink. The servo torque requirement fell from 3 to 2 kg·cm for the same reason.

The craft also needs a way to know its position. GPS is unreliable indoors, so holding position needs another source, such as [optical flow](../flight-controller-software/ardupilot/optical-flow.md) with a rangefinder. That works only to about 3 m above the floor, so higher flight in a hangar needs another source, such as beacons or cameras. The external GPS was dropped from the specification on 2026-12-15. With its pedestal it weighs 19.5 g in the layout, part of which the new sensor will use. The frame's non-metallic material was chosen partly for the GPS; the compass is the remaining reason.

The larger obstacle is control. In earlier simulated flights stock ArduCopter hovered with a 0.9 m balloon but could not station-keep: moves overshot by about 3 m. On 2026-12-15 the present craft was flown at 90% buoyancy with 125 g of payload. It climbed 28 m too high even in calm air. In a 1.3 m/s draught it climbed 35–41 m too high and ended 37 m off target with the wind ahead and 82 m with it from the side. A [dedicated controller](#balloon-flight-controller) has since held position in an idealised simulation. See [Adding a Balloon](../airframes/bicopter-design.md#adding-a-balloon).

## Balloon Flight Controller

`sim/bicopter/balloon_control.py`, built on 2026-12-15, flies the craft on the physics model without ArduPilot. Each flight climbs to 10 m, hovers, makes three moves and lands. The nine cases include payload, thrust and buoyancy that differ from what the controller is told.

Results of the version of 2026-12-16, over the nine cases, with the balloon sized for the craft alone:

| Condition | Flights that pass | Position |
|-----------|-------------------|----------|
| Still air, ideal sensors | 9 of 9 | Within 4 cm |
| Still air, small sensor errors (2 cm, 2 cm/s, 0.2°, 0.2°/s, 50 ms) | 54 of 54 | Within 9 cm |
| Still air, large sensor errors (5 cm, 5 cm/s, 0.5°, 0.5°/s, 100 ms) | 3 of 18; tips stay under 10° | Within 12 cm |
| 0.8 m/s draught, ±60° tilt, ideal sensors | 9 of 9 | Within 8 cm |
| 1.3 m/s draught, ±60° tilt, ideal sensors | 8 of 9; one overshoots by 0.57 m | Within 4 cm |
| 1.3 m/s draught, ±60° tilt, small sensor errors | 15 of 18; three overshoot by up to 0.58 m | Within 6 cm |
| 1.3 m/s draught, ±40° tilt, ideal sensors | 7 of 9 | Empty craft drifts 17 m; with payload within 3 cm |

- **Accuracy depends on which side the draught comes from.** The draught rows above are from one side. At ±60° with small sensor errors, 15 of 18 flights pass from that side, 13 and 7 of 18 from two others. The misses are small: the worst steady error is 0.12 m with 125 g, and 0.21 m when the rotors are also 25% weaker than the controller is told. It is an offset of the controller, not a lack of force. The craft-wide check therefore holds from all four sides and allows 0.5 m, a limit chosen by the agent, as the requirement names none.
- **±60° of tilt is needed only to fly empty in a 1.3 m/s draught.** With 100 g or more of payload, ±40° is enough, because the payload's weight gives the rotors more to push with.
- **Correct the push for pitch.** The draught leans the craft, which turns part of its thrust against it. Leaving that out gave a steady error that grew with net weight: 0.2 m empty and 0.8 m with 250 g.
- **Near the target the controller keeps its heading** until the craft is about to drift more than 7 cm. In the version of 2026-12-15, 17 of 45 flights with small sensor errors passed with this rule and none without.

### What the Position Sensor Must Do

Each error was varied with the others small, 18 flights each, in still air. These flights had the balloon sized for craft and payload together, before the pitch correction; the present version passes more. The limits are 10 cm of position and 30° of turning.

| Error | Good enough | Not good enough |
|-------|-------------|-----------------|
| Position, wandering over about 5 s | 2 cm rms; 15 of 18 pass at 3 cm | 4 cm: 5 of 18 |
| Speed, noise at 100 Hz | 2 cm/s rms; 15 of 18 pass at 5 cm/s | 10 cm/s: 11 of 18 |
| Delay, if the controller is told it | 0.3 s, the most tried | — |
| Delay, if not told | Told 0.1 s when it is 0.05 s: 18 of 18 | Told none: 14 of 18, tips to 18° |

Attitude noise up to 0.5° and turn-rate noise up to 0.5°/s made no difference. Steady biases, dropouts, jumps and slow update rates were not tried, and optical flow in particular drifts without limit. A looser position limit would accept a poorer sensor.


### Buoyancy

On 2026-12-16 the owner decided that the balloon carries only the craft, and thrust lifts the payload. Until then the balloon was sized for craft and payload together. The new rule makes the balloon the same size for every payload (about 1.0 m at 90%), and the craft cannot float away when it drops its payload. The cost is thrust, and so flight time, for the payload's weight; that has not been worked out.

Simulated with ideal sensors and ±60° tilt, at payloads of 0, 60, 125, 250 and 440 g:

| Buoyancy, share of the craft | Still air | 1.3 m/s draught |
|------------------------------|-----------|-----------------|
| 80% | All pass | All pass |
| 90% | All pass | All pass |
| 95% | Empty turns too much; 440 g sways, 0.4 m off | Empty drifts 15 m; all others pass |
| 97% | Same | Empty drifts 78 m; all others pass |

Flying empty sets the upper limit, so 90% is a sound target. With fixed throttle and no controller, the craft stayed upright in every case.

### Losing the Balloon

`sim/bicopter/balloon_loss.py`, built on 2026-12-16, notices a burst from the accelerometer and changes to a landing controller. Neither is told of the burst, nor what thrust the rotors really give. Limits: touchdown at 1 m/s or less, sideways speed 0.5 m/s, lean 15° on landing and 45° at any time. These were set before tuning and are the agent's choice.

Each row covers 12 combinations of thrust (4.2–10 N per rotor, told 8) and payload (0–440 g), at thrust-to-weight 1.3–3.2, and six moments: hovering, moving, turning, climbing, sinking. Bursts were at 10, 1 and 0.5 m:

| Condition | Landings that pass | Fastest touchdown |
|-----------|--------------------|-------------------|
| Still air, ideal sensors | 216 of 216 | 0.3 m/s |
| 1.3 m/s draught from the east, small sensor errors | 216 of 216 | 0.4 m/s |
| Same from the north | 215 of 216; one at 0.57 m/s sideways from 0.5 m | 0.4 m/s |
| Still air, large sensor errors with 2 m/s² of vibration | 432 of 432 | 0.8 m/s |

- **Noticing takes about 0.1 s,** with no false alarms in 420 flights of 20 s without a burst.
- **Reaction time matters near the floor.** In the draught, reacting after a fixed 0.5 s instead passed 48 of 72 landings from 1 m, with impacts up to 4.4 m/s. From 10 m even 1 s passed 72 of 72.
- **The centre of mass must be known to about 1 mm.** The controller balances on where it is told the centre is. Until it finds an error it slides sideways:

| Error ahead and right, each | From 0.5 m | From 1 m | From 2 m |
|-----------------------------|-----------|----------|----------|
| 1 mm | 72 of 72 | 72 of 72 | 72 of 72 |
| 2 mm | 70 of 72 | 70 of 72 | 72 of 72 |
| 3 mm | 10 of 72 | 27 of 72 | 72 of 72 |

- **Limit the tilt to ±40° below 2 m.** With ±60° allowed, a burst about 1–1.5 m up gave a few landings over 0.5 m/s sideways (284 of 288 pass from 1 m, over four draughts), because a pod tilted far over must first swing back before it lifts. At ±40° all 288 pass, and from 2 m up none fail at ±60°. The cost is that an empty craft cannot hold against a full draught below 2 m.
- **Thrust-to-weight down to 1.02 landed** (72 of 72 flights at 1.02–1.24, 125 g, from 10 and 1 m). That is the limit of an ideal model, not a margin to design to: falling voltage, gusts and thrust lost in descent are left out. It does suggest that 1.5 is cautious.

### Suggested Next: Payload on a Line

Raised by the owner on 2026-12-16 for future investigation. **Nothing here has been simulated;** it is reasoning, and the line lengths are estimates. The flight model holds the payload rigidly 10 cm below the tilt axis.

- **Expected gains.** A line pulls only at its hook, so how the payload is loaded no longer shifts the balance; the hook's place does, and the craft's own centre of mass must still be known to about 1 mm. The payload also lands first and takes its weight off the rotors.
- **Unchanged.** Thrust and payload limits. The line should stay taut after a burst while the rotors give thrust, so the burst signal should be about the same.
- **Swinging is the main risk.** Still air hardly damps it. The craft sways under the balloon about once a second, and a line of about 0.25–0.3 m would swing at that rate. A 1 m line takes about 2 s.
- **Other risks.** Landing on the payload or being dragged by it, the line reaching the rotors, and the height it uses.
- **Starting point.** A 0.5–1 m line, hooked directly below the centre of mass and close to it, released once the payload is on the floor.
- **To test.** Add a swinging payload on a line that can go slack to `model.py`, then rerun `balloon_control.py` and `balloon_loss.py` with lines of 0.25–2 m. Questions: which lengths hold position, whether the controllers must damp the swing, and how to land clear of the payload.

### What Is Not Covered

- A slow leak, which the accelerometer does not show; the balloon pulled off or dragging; the envelope's drag or its falling into the rotors; tipping over after touchdown.
- Gusts, the duct's side force in wind, battery voltage falling during the landing, and how the controllers would run on the Navio2.

## Choices

| Choice | Reason | Rejected |
|--------|--------|----------|
| Ducted 4 in, 5-blade rotors | Guards the blades from people and the balloon envelope; steady gyroscopic torque while tilting. See [Why Ducted](shroud-simulation.md#why-ducted) | Larger open 2-blade props, which need less hover power |
| 0.8 mm duct wall | Duct weight costs hover power. A 1 mm wall brings the craft to 601.8 g, over the limit | 1 mm wall |
| Non-conductive frame: printed ABS bulkheads and a glass-fibre tie tube | Keeps the compass clear. It was also chosen for the GPS's sky view, which no longer matters | Carbon boom with clamps and a hung tray |
| Bulkheads, with enclosure and battery between them | A connected structure that carries the joints directly | Separate tray hung from the boom |
| New narrow enclosure | The craft is long across and narrow fore-aft | The quad's 120 × 120 × 45 mm box: up to 140 g, and 11 mm from the duct lips |
| ESC on each pod, against the outboard spoke | Away from the compass, with short phase wires | ESCs on the boom |
| Axle at the motor beam's height | The axle can run into the beam and grip it | Axle at the duct's mid-height, where it would end under the blades |

## Tilt Servo

The KST X08 Plus series at 8.2 V was chosen. No light servo found met the mass limit, speed, torque and ±90° travel together, and ±90° was later dropped as unnecessary indoors.

| Property | Datasheet | Consequence |
|----------|-----------|-------------|
| Mass | 9 g | 12 g under the former budget for the pair |
| Stall torque | 4.8 kg·cm at 7.4 V, 5.3 at 8.4 V | Estimated load is 20% of stall in 5 m/s wind (1.1 kg·cm) and 31% at 10 m/s (1.6 kg·cm) |
| Continuous load | About 1.3 kg·cm (read from the 7.4 V chart) | Steady 10 m/s wind exceeds it |
| Speed | 0.09 s/60° at 8.4 V, 0.12 s/60° at 7.4 V | About 500–435°/s under load at 8.2 V; 390–330°/s at 7.4 V |
| Travel | ±60° at 1000–2000 µs | Enough for the ±60° needed empty under the balloon, with stops at ±65° |
| Current | Just under 1 A near stall | A 3 A regulator feeds both |
| Size | Case 23.5 × 8 × 16.8 mm; shaft 6.1 mm from the end; 15-tooth, 3.9 mm spline | Coupling hub clamps on the spline |

Three versions differ in their mounts: the X08H Plus has side lugs with screws across the shaft, the X08 Plus a flange with screws parallel to it, and the X08N Plus none. The flange suits a bulkhead mount. The fallback with more torque is the KST X12-508 (20 g, 6.2 kg·cm, 0.07 s/60°), which would add about 22 g for the pair.

The duct's moment in edgewise wind is included only as a rough estimate and is probably the largest servo load. It is the main uncertainty in this choice.

## Duct Weight

In the current flow model the v3 duct saves 5% of power at equal thrust, a lower bound, but its weight made the quad need 12% more hover power than open props. At a 5% saving the duct breaks even at about 6 g per rotor; the 0.8 mm duct weighs 15.8 g. Duct weight is therefore the lever to work on, not its shape.

## Pod and Joint Strength

FEM of the printed PETG parts at 8 N of thrust, with the gyroscopic moment of tilting at 600°/s (store iterations `bicopter/tilt-pod/6` and `tilt-joint/4`, 2026-12-16). The stress limits are half of what UltiMaker's datasheet gives for PETG at break, 38.5 MPa along the layers and 19 MPa across them, as read from a reseller's copy.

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

Designed in store iteration `bicopter/boom/6` (2026-12-16) as open printed trusses with 3 mm members, 15.1 g each. Every variant carries the same loads: full thrust from both pods alike, from one alone, or opposed; and the craft with 250 g set down at 1 m/s on one side's two feet, stopped in 5 mm.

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
- **Landing sizes the legs, flight sizes the top.** The landing load is an assumption. The legs fail the buckling limit if the feet stop the craft in under about 4.2 mm instead of 5 mm; with a 3 mm stop and every other load estimate at its bad end they would buckle (0.88). Let the gear give by 5 mm or more, or use 5 mm members for about 2.7 g a side.
- **Check slender members for buckling by hand.** Linear FEM showed the 2 mm truss only just over its stress limit, when its legs would have buckled at about half the landing load.
- **A stiffness limit for the frame.** R11 gives none. 30 Hz was chosen as 1.5 times ArduPilot's default 20 Hz gyro filter. The enclosure is taken as rigid in this analysis, so the true mode is lower.

## PETG or ABS

Compared on 2026-12-16 from UltiMaker's data sheets, which test printed pieces flat, on edge and upright. **The owner chose ABS for every printed part on 2026-12-16.** Parts designed before then were checked in PETG; their next iterations recheck them in ABS.

| Property | PETG | ABS |
|----------|------|-----|
| Density | 1.27 g/cm³ | 1.10 g/cm³ (UltiMaker v3 sheet; generic ABS is often 1.04) |
| Stiffness, flat / upright | 1939 / 1711 MPa | 1962 / 1699 MPa |
| Strength at break, along / across the layers | 38.5 / 19 MPa | 33.9 / 19.0 MPa |
| Softens | Glass transition about 77 °C (distributor's figure) | About 100 °C (typical, not from this sheet) |

- **Stiffness and strength across the layers are the same within the data,** so the stiffness and gap results carry over. Only the limit for stress along the layers falls, from 19.25 to 17 MPa.
- **ABS would save about 13 g:** the printed parts are 99 g of PETG (two ducts and pods, two joint blocks, two bulkheads). Generic ABS at 1.04 g/cm³ would save about 18 g.
- **Every printed part as designed is within the lower ABS limit:** pod 9.8, joint 4.4, bulkhead 13.9 MPa.
- **ABS also stands the motor's heat better.** PETG's softening point is near what a motor seat can reach; it has not been estimated.
- **The figures come from UltiMaker's printers.** Strength across the layers depends on the printer, and ABS needs an enclosure against draughts to reach it.

## Open Questions

1. Which indoor position source meets the [sensor needs](#what-the-position-sensor-must-do)? Next step: test errors of position, speed, attitude, turn rate and delay one at a time, to find which does the damage.
2. How is a slow leak noticed? A burst is covered by [Losing the Balloon](#losing-the-balloon). The thrust needed to hold height rises as gas is lost, which could serve.
3. How light can the duct and spokes be while the 1 mm tip gap holds under thrust? The present pod has nothing to spare in the worst case; see [Pod and Joint Strength](#pod-and-joint-strength).
4. What is the duct's moment in edgewise flow? The flow model is axisymmetric and cannot give it.
5. What full thrust does the motor give? 8 N per rotor is a guess, with a range of 6–10 N.
6. How much flight time does lifting the payload by thrust cost?
7. Which ESCs will be used? The model is to be confirmed; 5–10 g each is assumed.
8. What replaces GPS indoors, and what does it weigh?
9. Can the payload hang on a line? See [Payload on a Line](#suggested-next-payload-on-a-line).

## Related Concepts

- [Bicopter Design](../airframes/bicopter-design.md) — the sizing relations behind these choices
- [Droneship Test-Bench Build](droneship-test-bench.md) — source of the propulsion and electronics
- [Fan Shroud Simulation Investigation](shroud-simulation.md) — duct analysis
- [Design Iteration Store](../cad-tooling/design-iteration-store.md) — how the parts are developed
- [Navio2](../flight-controller-hardware/navio2/navio2.md) — flight controller

## Sources

- Simulated flights: `sim/bicopter/mission.py` with `mission.json` (82 flights) — 2026-12-15
- [KST X08 datasheet](https://cdn.shopify.com/s/files/1/0759/8009/files/KST_X08_20210614.pdf) — figures as recorded in the design notes, 2026-12-15
- Strength scripts `CAD/bicopter/tilt-pod/strength.py`, `tilt-joint/strength.py` and `fea.py`; store iterations `bicopter/tilt-pod/6` and `tilt-joint/4` (local database, not in git) — 2026-12-16
- [UltiMaker ABS technical data sheet v5.00](https://www.alloys.com.au/Documents/Ultimaker-ABS-TDS-v5.00.pdf): printed pieces, ASTM D3039; density from the [v3 sheet](https://www.utwente.nl/en/rpl/Data%20sheets/Ultimaker%203/ABS.pdf) — 2026-12-16
- PETG glass transition 77.4 °C, from a [distributor's listing](https://www.knowde.com:443/stores/ultimaker/products/ultimaker-petg) of UltiMaker PETG, unverified — 2026-12-16
- Music wire, ASTM A228: 1950–2200 MPa at 2.0 mm, from a [preview of the standard](https://cdn.standards.iteh.ai/samples/96199/a4bab791d99946ecbc1334ff30d89f58/ASTM-A228-A228M-16.pdf) — 2026-12-16
- UltiMaker PETG datasheet, strength at break, from a search summary of [a reseller's copy](https://matterhackers.com/r/kD1Ehx); not checked against the official file — 2026-12-16
- Project design notes, `CAD/bicopter/PLAN.md` before it became a specification (git commit `cbbb934`) — 2026-12-15
- Owner's statement of the mission: balloon flight indoors, emergency landing without it — 2026-12-15
- Calculated with the simulator's self-check, `sim/bicopter/check.py`, with a 1.01 m balloon and no payload, and from thrust and weight — 2026-12-15
- Craft files `CAD/bicopter/params.py`, `estimates.json` and `craft.json` — 2026-12-16
