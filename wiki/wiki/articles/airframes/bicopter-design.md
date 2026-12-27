# Bicopter Design

How mass, tilt, servos and balloon lift shape a craft with two tilting rotors side by side.

## Overview

A bicopter hovers on two rotors and steers with four actuators: two motor speeds and two tilt servos. Roll comes from differential thrust, yaw from tilting the rotors in opposite directions, and pitch and fore-aft force from tilting them together. Pitch control needs a vertical distance between the tilt axis and the centre of mass, so the height of that axis is a design parameter and not a detail.

This article collects the sizing relations and design rules that apply to small bicopters in general, with worked values from this project. The project's own choices are in [Bicopter Airframe](../builds/bicopter-airframe.md). Except where a source is given, values are calculated or simulated and have not been checked on hardware.

## Mass and Hover Power

Ideal hover power per rotor is

`P = T^1.5 / √(2ρA)`

where `T` is thrust (N), `ρ` air density (kg/m³) and `A` rotor disk area (m²). Electrical power is this divided by the rotor's figure of merit and by motor and electronic speed controller (ESC) efficiency. Power grows with mass to the power 1.5, so a 10% heavier craft needs about 15% more.

Two small rotors carry what four would on a quadcopter, so disk loading is high: 350–420 N/m² for a 565–680 g craft on 4 in rotors, against about 125 N/m² for a 650 g quad on 5 in props. Mass is therefore the first design driver.

| All-up mass, two 4 in rotors | Hover power | Hover time on 22.9 Wh |
|------------------------------|-------------|-----------------------|
| 565 g | About 150 W | About 7 min |
| 680 g | About 200 W | About 5.5 min |

These assume a figure of merit of 0.55, 80% motor and ESC efficiency and 80% of the pack used.

## Centre of Mass and Tilt Axis

- **Keep the centre of mass below the tilt axis.** The distance is the lever arm for pitch. A simulated 566 g craft flew well in stock ArduCopter at 39 mm.
- **Run the axle line through the motor axis.** Thrust then makes no moment about the tilt axis, and the servo does not have to hold it.
- **Put the inertial sensor near the tilt axis,** to reduce lever-arm acceleration.
- **Added lift above the rotors moves the rotation centre up.** With a balloon it can rise past the rotors, and tilting aft then pitches the nose down instead of up.

## Loads on the Tilt Joint

A spinning rotor resists being tilted. Its gyroscopic torque is `M = H × ω_tilt`, with angular momentum `H = I × ω_rotor`, and it acts at right angles to both axes. Tilting about the lateral axis loads the axle, bearings and frame, **not the servo**. The servo feels the gyroscopic torque from body roll.

| Load | Axis | Example size | Carried by |
|------|------|--------------|------------|
| Thrust | Vertical | 8 N maximum per rotor | Axle and bearings |
| Gyroscopic torque from tilting | Roll | 0.13 N·m at 600°/s | Axle, bearings, frame |
| Same, from yaw control: both rotors add | Roll | 0.26 N·m at 600°/s | Frame; the craft sees a roll disturbance |
| Gyroscopic torque from body roll | Tilt | 0.044 N·m at 200°/s | Servo |
| Pod weight offset | Tilt | 0.1 kg·cm | Servo |
| Duct moment in edgewise flow | Tilt | Unknown; probably the largest in wind | Servo |

The example uses an estimated rotor inertia of 7 × 10⁻⁶ kg·m² at 1790 rad/s, giving `H` of about 0.0125 N·m·s.

### Joint Layout

- Let two spaced ball bearings carry the axle and let the servo only turn it. Ball bearings have less play than sintered bushings.
- Join servo and axle with a flexible beam coupling. The servo's own bearings and two axle bearings make three supports, and a rigid coupling across them binds.
- That is the layout for a separate steel axle. This project's bicopter has none: its pod's printed 12 mm shaft turns in two thin ball bearings in the bulkhead, driven by the servo's horn (see [Bearings for Tilt Joints](bearings-for-tilt-joints.md)).
- Fix the axle axially with a collar against a bearing, so the servo carries no end load.
- Minimise play: backlash makes the attitude controller hunt.

## Choosing a Tilt Servo

- **Speed.** In simulated flights, results did not change between 600 and 30°/s, and the fastest tilt logged was 160°/s in a 10 m/s gust. 300°/s leaves room for sharper tuning. The simulated servo had no torque limit, play or delay.
- **Torque.** Compare the steady load with the continuous rating, not only with stall. Small servos may hold a quarter of stall torque continuously and more only for seconds.
- **Travel.** Common servos give ±60° for 1000–2000 µs. A gear pair extends this: 1.6:1 turns ±60° into ±96°, divides torque by 1.6 and adds play.
- **Supply.** High-voltage servos need their own regulator, kept off the flight controller's 5 V rail.

