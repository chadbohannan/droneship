# Bicopter Airframe

Why this project's two-rotor tilting craft is laid out as it is: the choices made, what was rejected, and what each rests on.

## Overview

The bicopter reuses the propulsion and electronics of the [test-bench quad](droneship-test-bench.md) in a craft with two ducted rotors, each on a servo-driven tilt axis. It normally flies under a helium balloon with some payload, and the prototype flies indoors, in a hangar large enough not to limit balloon size or height. Without the balloon it only has to make a controlled emergency landing. Work so far has been on the craft without its balloon, because stock ArduCopter already flies that version in simulation.

Its requirements are in the [airframe specification](../../../../CAD/bicopter/PLAN.md). This page records the reasoning, so that a choice can be questioned without being rediscovered. The airframe exists only in CAD and simulation; masses, thrust and servo loads are estimates.

## Mass

With every part designed, the craft weighs 599.8 g against a limit of 600 g (store iteration `bicopter/airframe/8`, 2026-12-17). It was 592 g in boom/7, when the enclosure and battery bay were still stand-ins budgeted at 19 g together. Designed for their real loads they weigh 28 g (enclosure 16.2 g, floor and web 11.9 g), so the stand-in budget was about 50% low, like the joints' first budget. The battery (180 g), pods (157 g for two) and Raspberry Pi with Navio2 (69 g) make up two-thirds of it. The original budget was 565 g with a target of 580 g; 600 g was allowed while the layout settled. The first budgets were off in both directions: the two joints came out at 50 g against 30 g, and the printed pods at 46 g against 50 g.

**Bought parts, listed one by one (`bicopter/airframe/10`, 2026-12-21).** Guessed masses were replaced by named parts. The craft came out at 596.4 g, almost as before, because the errors cancelled: the battery and sensor were guessed too heavy, the wiring much too light.

| Part | Was | Now | Basis |
|------|-----|-----|-------|
| Battery | 180 g | 167 g | Tattu R-Line V4 4S 1550 mAh; retailers agree on 167 g, most with ±10 g |
| Position sensor | 8 g | 5.5 g | MicoAir MTF-01, optical flow and range to 8 m: 4.5 g listed (one shop says 8), 1 g of lead. ArduPilot supports it. Needs more than 60 lux |
| Wiring | 35 g | 45.8 g | Navio2 power module 26 g (one owner's weighing), ESC leads 10.8, servo regulator 4 (estimated), small leads and solder 5 (estimated) |
| ESC capacitors | Left out | 5.4 g for two | Listings of 470 µF 35 V parts, 2.0 and 2.7 g |

- **ESC leads are 18 AWG, not 16.** 16 AWG weighs 21 g/m against 15, which adds 4.3 g over four 0.18 m leads and brings the craft to 599.9 g before the boss fix below.
- **The largest savings left are bought parts.** A 17 g power module saves 9 g, and a 1300 mAh pack (150 g) saves 17 g but cuts the energy from 22.9 to about 19 Wh.
- **600 g does not hold over the estimates.** All at their heavy ends the craft is 650 g; as independent errors, 617 g.
- **The lesson:** a lump called "wiring" hides its largest item. List it before spending effort on grams of printed structure.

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

- **A loose joint and a slow servo together can fail a landing** (`bicopter/flight-control/2`, 2026-12-21). With backlash 1°, dead band 0.5°, the servo's stall error and pivot friction all at their worst and a 300 °/s servo, 1 of 54 landings failed: an empty craft bursting at 2 m touched down at 0.57 m/s sideways against 0.5. No one of these estimates does it alone, so test related estimates together.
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

**Free play and dead band: large with perfect sensors, modest with the modelled ones.** The craft yaws by tilting the two pods opposite ways, so an angle the servo cannot hold precisely becomes yaw. With ideal sensors (one hold, 125 g, 1.3 m/s draught from the east; 2026-12-18, a smoke test) the effect is large:

| Joint | Hold error, m | Yaw turned, ° | Checks failed |
|-------|---------------|---------------|---------------|
| Ideal | 0.007 | 0.8 | none |
| 0.5° free play | 0.017 | 8 | none |
| 1° free play | 0.034 | 17 | overshoot |
| 2° free play | 0.107 | 33 | hold, overshoot, yaw |
| 2° dead band | 0.121 | 34 | hold, overshoot, yaw |

The balloon check flies with the modelled sensor errors instead, and they already make the craft wander: with an ideal joint the twelve holds drift up to 26° in yaw and 0.2 m in position. In tilt-joint/6's trials, 1° of free play (the high end of the servo's estimate) raised yaw drift in some holds (3° to 18° in one with weak rotors) but left the worst of all twelve unchanged. So the joint's play matters less than the sensors for now, and more once they improve; do not size a joint to the ideal-sensor tolerance above. The servo's backlash is not published; a servo maker gives metal gears within 0.2° and counts 0.5° as worn.

