# Bicopter build phase

Wiring, bench tests and build order for the airframe in [PLAN.md](PLAN.md). **Deferred:** nothing here starts until a person selects a complete candidate airframe. Development before that is virtual.

Written for an earlier layout with a carbon boom. The ESCs have since moved from the boom to the pods, so battery and signal leads cross the tilt axis instead of the motor's phase wires. Revise the wiring and service loop for the selected airframe before using them.

## Electrical

```
 4S 1550 ─ XT60 ─ power module ─┬─ 5.3 V ─ Navio2 + Pi
                                ├─ 16 AWG pair ─ cap ─ ESC R ─ 3 phase wires ─ motor R
                                ├─ 16 AWG pair ─ cap ─ ESC L ─ 3 phase wires ─ motor L
                                └─ servo BEC (8.2 V) ─ servo R, servo L power and ground
 Navio2 rail: ESC signals (ch 1, 2), servo signals and ground (ch 3, 4); no BEC on the rail, its + pins unused
 Navio2 serial: external GPS
```

| Item | Choice | Reason |
|------|--------|--------|
| Power module | Navio2's, 60 A current sense, 5.3 V / 2.25 A out | Powers the Pi and Navio2. Peak current is about 2 × 30 A, at the module's limit; hover is about 10.5 A without balloon, about 1.5 A with it, and about 27 A in a powered landing at full payload after balloon loss (R15) |
| ESCs | Two single 35 A BLHeli_32 or AM32 ESCs, PWM protocol; model to come from the owner | The Navio2 outputs analog PWM only |
| ESC capacitor | One low-ESR capacitor (about 470 µF, 35 V) at each ESC | Battery leads are about 150 mm long |
| Wire | 16 AWG battery leads, 18 AWG phase wires, silicone insulation | Flexes in the tilt service loop, which needs room for ±95° without rubbing |
| Servo supply | Dedicated adjustable switching BEC: 4S input (16.8 V full), 3 A continuous or more, about 10 g, set to 8.2 V | The servo's maximum is 8.4 V, so 8.2 V leaves room for error; 7.4 V would still meet R4 but with less torque and speed to spare. A separate supply keeps servo current spikes off the Pi |
| Compass | Navio2's onboard compass | Interference is measured in V8 |
| Receiver | In the enclosure, antennas clear of the ducts | |
| First power-up | Through a smoke stopper, props off | |
| Low-battery failsafe | Set to keep the R16 reserve | Set from the no-balloon power, not the balloon cruise power |

### Servo wiring

| Servo wire (KST colours) | Connects to |
|--------------------------|-------------|
| Orange, signal | Navio2 signal pin, channel 3 (right) or 4 (left) |
| Red, power | BEC +, never the Navio2 |
| Brown, ground | BEC − and a Navio2 ground pin; the signal needs the shared ground |

The + pins of the Navio2's servo rail are joined and can feed the Navio2 and the Pi, which take 4.8–5.3 V ([Emlid](https://docs.emlid.com/navio2/hardware-setup)); 8.2 V there could destroy both. Take the red pin out of every servo plug that goes into the Navio2.

Before a servo is connected, power the BEC alone from the battery and check its voltage and polarity with a meter. Then, with the servo plugs in the Navio2, check that the rail's + pins do not carry the BEC's voltage.

ArduCopter's tune (flights without the balloon) assumes ±40° of tilt at full output. Set it with `SERVO3_MIN` and `SERVO4_MIN` about 1167 and `_MAX` about 1833.

## Bought parts for the joint

| Item | Choice |
|------|--------|
| Axle | 4 mm hardened, ground, chrome-plated linear shaft (h6). Cut with an abrasive wheel; grind flats for the clamps |
| Bearings | Two 6701ZZ ball bearings (12 × 18 × 4 mm) per joint, on the pod's shaft |
| Servo | KST X08 Plus, the version with a flange and four screws parallel to the shaft. Order one and run V7 before ordering the second |
| Coupling | 4 mm aluminium beam coupling, 12.7 × 19.1 mm; its hub clamps on the servo's 15-tooth, 3.9 mm spline. Blue threadlocker on clamp screws |

## Bench verification

| Step | Check | Pass |
|------|-------|------|
| V1 | Weigh the parts; update `params.py` and `estimates.json`; run `craft.py` and `sim/bicopter/check.py` | R0 projected; thrust-to-weight at least 2; all tests pass |
| V2 | Thrust-stand one motor and prop with the v3 duct, then with an open prop on the same motor: thrust and current over the throttle range, on a full pack and at the reserve voltage; set `FLIGHT.max_thrust_N` in `params.py` | Same as V1 with measured thrust; record the duct's power saving at equal thrust against the CFD lower bound (5%); record full-throttle thrust at reserve voltage for R15 |
| V7 | One joint on its block with the rotor spinning, servo commanded through ±60°; then at hover throttle with a box fan blowing edgewise across the duct. Log servo current and tilt speed | No binding; play not felt by hand; servo current below a third of its stall current and, with the fan, within its continuous load; R4 met; servo not hot |
| V8 | Electrical, props off, through a smoke stopper: power module voltage and current readings, servo BEC voltage and polarity before a servo is connected, no BEC voltage on the Navio2 rail, servo signal level, ESC direction, compass interference (ArduPilot `compassmot`) | Readings match a meter; servo supply 8.2 V and never above 8.4 V; signal high 3.3–5 V; compass interference under 30% at full throttle |
| V9 | Bifilar pendulum for inertia; compare with `craft.json` | Re-run V6 |
| V10 | Tethered hover | Stable in stock ArduCopter `FRAME_CLASS` 10 |
| V11 | Balloon craft, in SITL with the thrust from V2: release the balloon partway through a flight with payload attached. Repeat with heavier payloads | The craft detects the loss, holds attitude and lands. The heaviest payload that passes is the payload rating; R15's ratio follows from it |

## Order

1. Order one servo, axle stock, bearings, couplings and servo BEC.
2. V1, V2.
3. Print one pod and joint; V7. This is the riskiest part.
4. Frame, enclosure, battery floor, landing gear; repeat V3–V6 with measured values.
5. Wiring; V8.
6. Assemble; V9, V10.
7. Later: balloon mount and load hook; V11.

If V7 shows too little servo torque, the fallback is the KST X12-508 (20 g each). It adds about 22 g, which the mass limit does not allow at present.