## Adding a Balloon

A balloon that carries most of the weight cuts hover power sharply and changes the craft's character.

- **Size the balloon for the craft, not the payload.** Thrust then lifts the payload, dropping it cannot make the craft float away, and its weight adds sideways force.
- **Keep the craft heavier than air.** At 90% buoyancy it still descends unpowered. The margin shrinks in sun (about 3.5% more lift per 10 K of gas warming) and vanishes on releasing payload if the balloon was sized to carry that too.
- **Size hardly sets the fraction.** Lift grows with diameter cubed: 80–95% buoyancy spans only 0.95–1.02 m for a 565 g craft. Trim with ballast.
- **Sideways force is limited.** At a tilt limit `θ` it is net weight × tan `θ`. At 90% buoyancy and 40° that is 0.58 N, enough to hold against about 1.6 m/s of wind. Tilting toward 90° turns spare thrust into sideways force.
- **Balloon loss is the sizing case for thrust.** Net weight rises tenfold at once, possibly at low battery voltage. A bicopter rolls only by differential thrust, so thrust margin is also control margin.
- **Reserve energy for the powered landing.** An ordinary battery failsafe set from balloon cruise power leaves too little.
- **Sideways is harder than fore-aft.** The tilt servos push only fore and aft. Moving sideways means rolling the craft, which the balloon resists: at 10° of roll a 1 m balloon pushes back with about 0.6 N·m, more than the rotors can give at hover thrust. Turn into the wind.
- **It is naturally upright.** With fixed throttle and no controller, the simulated craft settled from a 5° tilt. Height and heading still need control.
- **Stock ArduCopter cannot fly it.** See below.

### Why a Multirotor Controller Fails Near Neutral Buoyancy

Simulated with ArduCopter 4.7.3 at 90% buoyancy (0.62 N net weight) and 8 N rotors, with ideal GPS:

| Failure | Cause |
|---------|-------|
| It climbs away, by 30–90 m | Idle spin and the extra thrust used to fight the balloon in roll exceed the net weight, so zero throttle still climbs |
| It decides it has landed in mid-air and goes to ground idle | Near-zero throttle and a slow, steady descent look like being on the ground |
| It drifts 35–80 m in a 1.3 m/s draught | It moves by leaning, and the balloon prevents the lean |

Lower idle spin, a lower hover-throttle estimate and softer position gains did not fix these. The craft needs a controller that commands force directly and knows its net weight.

### Controlling a Craft That Pushes Along One Axis

Under a balloon a bicopter behaves like a car: it pushes fore and aft, and must turn to go sideways. A simulated controller built for this (`sim/bicopter/balloon_control.py`) held position in still air, after these lessons:

- **Steer by the speed of the whole craft's centre, not the sensor's.** The craft swings under the balloon about once a second, moving the sensor at about 3 cm/s. Read as drift, each swing starts a turn, and the turn starts the next swing. The craft then circles its target without end. Subtracting turn rate times the distance to the centre removes it. Without this, 0 of 9 test cases passed.
- **Lean very slightly to stop the last drift.** A turn leaves a few mm/s of sideways speed, and still air has almost no drag to stop it. A lean of under half a degree does. Without it 2 of 9 passed.
- **Turn first, then push.** Pushing during a turn brings the craft in beside its target.
- **Estimate outside force directly.** An integrator learned on one heading becomes a sideways error on the next.
- **Do not turn for small errors.** Near the target, keep the heading until the craft is about to drift out of tolerance. This matters only with imperfect sensors, where 17 of 45 flights passed with the rule and none without.
- **Steer by a predicted speed, not the reading.** The controller predicts its speed from the force it commands, and lets the readings correct it slowly (0.7 rad/s). Noisy speed readings otherwise cause needless turns, and late ones cause tips of over 40°.
- **Compare each reading with the prediction for the time it was taken.** With the delay known, 0.3 s did no harm. Guess the delay high rather than low.
- **Correct the push for pitch.** Wind leans the craft and so turns its thrust. Left out, this gives a steady position error in proportion to net weight.
- **Limit turning in the tests.** The first version met every limit on position while spinning continuously.

| Thrust-to-weight after balloon loss | Maximum payload | Balloon diameter at 90% | Power in powered landing |
|-------------------------------------|-----------------|-------------------------|--------------------------|
| 2.0 | About 180 g | 1.09 m | About 260 W |
| 1.5 | About 440 g | 1.20 m | About 400 W |
| 1.3 | About 600 g | 1.26 m | About 500 W |