**A shorter reach: move the servo inboard, not the bearings apart (tilt-joint/7 trials, 2026-12-19).** The 19 mm coupling was most of the 33.4 mm reach. Moving the servo, coupling and bearings 10 mm inboard, so the coupling sits inside the body, cuts the reach to 23.4 mm (R1 266 → 246) with the same 12 parts. Two fits had to follow: the coupling's axle clamp then lies in the block's plate, so its driver window is cut through the plate, and the coupling runs under the bulkhead's tube socket, so the bulkhead's clearance cut runs inboard along it (a bulkhead change). Every joint and craft check then passes except the downwash keep-out, which only the wire feet enter (60 mm³ each at ±30°). The two servo motors meet at the centreline at about 10.9 mm inboard, which bounds this route. Shortening the reach does not lower the bearing loads: the outer seat carries the rotor's moment about the inner one, and most of that arm is the pod's own 58.6 mm from boss to rotor axis, so the load stays about 60 N whatever the reach. Plain bushings 20 mm apart (9 parts, 12 steps) still leave a 0.77° dead band and about 2.4 MPa on ABS.

**A simpler joint: count before simplifying (tilt-joint/6, 2026-12-18).** The joint looked complex, and the drive (coupling, axle, two bearings, collar) drew the eye, but counting showed fasteners were 12 of its 18 parts and 16 of its 22 assembly steps. Holding the servo by two screws across a diagonal and the block by four M2.5 thread-forming screws driven from inside the bulkhead into its plate (no nuts) cut it to 12 parts and 16 steps with every check kept. A thread-forming screw in the block's 4.5 mm plate holds about 190 N by a hand model (half the engaged ABS sheared across the layers, at 19 MPa / √3) against 23 N of tension at full thrust, a factor of 8.6. Replacing the drive's coupling by the servo's horn would have added parts (horn, screws, a hub), not removed them.

