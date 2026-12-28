# Bicopter Under Its Balloon

How the bicopter holds position indoors under a helium balloon, and what happens when the balloon is lost.

## Overview

The craft normally flies under a balloon that carries most of its weight, and thrust lifts the payload. It has to hold position indoors, where satellite navigation does not work, and to land under control if the balloon bursts.

Everything here comes from calculation and simulated flights; nothing has flown. The craft itself is described in [Bicopter Airframe](bicopter-airframe.md), and the sizing relations in [Bicopter Design](../airframes/bicopter-design.md).

## Sizing Case: Emergency Landing

With the balloon the rotors idle: hover needs about 18% throttle. Thrust and mass are set by the landing after balloon loss, when the rotors must carry the craft, the envelope and the payload, possibly on a nearly empty battery. Every gram saved in the craft is about a gram of payload.

Payload that the 594 g craft of 2026-12-15 can land (airframe/15 weighs 601 g, so take about 7 g off), with the 38 g envelope of a balloon that carries 90% of the craft:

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

Indoor draughts are below 1.3 m/s (3 mph). With payload the craft holds against them at ±40° of tilt, because thrust lifts all of the payload and can then push harder sideways. Empty it needs ±60°: at ±40° the simulated craft is blown away (an earlier estimate here, that ±40° would do up to 1.4–1.5 m/s, was wrong for the balloon sized to the craft alone). The hardware tilt range was relaxed from ±90° to ±60° on 2026-12-15, which removes the need for a gear pair and let the clearances shrink; the mechanical stops went altogether on 2026-12-27. The servo torque requirement fell from 3 to 2 kg·cm for the same reason.

The craft also needs a way to know its position. GPS is unreliable indoors, so holding position needs another source, such as [optical flow](../flight-controller-software/ardupilot/optical-flow.md) with a rangefinder. That works only to about 3 m above the floor, so higher flight in a hangar needs another source, such as beacons or cameras. The external GPS was dropped from the specification on 2026-12-15. With its pedestal it weighs 19.5 g in the layout, part of which the new sensor will use. The frame's non-metallic material was chosen partly for the GPS; the compass is the remaining reason.

This airframe flies up to about 3 m (owner, 2026-12-27), so one such sensor is enough; with the ±40° tilt limit gone, an empty craft can hold against a full draught at any height up to that.

The larger obstacle is control. In earlier simulated flights stock ArduCopter hovered with a 0.9 m balloon but could not station-keep: moves overshot by about 3 m. On 2026-12-15 the present craft was flown at 90% buoyancy with 125 g of payload. It climbed 28 m too high even in calm air. In a 1.3 m/s draught it climbed 35–41 m too high and ended 37 m off target with the wind ahead and 82 m with it from the side.

A [dedicated controller](#balloon-flight-controller) has since held position in an idealised simulation. See [Adding a Balloon](../airframes/bicopter-design.md#adding-a-balloon).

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
- **A ±40° tilt limit below 2 m, dropped on 2026-12-27.** With ±60° allowed, the landing controller of 2026-12-16 had trouble: a burst about 1–1.5 m up gave a few landings over 0.5 m/s sideways (284 of 288 pass from 1 m, over four draughts), because a pod tilted far over must first swing back before it lifts. At ±40° all 288 pass, and from 2 m up none fail at ±60°. The cost is that an empty craft cannot hold against a full draught below 2 m.
- **The limit still does something, for a craft that is moving (2026-12-27).** Tried with the present tune (`TUNE_LAND`), a 1.3 m/s draught from four sides, one seed, six moments of flight, limits 0.6 m/s down and 0.45 m/s sideways:

| Craft, burst from 0.5 and 1 m | Fail at ±60° | Fail at ±40° |
|-------------------------------|--------------|--------------|
| As designed, 0, 125 and 250 g | 1 of 144 | 0 of 144 |
| Joint play 1°, dead band 0.53°, servo 300 °/s, 0 and 125 g | 8 of 96 | 4 of 96 |
| Large sensor errors, 0 and 125 g | 12 of 96 | 8 of 96 |
| Rotors of 5.6 N, 0 and 250 g | 0 of 96 | 0 of 96 |

Every failure that only ±60° has is an empty craft bursting while it travels or turns, up to 2 m/s sideways at touchdown. Bursts from a hover do as well at ±60°, so holding against a draught is not the danger; speed is. The owner's ruling: a situation that matters is the flight controller's to handle, so a failure is a gap in its specification, not a reason to limit tilt or speed elsewhere. The limit is gone, the craft's burst check flies ±60° at every height and passes (airframe/15), and these cases are requirement R25 for the next flight-control iteration. From 2 and 3 m, where ±60° is already allowed, 2 of 48 empty landings failed with the loose joint and slow servo.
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

## Related Concepts

- [Bicopter Airframe](bicopter-airframe.md) — the craft's layout, mass and state
- [Bicopter Frame and Landing Loads](bicopter-frame.md) — strength of the pods, bulkheads, bay and feet
- [Bicopter Design](../airframes/bicopter-design.md) — adding a balloon, and burst detection
- [Vehicle Modeling](../flight-simulation/vehicle-modeling.md) — the simulator's craft model

## Sources

- Simulated flights: `sim/bicopter/mission.py` with `mission.json` (82 flights) — 2026-12-15
- Owner's statement of the mission: balloon flight indoors, emergency landing without it — 2026-12-15
- Calculated with the simulator's self-check, `sim/bicopter/check.py`, with a 1.01 m balloon and no payload, and from thrust and weight — 2026-12-15
- Craft files `CAD/bicopter/params.py`, `estimates.json` and `craft.json` — 2026-12-16

<!-- linted: 2026-12-27 -->