The diameters are for a balloon that also carries the payload, which this project no longer does; sized for the craft alone it stays near 1.0 m. The table assumes 8 N per rotor, a 565 g craft, and a 30 g envelope at 0.9 m that grows with surface area. Battery sag can cut full-throttle thrust by up to about 30% between a full pack and the reserve voltage.

### Noticing and Surviving Balloon Loss

Lessons from a simulated burst detector and landing controller (`sim/bicopter/balloon_loss.py`); results in [Bicopter Under Its Balloon](../builds/bicopter-balloon-flight.md#losing-the-balloon).

- **The accelerometer shows a burst at once.** Under the balloon it reads 1 g. Without it, it feels only the rotors: 0.10 g empty and 0.47 g with 440 g of payload on this craft. The more payload thrust carries, the weaker the signal.
- **Smooth over about 0.1 s.** Over 0.03 s, vibration of 2 m/s² caused false alarms in 75 of 120 flights; over 0.1 s, none, for about 0.07 s more fall.
- **Point the thrust where the pod is, not where it is asked to be.** Under the balloon the pods may sit tilted 60° to push the craft along. At the burst the landing controller asks for full lift at once, and a 300 °/s servo takes 0.2–0.3 s to bring the pods upright. Meanwhile most of the thrust pushes sideways from above the centre of mass, and the craft pitched to 51° (limit 45°). No attitude gain helped, because the servo was already slewing at full rate. Scaling each rotor's thrust by the cosine of the angle between the pod's commanded and reckoned direction fixed it.

  The pod is reckoned by slewing the commands at the servo's slowest rated speed, since hobby servos report nothing. Worst lean fell to 42° at 300 °/s and 16° at 435 °/s; a stronger sideways brake (2.0, stock 1.2) then landed every case (flight-control/1, simulated).
- **Measure the thrust after the burst.** Without the balloon the accelerometer gives thrust directly, so the controller can scale its commands in 0.05 s. A controller that trusts the nominal figure asks for too little from a low battery: from 0.25–1 m, 54 of 360 landings failed, against 11 with this.
- **Balance is the craft's own lean.** The thrust must pass through the centre of mass, so a centre off the tilt axis needs a lean of offset over depth: 3.6° for 1.4 mm at 23 mm. A controller that holds the craft level instead slides at a steady speed. A deeper centre of mass makes it less sensitive.
- **Let the sideways correction keep working at speed.** It was first switched off above 1 m/s, and then weak rotors with a centre 3 mm off drifted 14–20 m.

## Yaw Gain and Thrust

Yaw comes from tilting the rotors in opposite directions, so its strength grows with thrust. A gain that suits a light craft can therefore oscillate when the same craft carries payload. At ArduCopter's default `ATC_RAT_YAW_P` of 0.3, this project's 594 g craft flew well empty, but with 250–440 g of payload it developed a 5 Hz oscillation in yaw and roll and tumbled. Halving the yaw gain alone cured it. Halving the pitch gains made the craft worse, and halving roll alone did not help.

The oscillation is too fast for ArduPilot's default 10 Hz attitude log, where it looks like growing rates with a steady angle. Set `LOG_BITMASK` bit 0 (fast attitude) to see it.

## Configuration

| Parameter | Value | Unit | Notes |
|-----------|-------|------|-------|
| `FRAME_CLASS` | 10 | enum | ArduCopter bicopter frame |
| `ATC_RAT_YAW_P` | 0.15 | — | Half the default; needed with payload. Simulated only |
| `ATC_RAT_YAW_I` | 0.01 | — | Scaled with P |
| Tilt servo `SERVOn_MIN`, `SERVOn_MAX` | 1167, 1833 | µs | ±40° on a servo with ±60° at 1000–2000 µs |

## Related Concepts

- [Bicopter Airframe](../builds/bicopter-airframe.md) — this project's choices and their reasons
- [Rotor Configurations](rotor-configurations.md) — bicopters among other layouts
- [Motor Mixing](../flight-controller-software/ardupilot/motor-mixing.md) — ArduPilot frame classes
- [Flight Simulation](../flight-simulation/flight-simulation.md) — flying a custom craft in simulation
- [Propulsion System Design](../propulsion/propulsion-system-design.md) — thrust-to-weight and system matching
- [Fan Shroud Simulation Investigation](../builds/shroud-simulation.md) — what a duct costs and saves

## Sources

- Simulated flights with `sim/bicopter/mission.py` — 2026-12-15
- [Bicopter simulation notes](../../../../sim/bicopter/README.md) — 2026-12-15
- Project design notes, `CAD/bicopter/PLAN.md` before it became a specification (git commit `cbbb934`) — 2026-12-15
- Store iteration `bicopter/airframe/7`, servo-speed sweep (local database, not in git) — cited from the design notes, 2026-12-15

<!-- linted: 2026-12-27 -->