Plain bushings in the printed block were the other simplification. The pod's thrust acts 74 mm out from bearings 12 mm apart, so the seats carry about 52 and 60 N; dry ABS on steel (friction about 0.35) at the 2 mm axle radius makes 0.08 N·m, 15 % of the servo's stall torque, and a position servo answers friction with a dead band, about 1.2° if it reaches stall 4° off its target. Ball bearings make 0.01°. In the flights with modelled sensors the bushings cost about 0.04 m of worst hold error, and ABS at nearly 4 MPa bearing pressure would wear and creep; the bearings stayed. The airframe/9 trial of the pod's printed arm as a 12 mm shaft in a greased boss (1.34° modelled dead band) diverged in 4 of 15 simulated flights where the axle flew 12 of 12 cleanly; dead band scales with μ·r, so a large shaft needs a far slipperier bushing ([Bearings for Tilt Joints](../airframes/bearings-for-tilt-joints.md)). airframe/9's design, chosen by the owner on 2026-12-19, keeps the printed shaft but runs it in two 6701 ball bearings pressed into a boss printed with the bulkhead. The block, the steel axle and the coupling are gone. The reach is 11.5 mm and the rotor span 222 mm. Every criterion passed: a 0.03° dead band, rotor power while holding of about 122 W (the axle's 119 W), the pod's first mode 84 Hz (the axle's 43 Hz), and 1.9 MPa in the boss. The pod's sweep has under 0.5 mm of margin at 11.5 mm: at 11.0 mm it collides with the joint. Three margins stay thin, each overturned by one estimate at its range's end: mass (595 g against 600), floor friction at 0.8 in landings, and the stock flight tuning at a 0.08 s rotor time constant or a 300 °/s servo.

## Duct Weight

In the current flow model the v3 duct saves 5% of power at equal thrust, a lower bound, but its weight made the quad need 12% more hover power than open props. At a 5% saving the duct breaks even at about 6 g per rotor; the 0.8 mm duct weighs 15.8 g. Duct weight is therefore the lever to work on, not its shape.

## Pod and Joint Strength

These parts were checked in PETG, before the owner chose ABS ([PETG or ABS](#petg-or-abs)); their next iterations recheck them in ABS. FEM of the printed PETG parts at 8 N of thrust, with the gyroscopic moment of tilting at 600°/s (store iterations `bicopter/tilt-pod/6` and `tilt-joint/4`, 2026-12-16). The stress limits are half of what UltiMaker's datasheet gives for PETG at break, 38.5 MPa along the layers and 19 MPa across them, as read from a reseller's copy.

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

## Rotor Span

R1's 266 mm came from the test-bench quad, not from the bicopter. In December 2026 the owner chose to shorten the **reach**: the distance from the bulkhead's outer face to the duct's inner edge, about 30 mm (y 41 to 71.5). The body stays as it is; R1 falls by twice the cut. The reach is set by the tilt joint: its 5 mm plate, two bearings 12 mm apart, and the pod's boss and stop. A shorter reach needs a more compact joint. A shorter reach also costs control authority in proportion: about 9 % of roll and yaw moment for 12 mm off each side. Yaw drift was already 26° against a 30° limit (airframe/9).

R10's sideways stance meets the downwash first. The feet's tips must be at y ≥ 75 (a 150 mm stance), while the downwash's edge is at `rotor_span/2 − 53.9`. Bringing each duct in by more than about 4 mm puts the feet in the downwash at ±30° tilt. The owner ruled on 2026-12-19 that the round-wire feet's drag there is negligible, so this overlap does not bound the reach; whatever else enters the jet at tilt still does.

A first attempt (airframe/9) misread span as the body's width and moved the bulkheads in with the ducts. That showed the Pi (56 mm wide, 2 mm from the enclosure's side rails) would limit any narrower body, but it is not the question asked. `params.py` places the side assemblies from `wall_y`. That datum still anchors them to the body, so it must be re-anchored to the bulkhead's outer face before reach trials.

### Airflow round the whole craft (sim/flow3d.py)

A 3D simulation of the half craft in hover (pods level, 3 N on each disk, 2.9 million cells; `sim/results/craft3d_266`, December 2026) gave these results. They come from the actuator-disk model, which underpredicts a flared duct's thrust, so read them as comparisons, not absolute values.

- **The body takes no measurable force from the downwash with the pods level.** The joints, bulkheads, enclosure, bay and feet each carry under 0.5 mN, against 7.6 N of thrust. The jets fall clear of the body, as the downwash keep-out check assumed. A shorter reach therefore changes hover thrust only once a jet reaches the body. Tilt and the feet are where to look.
- **The pod's own parts cost more than the body.** Each installed duct gives 0.80 N against 0.95 N for the bare duct at the same disk thrust: about 0.15 N, or 4 % of a rotor's thrust. That is the motor, beam, spokes and ESC in the jet. Disk power is 59 W against 54 W (+10 %), partly because the motor's hub blocks the disk's centre.

Every report now shows two slices of this solve, made by a project check (`sim/bicopter/flow.py`). The first, for airframe/11 (2.8 million cells, `sim/results/craftflow_032fb935d66e`), shows the same thing: with the pods level both jets fall clear of the body and its feet. Drawing a slice of a snappyHexMesh solve: a gap in the cells is not a part. A part has no cells, but gaps also appear where cell sizes change and where the plane lies on cell faces. Draw the parts from the solver's own wall faces cut by the plane, and leave a gap grey only inside a closed outline of them. Plotting the cell values alone fills colour across thin walls and blanks open air as if it were a part (airframe/11's first two drawings). Key a kept solve on what decides it (surfaces, config, settings, a solve version), not on the Python's source: an edit that only changed the drawing started an identical two-hour solve.

The 3D model was first checked against the axisymmetric one on the bare v3 duct (`sim/results/duct3d_v3`). It agreed within 0.7 % on power and 2.9 % on duct thrust, and its momentum balance closed to 0.1 %.

## Enclosure and Battery Bay

Designed in store iterations `bicopter/tray/6` and `bicopter/battery-rail/6` (2026-12-17); both in ABS.

**Enclosure.** An open-top printed box between the bulkheads, which are its sides, screwed to it at eight bosses. The Pi with its Navio2 stands on four printed standoffs; the USB end faces forward and the SD card aft, each reached through an opening (R12). Each side has a flat rail, 8 mm wide and 2 mm high, joining the upper bosses to the end walls: the bulkhead's top pulls those bosses sideways, and a narrow 3 × 4 mm rail bent under it, costing about 2 Hz of the pod's first mode. The lower bosses are joined to the end walls, and the floor is 1.5 mm with only a middle opening: at 1 mm, and with bays cut beside the standoffs, the floor bent at its corners where the leg columns lift the bosses on landing (18–27 MPa at the corners of the bays). 16.2 g.

**Lightened within its budget (tray/8, 2026-12-22).** As built for airframe/11 the enclosure printed 16.3 g against its 12 g line (tray/7), but once the bulkheads and battery floor carried the frame it had wide margins (4.6 of 17 MPa, 75 Hz of 30), so what tray/6 had added for stiffness could come out. A 1.0 mm floor, 0.8 mm walls, 4.5 × 2 mm rails and 5.5 mm bosses give 11.8 g at 8.0 MPa and 67 Hz. The 1 mm floor that had bent at its corners did so before the lower bosses were tied to the walls; with them it peaks at 8 MPa. Two lessons: a margin found after the parts around a part are designed is mass that part can give back; and a boss must stay longer than its heat-set insert (5 mm bosses passed every check at 11.7 g but left the insert's hole open through the boss, which no check looks for).

**Battery bay.** The floor is a flat truss solvent-welded (ABS to ABS) along both bulkheads' bottom rails: a lip on each rail, two 5 × 5 mm cross beams under the battery, end bars, and an X across the whole floor. The X makes the floor a diaphragm, which carries the sway of the open aft end forward to an X-braced web at the fore end, and the web carries it up to the bulkheads' mid rail. The aft end is open so the battery slides out once its strap is undone (R12). The position sensor hangs under a plate between the beams. 11.9 g.

**Sliding sideways is its own load case.** A craft sliding outward or inward on landing pushes the two sides' feet apart or together, which a floor that ties the bottom rails answers. Sliding sideways pushes both sides' feet the same way: the rails do not move relative to each other, so a tie does nothing, and only bracing between the bay and the enclosure's level stops the sway. boom/7 held the bottom rail sideways as if it were fixed in space, which hid the case. With half-models at a plane of symmetry, the sideways slide is the antisymmetric half and needs its own run.

**Marginal or failing (battery-rail/6, airframe/8):**
- The enclosure's pull across its layers in the sideways slide is 9.8 MPa against 9.5. Narrowing the floor's middle opening fixes it (9.2 MPa) but brings the craft to 600.3 g.
- airframe/9's 9.2 MPa for that pull was mesh scatter, not a margin: small changes to the floor moved it between 9.5 and 10.2 MPa in no order (airframe/10). The peak sits at the lower aft screw boss. Bosses of 4.2 mm radius on 4.5 mm bulkhead pads (from 3.5 and 3.8) bring it to 8.0 MPa for 0.8 g. Growing the boss alone moved the failure into the bulkhead (11.7 MPa), as it then overhung the pad.
- **The landing case was relaxed (owner, 2026-12-21; `bicopter/airframe/11`).** It had been 1.0 m/s down with full sliding friction at every foot, the landing controller's own limits, chosen before any flight was simulated. Simulated bursts under the balloon land at 0.35 m/s down and at most 0.14–0.43 m/s sideways (0.57 only with a slow servo and every joint-play estimate at its worst). The case is now 0.6 m/s down and 0.45 m/s sideways, and the controller is held to the same limits. A foot's sideways force is the smaller of what the drift's energy gives on the foot as a spring and what friction allows; the foot's sideways stiffness is an estimate (×0.5–2 its vertical one). The foot force fell from 23 to 15 N, the legs went from 11 to 10 mm (the craft from 596.4 to 591.5 g), and the frame passes at any floor friction up to 0.8 alone. With friction 0.8 and the foot twice as stiff together, the bulkhead's layer pull is 10.6 MPa against 9.5.
- **Superseded by the relaxed case:** floor friction decides the landing strength. Over 0.2–0.8 (design 0.5), the bulkhead's layer pull passes its limit from about 0.53 and the enclosure's from 0.57; at 0.8 they reach 15.6 and 14.4 MPa against 9.5.
- **Result of airframe/11:** every criterion passes and every fault is caught. The bulkhead's layer pull is 6.0 MPa (F11), and the ranges, each estimate at its worse end, give at most 8.6. The frame first fails at about 1.7 m/s down (F3, F7, F9, F11 together). Mass (591.5 g; 644.9 g all heavy, 612 g as independent errors) is now the only result the estimates overturn.
- **Result of airframe/12 (2026-12-23):** the craft rebuilt from six part iterations (tilt-joint/9, tray/8, boom/9, gear/7, battery-rail/8, tilt-pod/8). All 53 criteria pass and all 53 faults are caught. Mass 586.9 g, 4.6 g lighter, mostly the tray; still overturned by the wiring estimate alone (600 g at 59 g), 640 g all heavy, 608 g as independent errors. By touchdown speed the first limit passed is a leg's root, at about 0.9 m/s down (G6, by hand), then the enclosure at about 1.1 (F8, F9), not 1.7: about 1.5 times the 0.6 m/s landing case. The jet's push on everything under the disk, solved over the full domain (the pod is not symmetric about the plane the half domain assumed), is 0.092 of the disk's thrust against 0.10: beam, seat and spokes 0.20 N (72 %), ESC 0.07 N (24 %), motor 0.01 N, at 3 N.
- **The joint failures at friction 0.8 no longer matter.** With friction capped by the legs' spring, a sideways fault (0.9 m/s) changed nothing in the welds (F7): the frame's sideways load is set by the friction cap, and its stresses by the landing's push. Faults for those checks must raise the touchdown speed, not the drift.
- **Still open:** with a 1.3 mm mesh instead of 1.5 mm the same design gives 9.2 MPa in the enclosure and 9.7 in the bulkhead, over the 9.5 limit (at airframe/10's 1.0 m/s case; at 0.6 m/s the margin is 3.5 MPa, four times what the finer mesh added). The peak is at a sharp inside corner, where stress keeps rising as the mesh is refined. It needs a fillet, or a stress read a set distance from the corner, before the landing strength is shown.
- The weld's traction is 8.4 MPa against 9.5, taken as strong as a layer bond: an estimate with no test behind it.
- The gear's hand check of the leg root (G6) gives 37.7 MPa against 17 for the 8 mm leg columns that boom/7 chose. boom/7's FEM of the same legs gives about 15. The hand check holds the whole moment at the root of a free post and adds every moment at its worst; the FEM has the column tied at the screw and the floor. Until the two are reconciled, the legs are not shown to be sound. airframe/9 (2026-12-19) took the conservative answer and widened the columns to 11 × 11 mm, which gives 14.5 MPa by hand. The stress falls with about the cube of the side: 10 mm gives 19.3 and 10.5 mm 16.6. A rectangle saves almost nothing (9 × 13 mm, 117 mm², gives 15.6), because the floor's push acting off the plate's middle bends it about both axes. The cost is about 3 g a leg, 12 g for the craft, which brought the all-up mass to about 595 g against R0's 600.

## Landing Gear: Spring-Wire Feet

From gear/5 (2026-12-16). Each foot is a 90° arc of music wire glued into a blind hole drilled up into a bulkhead leg. The wire leaves the leg straight down and meets the floor level. The vertical hole carries the landing load as bearing on the hole's bottom, so the glue only has to resist twisting and pull-out. The owner chose this over printed or bolted gear; replacing a bent foot is a pull and a re-glue.

**Landing method.** The landing check of the balloon-loss controller caps touchdown at 1 m/s, and 0.5 m/s sideways. Each foot stores its share of the kinetic energy plus the work its weight does over the travel. The arc is solved as a large-deflection elastica. At 10–20 mm of travel on a 50–60 mm radius, the linear spring k = 4EI/(πR³) is off by 15–40% and softens with load, because the arc swings out and the lever grows.

**The level landing is the worst case, not a tilted one.** A craft landing rolled, pitched or on a corner turns as it lands, so its feet stop only an effective mass, 1/(1/m + d²/I). For this craft (0.88 kg with payload) that is 0.38 kg rolled, 0.13 kg pitched and 0.11 kg on a corner. The wide pods give it a large roll inertia. The bulkheads were sized for the full mass on one side's two feet (97 N), which is about twice what any physical case delivers: the level case puts 23 N on each foot, 47 N on a bulkhead.

**Friction decides the wire size.** Sliding sideways at touchdown, floor friction at the tip (μ ≈ 0.5, an estimate: `floor-friction` in `estimates.json`, 0.2–0.8) bends the wire across its plane and twists it at the leg, each by μ·F·R. That adds about 15% to the equivalent stress. Without friction 2.0 mm wire would pass; with it 2.0 mm sets (1.03–1.08 of the allowance) and 2.5 mm at R 60 uses 0.79. The stress scales about as 1/(d·√R) and the force as d²/R^1.5, so a thicker wire lowers the stress but raises the force on the frame. The energy a wire can store per gram is fixed by σ²/(Eρ). Glass-fibre rod stores about nine times more per gram than steel and is non-magnetic, but it cannot be bent into an arc.

**The tips have almost no room.** R10's 150 mm stance needs the tips at |y| ≥ 75 mm, and the ducts' downwash keep-out starts at |y| = 79.1 mm (133 − 53.9). That leaves a band 2.6 mm wide for a 2.5 mm wire's tip: a swivel of about 1.5° in the hole, or a bending error of that size, puts it out. The keep-out is a cylinder of the duct exit carried 216 mm down. Its y stays put but its slant does not: the tips come closest at about 30° of tilt, which the first sweep (0°, 45° and the stops) stepped over. Since gear/5 the layout check samples every 15° (`tilt_sweep` in `params.py`). Sample a sweep finely enough to find the worst case between its samples, not only at its ends. Relaxing the stance to 140 mm, or allowing a wire tip at the keep-out's edge, would give a real tolerance.

**Legs.** The leg is a column printed flat, so its length lies in the layers. gear/5's hand estimate, which ignores the plate beside it, asked for 11 × 11 mm. The wire's whole moment at the hole is about 1.5 N·m: the floor push times the tip's reach of about 66 mm, of which 0.85 N·m acts out of the bulkhead's plane. boom/7's FEM of the bulkhead with these loads settled on an 8 × 8 mm column, 52 mm tall ([above](#bulkheads-with-the-wire-feet-boom7)).

| Wire, radius | Wire stress / allowance | Force per foot | Gear mass |
|---|---|---|---|
| 2.0 mm, R 50 | 1.08 (fails) | 20 N | ~10 g |
| 2.0 mm, R 60 | 1.03 (fails) | 16 N | ~12 g |
| 2.2 mm, R 60 | 0.92 | 19 N | ~14 g |
| 2.5 mm, R 60 (chosen) | 0.79 | 23 N | ~16 g |
| 3.0 mm, R 60 | 0.66 | 33 N | ~23 g |

**Tool behaviour.** Two SolidCraft quirks met while modelling the feet, a lost inertia on a thin boolean join and the revolve's direction, are in [SolidCraft vs OpenSCAD](../cad-tooling/openscad-vs-solidcraft.md#known-quirks).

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

## Printability

Measured on 2026-12-18 with `report/printable.py` on airframe/8's parts, each in the pose its notes give, on an assumed 220 × 220 × 250 mm bed (the printer is not yet named). Overhang is area facing down more steeply than 45° from the vertical, above the first layer.

| Part | Footprint, mm | Overhang, mm² (largest patch) | Thinnest wall, mm | What needs support |
|------|---------------|-------------------------------|-------------------|--------------------|
| Pod, on its axis | 123 × 123 × 47 | ~2,900 (~1,900) | 0.79 (the 0.8 duct) | The duct's flared lip, all round; the other way up the beam and boss hang instead |
| Bulkhead, flat | 124 × 90 × 17 | ~3,200 (~2,700) | 2.4 | It stands only on its two bosses: the truss and joint plate float above the bed |
| Joint block, nose down | 40 × 28 × 41 | ~750 (~630) | 1.5 | Flat ceilings inside |
| Tray, floor down | 90 × 76 × 34 | ~1,600 (~630) | 1.0 | The rails along the top of the side walls |
| Bay floor | 86 × 76 × 7 | ~1,700 (~430) | 1.0 | Ribs or rails off the bed side |
| Bay web, on its face | 76 × 44 × 1.5 | 0 | 1.5 | None |

All fit the bed with room to spare (the largest uses 56 % of its width) and each is one solid. Support costs material, print time and a rough face, and the bulkhead's and tray's would sit under load paths. The cheaper fix is in the design: make the bulkhead's truss and plate flush with one face so that it lies flat on it, chamfer the tray's rails to 45°, and shape the pod's lip so that it prints from its own wall. Not measured: whether small holes and slots resolve, bridge lengths, and warping, which in ABS matters most for the large flat bulkhead and tray floor.

## Open Questions

1. Which indoor position source meets the [sensor needs](#what-the-position-sensor-must-do)? Next step: test errors of position, speed, attitude, turn rate and delay one at a time, to find which does the damage.
2. How is a slow leak noticed? A burst is covered by [Losing the Balloon](#losing-the-balloon). The thrust needed to hold height rises as gas is lost, which could serve.
3. How light can the duct and spokes be while the 1 mm tip gap holds under thrust? The present pod has nothing to spare in the worst case; see [Pod and Joint Strength](#pod-and-joint-strength).
4. What is the duct's moment in edgewise flow? The flow model is axisymmetric and cannot give it.
5. What full thrust does the motor give? 8 N per rotor is a guess, with a range of 6–10 N.
6. How much flight time does lifting the payload by thrust cost?
7. Which ESCs will be used? The model is to be confirmed; 5–10 g each is assumed.
8. What replaces GPS indoors above about 3 m? Below that the MTF-01 is assumed (see [Mass](#mass)).
9. Can the payload hang on a line? See [Payload on a Line](#suggested-next-payload-on-a-line).

## Related Concepts

- [Bicopter Design](../airframes/bicopter-design.md) — the sizing relations behind these choices
- [Droneship Test-Bench Build](droneship-test-bench.md) — source of the propulsion and electronics
- [Fan Shroud Simulation Investigation](shroud-simulation.md) — duct analysis
- [Design Iteration Store](../cad-tooling/design-iteration-store.md) — how the parts are developed
- [Navio2](../flight-controller-hardware/navio2/navio2.md) — flight controller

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
- Store iterations `bicopter/tray/6` (enclosure), `bicopter/battery-rail/6` (floor and fore web) and `bicopter/airframe/8` (the complete airframe), local database, not in git; scripts `CAD/bicopter/tray/`, `battery-rail/` — 2026-12-17
