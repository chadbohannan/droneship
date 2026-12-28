# Tilting bicopter simulation

Physics model of a wingless two-rotor craft with a tilt servo on each rotor, an optional helium balloon above and an optional load hung below. It runs as an ArduPilot SITL JSON backend for ArduCopter's bicopter frame (`FRAME_CLASS` 10), and standalone for checks.

The propulsion comes from the [test-bench build](../../wiki/wiki/articles/builds/droneship-test-bench.md). The craft is not described here: `CAD/bicopter/craft.py` writes it to `CAD/bicopter/craft.json` from the CAD parts that the layout check weighs, and from `FLIGHT` in `CAD/bicopter/params.py`. How far its estimates may be off is in `CAD/bicopter/estimates.json`.

## Files

| File | Job |
|------|-----|
| `bicopter.json` | What surrounds the craft: air, wind, balloon, load; `craft` names the craft file |
| `flights.py` | Several flights at once, scored against the craft requirements (`flights.json`) |
| `model.py` | Rigid-body physics |
| `check.py` | Mass budget, control authority, open-loop sign and equilibrium tests |
| `backend.py` | UDP JSON backend for ArduPilot SITL |
| `bicopter.parm` | ArduCopter parameters for the bicopter frame |
| `sitl.sh` | One scripted flight: backend, ArduCopter and `fly.py`, then cleanup |
| `fly.py` | MAVLink flight script: GUIDED, arm, take off, hover, 5 m north and back, land; writes CSV |
| `corners.py` | One ArduPilot tune at 14 corners of the actuator estimates (both ends of the actuators' speed, by thrust, rotor inertia, and servo play), each in a 1.3 m/s draught with a 90° turn (`fly.py --turn`). `--only CORNER`, `--parm NAME=VALUE`; about 50 s with `SPEEDUP=4` |
| `mission.py` | Flies a set of cases (`mission.json`) with the balloon, bursts it, and lands on the rotors, over payload, thrust and wind |
| `balloon_control.py` | A controller for flight under the balloon, with its tests; physics model only, no ArduPilot |
| `balloon_loss.py` | Notices a balloon burst, changes to a landing controller and lands, with its tests; physics model only |
| `balloon_flights.py` | The craft-wide check of both controllers on the CAD's craft: holding in a draught from four sides, and landing after a burst. About 1 min |
| `summarize.py` | Per-phase position error, altitude, attitude and throttle from a `fly.py` CSV |

## Check a configuration

Override any parameter with `--set key=json`:

```
./check.py bicopter.json
./check.py bicopter.json --set balloon.diameter_m=0.9 --set load.mass_kg=0.1
```

## Fly it in SITL

### Install (no sudo needed)

ArduPilot's `install-prereqs-ubuntu.sh` needs sudo. A user-space build works with the system compiler and a `uv` virtualenv:

```
cd ~/workspace
git clone --depth 1 --branch Copter-4.7.3 --recurse-submodules --shallow-submodules https://github.com/ArduPilot/ardupilot.git
uv venv ardupilot-venv --python 3.12
VIRTUAL_ENV=~/workspace/ardupilot-venv uv pip install "empy==3.3.4" pexpect future pymavlink MAVProxy lxml numpy
cd ardupilot && source ~/workspace/ardupilot-venv/bin/activate
./waf configure --board sitl && ./waf copter
```

The build takes about 1.5 minutes on 16 cores and produces `build/sitl/bin/arducopter`.

### The tune

The controllers' gains are design values in `CAD/bicopter/params.py`: `TUNE_AP`, ArduPilot parameters that `flights.py` writes to a parm file loaded after ArduCopter's copter defaults and `bicopter.parm`; `TUNE_HOLD` and `TUNE_LAND`, over `balloon_control.GAINS` and `balloon_loss.GAINS`, which `balloon_flights.py` flies. So an iteration's trial varies one as any other value: `./tool try $R stiffer --set TUNE_AP.ATC_RAT_RLL_P=0.1`. Only names already in the dicts can be set. To explore without editing `params.py`, `flights.py --parm NAME=VALUE` lays an ArduPilot parameter over `TUNE_AP`, and `balloon_flights.py --gain hold:NAME=VALUE` or `--gain land:NAME=VALUE` a gain over `TUNE_HOLD` or `TUNE_LAND`; both also take `--set KEY=JSON` for the craft's own values, such as `rotors.motor_time_constant_s` or `tilt.rate_deg_s`. Runs started at once each lock their own SITL instances (`/tmp/droneship-sitl-UID`), so sweeps can run side by side; each lane is a `realtime` job of the store server's scheduler (`report/jobs.py`), served before solves and balloon cases. `flights.json` reports `rotor_W_mean` over the holds and `balloon.json` `hold_rotor_W_mean` over each whole hold flight, both rotors' shaft power, for scoring a tune's energy.

### Run a scripted flight

```
INSTANCE=0 ./sitl.sh /path/to/run_dir [key=json overrides...]
./summarize.py /path/to/run_dir/flight.csv
```

`sitl.sh` takes `ARDUPILOT`, `PYTHON`, `INSTANCE` (shifts ports to 5760+10N and 9002+10N, for runs in parallel; SITL ignores SIGTERM, so the script force-kills it on exit), `EXTRA_PARM` and `SPEEDUP`. ArduPilot's own log is in `run_dir/logs/`.

SITL waits for the physics at each step, so a busy machine makes a flight slower, not different. If `backend.py` is paused for over 1 s, SITL asks again; the backend answers a frame once, since a second answer would leave every later sensor message a step late (`report/test_sim.py`). `flights.py` also scores `wobble_deg_worst`, the swing about the trend in a hold's last 5 s: it repeats to about 0.02° and grows before control is lost.

`fly.py` keeps simulated time, so `SPEEDUP=5` gives the same flight sooner: the physics takes about a quarter of a core per flight in real time.

### Fly the mission with balloon loss

```
./mission.py mission.json --out results/mission
```

The 82 flights take under 10 minutes on 16 cores. `fly.py --release-ch 9` raises output 9, and the backend then bursts the balloon (`balloon.release_ch`): gas, lift and drag go, the envelope stays. The balloon carries 90% of the craft without payload; the published results are from before 2026-12-16, when it was sized for the payload too. The cases use half the default yaw gain, without which the craft tumbles when it carries payload. Results: [Bicopter Under Its Balloon](../../wiki/wiki/articles/builds/bicopter-balloon-flight.md#simulated-balloon-loss).

### Fly the balloon controller

```
./balloon_control.py                          # nine cases in still air, about 20 s; exits 1 if any fails
./balloon_control.py --wind 0 1.3 --tilt 60   # with a draught and the relaxed tilt range
./balloon_control.py --sensors small --seeds 5   # with sensor errors, five random sets per case; or --sensors large
./balloon_control.py --sensors small --error position=0.04 --told-delay 0.1   # one error changed, and a delay told wrongly
./balloon_control.py --gain stray=0           # with another value for a gain, here without the rule that avoids small turns
```

Results: [Bicopter Under Its Balloon](../../wiki/wiki/articles/builds/bicopter-balloon-flight.md#balloon-flight-controller).

### Lose the balloon under that controller

```
./balloon_loss.py                             # 72 bursts at 10 m and 60 flights without one, about 1 min; exits 1 if any fails
./balloon_loss.py --height 10 1 0.5 --wind 0 1.3 --tilt 60 --sensors small   # other heights, a draught and sensor errors
./balloon_loss.py --height 1 --off 2 2        # centre of mass 2 mm ahead and right of where the controllers are told
./balloon_loss.py --height 1 --react 0.5      # change over 0.5 s after the burst instead of by the detector
```

Results: [Bicopter Under Its Balloon](../../wiki/wiki/articles/builds/bicopter-balloon-flight.md#losing-the-balloon).

The bicopter reports `MAV_TYPE_VTOL_DUOROTOR`, so pymavlink guesses Plane mode numbers; `fly.py` uses Copter's numbers (GUIDED 4, LAND 9) directly.

### Animate a flight

```
python3 sim/bicopter/balloon_flights.py --out DIR/balloon.json --logs DIR/flights --log "hold:empty:from south" --log burst:125:ahead:10.0
python3 sim/bicopter/animate.py figures DIR/anim DIR/flights               # every log in the folder
python3 sim/bicopter/animate.py figures DIR/anim results/balloon-control/buoyancy-85.csv
```

`balloon_flights.py --log` keeps the log of a flight it flies (at 50 Hz, with a `.json` saying what it is); the craft workflow keeps a 125 g
hold in a draught and a burst at 10 m. `animate.py` flies nothing: it draws logs, so a GIF shows the very flight its criteria came from.

**Airflow pictures.** `python3 sim/bicopter/flow.py figures DIR/flow` draws the air speed round the whole craft in hover on two planes
(`flow_end.png`, through both rotor axes; `flow_side.png`, through one along the tilt axis) from an OpenFOAM solve of the half craft
(`sim/flow3d.py --craft`). The solve is kept in `sim/results/craftflow_<key>`, the key a hash of the craft's surfaces, the config, flow3d's settings and
`flow3d.SOLVE_VERSION`, so it runs again (about two hours on 12 cores) only when the shape or the solver changes: raise
`SOLVE_VERSION` with any change to how a case is meshed or solved. Parts are drawn from the solver's own wall faces cut by the
plane (black), grey only inside a closed outline of them, so the picture shows the craft exactly as it was meshed. It is a project check, so every report shows it.
It also draws a log `balloon_control.py` or `balloon_loss.py` wrote with `--out`. Each GIF gets an evidence file beside it, for the
iteration report's web view (a figure block whose `path` ends in `.gif`; the PDF shows its first frame). The craft is posed by its
attitude and each duct's servo angle as the model had it (the logs' `servo_r_deg`, `servo_l_deg`). A burst landing also plots the sink
rate against its touchdown limit. About 35 s for the two flights the workflow keeps. The drawing is `report/flightgif.py`, shared by any
craft; this file holds only the bicopter's shape and strips. An animation illustrates; the criteria are the numbers.

## Model

- **Rigid body.** `components` with their own inertias (or boxes, with `size_m`). The balloon adds its gas and skin mass, buoyancy at its centre, sphere drag, and an added air mass (half the displaced air) that has inertia but no weight. The state is integrated about the inertial centre that includes the added mass.
- **Rotors.** Thrust `T = k ω²` with `k` from `max_thrust_N` and `max_omega_rad_s`, a first-order motor lag, reaction torque `torque_to_thrust_m × T` along the rotor axis, and gyroscopic torque from tilting and body rotation.
- **Tilt servos.** PWM 1500 is vertical and 1000–2000 maps to ±`max_deg`, rate-limited at `rate_deg_s`. With `sign` 1, PWM above 1500 tilts the rotor aft. Two imperfections of the joint, both 0 unless the craft sets them (`FLIGHT` in `params.py`): the servo leaves an error within half of `deadband_deg` alone (friction widens a servo's dead band), and the pod moves only when the servo reaches an end of `backlash_deg`, the free play between them. The thrust and the logs follow the pod.
- **Ground.** The craft rests level on `gear_pos_m`, or on the load if it hangs lower, until net force lifts it.
- **Outputs.** Gyro and specific force at `imu_pos_m`, IMU position and velocity, Euler attitude.

Not modelled: a swinging load (it is rigid), balloon tether dynamics, blade flapping, rotor wake on the balloon, ground effect, battery sag.

## Findings so far

From `check.py` with the masses estimated in early December 2026 (577 g without balloon), before the craft came from the CAD:

| Case | Net weight | Hover throttle | Rotation centre below tilt axis | Notes |
|------|-----------|----------------|--------------------------------|-------|
| No balloon | 5.66 N | 0.60 | +33 mm | Thrust-to-weight 2.8; aft tilt pitches nose up |
| 0.9 m balloon, 100 g load at 0.3 m | 2.98 N | 0.43 | −147 mm | Pitch from tilt reversed; holds position to about 3.6 m/s wind |
| 0.9 m balloon, 300 g load at 0.6 m | 4.94 N | 0.56 | +2 mm | Tilt gives almost pure horizontal force; balloon holds pitch; about 4.7 m/s wind |
| 1.2 m balloon, no load | Negative | — | −406 mm | Floats; needs ballast |

The balloon moves the rotation centre up. When it rises above the rotors, tilting the rotors aft pitches the nose down, the opposite of the no-balloon craft. Placing the rotation centre at the tilt axis, by choosing the load mass and hang length, decouples tilt from pitch.

## SITL Results

ArduCopter 4.7.3, `FRAME_CLASS` 10, default `copter.parm` gains, no wind. The no-balloon rows compare the earlier lumped 566 g masses with the redesigned 577 g airframe; the balloon runs used the earlier masses. `fly.py` sequence: take off to 5 m, hover 10 s, fly 5 m north, hold 10 s, return, hold 10 s, land. "Settled error" is the largest horizontal error in the last 3 s of a hold.

| Case | Hover settled error | North hold settled error | Return settled error | Max roll / pitch in moves | Landing |
|------|---------------------|--------------------------|----------------------|---------------------------|---------|
| No balloon, earlier masses | 0.04 m | 0.03 m | 0.05 m | 19° / 21° | Landed and disarmed |
| No balloon, redesigned airframe | 0.04 m | 0.02 m | 0.03 m | 19° / 22° | Landed and disarmed |
| 0.9 m balloon, 100 g load at 0.3 m | 0.14 m | 3.41 m (overshot to 8.4 m) | 2.63 m | 9° / 10° | Not disarmed within 60 s |
| Same, tilt outputs swapped and reversed | 3.89 m | 3.07 m | 9.06 m | 9° / 5° | Drifted 28 m; climbed to 17 m |
| 0.9 m balloon, 300 g load at 0.6 m | 0.12 m | 3.33 m (overshot to 8.3 m) | 2.72 m | 10° / 9° | Not disarmed within 60 s |

Findings:

1. **Without a balloon, stock ArduCopter flies the bicopter well** on default gains.
2. **With a balloon, it hovers but cannot station-keep.** Moves overshoot by about 3 m and keep oscillating. ArduCopter translates by leaning, and the balloon's righting moment and inertia resist leaning, so the tilt mostly acts as a horizontal force that the position loop is not tuned for.
3. **Flipping the tilt outputs is wrong.** It reversed the direction of the horizontal force from tilt, which dominates the weak pitch moment, so the position loop diverged. In that run, ArduCopter also saturated differential thrust fighting the balloon's roll righting moment; one motor alone then exceeded the net weight, and the craft climbed while collective throttle read zero.
4. **Moving the rotation centre to the tilt axis did not help ArduCopter**; position control behaved the same as with the light load.

Lower position-controller gains did not fix the balloon cases. `balloon_control.py` is the force-commanding controller that replaces them in simulation.

**When craft.json is out of date.** `craft.json`'s `made_from` hashes the part scripts, the code that makes it, and only the values of `params.py` in `craft.PARAMS_USED`. So `flights.py` refuses an old craft after a change to its mass, geometry or flight figures, but not after a change to, say, a landing speed. Under the step cache's trace, `craft.py` stops if it read a value of `params.py` that the list leaves out.
