#!/usr/bin/env python3
"""Controller for flight under the balloon, flown on the physics model alone (no ArduPilot).

    ./balloon_control.py [--out FOLDER] [--wind N E] [--tilt DEG] [--sensors small --seeds 5]

The balloon keeps the craft upright, so the controller commands force and heading and leaves the attitude alone, but for damping and a slight lean:
  height    thrust, about the net weight it was told; an integrator finds the rest
  position  a force along the craft's fore-aft axis, from tilting both rotors together
  sideways  a lean of under half a degree, from uneven thrust, to stop a slow drift
  heading   turns that axis to the force wanted, nose or tail first, by tilting the rotors apart
It knows the craft only through `Known`, so a flight with another payload, thrust or buoyancy tests what it must find out itself.
Position, speed and attitude are the model's own unless --sensors adds errors. It does not fly a craft without its balloon.
"""
import argparse
import csv
import json
import math
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mission import PAYLOAD_HANG_M, balloon
from jobs import cores, lease  # noqa: E402 - report/, on the path through mission's flights
from model import Bicopter, load_params, quat_to_euler

COLUMNS = "t_s phase to_north to_east to_down north east down roll_deg pitch_deg yaw_deg throttle_r throttle_l tilt_r tilt_l servo_r_deg servo_l_deg".split()
"""A log's columns. tilt_r, tilt_l: the tilt commands, -1 to 1; servo_r_deg, servo_l_deg: where the model's servos are, which lags them."""
RATE = 100                 # Hz, control
STEPS = 5                  # physics steps in each control period
GAINS = dict(height=0.4, climb=1.5, climb_i=0.5, climb_max=0.5, sink_max=0.3,
             pos=0.25, vel=0.8, speed_max=0.5, swing=0.05,
             yaw=0.8, yaw_rate=2.0, yaw_rate_max=0.6, turn_force=0.02, turn_stop=0.006, aligned=0.05, travel=0.3, stray=0.07, look=1.0,
             observe=0.7, lean_share=0.2, roll_damp=0.12)
# what each flight must do, set before the gains were tuned; turned_deg was added when the first flights met the rest but kept spinning
LIMITS = {"hold_m": 0.1, "height_m": 0.1, "overshoot_m": 0.5, "touchdown_m_s": 0.5, "tip_deg": 20, "turned_deg": 30}


@dataclass
class Known:
    """What the controller is told of the craft."""
    net_weight_N: float
    moved_mass_kg: float       # with the air that moves along with the balloon
    yaw_inertia: float
    max_thrust_N: float
    arm_m: float
    tilt_max: float
    righting_Nm: float         # the balloon's, per radian of lean
    delay_s: float             # of the position and speed readings
    centre_up_m: float         # from the position sensor up to the centre of the moved mass


def known(p, delay_s=0.0):
    c = Bicopter(p)
    return Known(c.net_weight_N(), c.inertial_mass, c.inertia[2, 2], p["rotors"]["max_thrust_N"], p["rotors"]["right"]["pos_m"][1], math.radians(p["tilt"]["max_deg"]), c.buoyancy_N * (c.cog[2] - c.balloon_pos[2]), delay_s,
                 float(c.imu_pos[2] - c.cin[2]))


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class BalloonController:
    def __init__(self, k, **gains):
        self.k, self.g = k, {**GAINS, **gains}
        self.lift_i, self.heading, self.turning = 0.0, None, False
        self.speed, self.outside, self.along, self.lift = None, np.zeros(3), 0.0, k.net_weight_N

    def step(self, pos, vel, euler, gyro, target, dt, sink=None):
        """(throttle right, left, tilt right, left) for a target [north, east, down]. With `sink`, descend at that speed instead."""
        k, g, yaw = self.k, self.g, euler[2]
        ahead, right = np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])
        # speed: predicted from the force the rotors were told to give, and corrected slowly by the readings, which are noisy and
        # late. Each reading is compared with the prediction for the time it was taken. `outside` is what else pushes the craft.
        # It is the speed of the centre of craft and balloon: the craft swings under the balloon, and steering by its own speed
        # takes each swing for a drift, and the turns it then makes keep the swing going
        if self.speed is None:
            self.speed, self.heading = np.array(vel, float), yaw
            self.past = deque(maxlen=round(k.delay_s / dt) + 1)
        self.past.append((self.speed.copy(), k.centre_up_m * (right * gyro[0] - ahead * gyro[1])))
        then, swing = self.past[0]
        miss = np.array(vel, float) - then
        miss[:2] += swing
        level = ahead * (self.along - self.lift * math.sin(euler[1])) + right * self.lift * math.sin(euler[0])
        given = np.array([*level, k.net_weight_N - self.lift])
        self.speed += ((given + self.outside) / k.moved_mass_kg + 2 * g["observe"] * miss) * dt
        self.outside += k.moved_mass_kg * g["observe"] ** 2 * miss * dt
        pos, vel, outside = pos + self.speed * k.delay_s, self.speed[:2], self.outside[:2]
        # height
        climb = min(max(g["height"] * (pos[2] - target[2]), -g["sink_max"]), g["climb_max"]) if sink is None else -sink
        error = climb + self.speed[2]
        lift = k.net_weight_N + k.moved_mass_kg * (g["climb"] * error + self.lift_i)
        if 0.2 * k.net_weight_N < lift < 1.6 * k.max_thrust_N:
            self.lift_i += g["climb_i"] * error * dt
        self.lift = lift = min(max(lift, 0.2 * k.net_weight_N), 1.6 * k.max_thrust_N)
        # position: the force wanted, over ground
        want = g["pos"] * (np.array(target[:2]) - pos[:2])
        want *= min(1.0, g["speed_max"] / max(np.linalg.norm(want), 1e-9))
        brake = -k.moved_mass_kg * g["vel"] * vel - outside
        force = brake + k.moved_mass_kg * g["vel"] * want
        # heading: the axis towards the force, by the shorter turn. A turn starts when the force wanted sideways matters and ends
        # when the axis is there or little force is left to turn for
        # Near the target it keeps its heading until it is about to drift out of `stray`, or is pushed sideways. This makes no
        # difference with ideal sensors; with sensor errors it saves turns after errors that are not there
        error = np.array(target[:2]) - pos[:2]
        near = (np.linalg.norm(error) < 2 * g["stray"] and abs(float((error - g["look"] * vel) @ right)) < g["stray"]
                and abs(float(outside @ right)) < g["turn_force"])
        if not near and abs(float(force @ right)) > g["turn_force"]:
            self.turning = True
        if self.turning:
            turn = wrap(math.atan2(force[1], force[0]) - yaw)
            turn = turn if abs(turn) <= math.pi / 2 else wrap(turn + math.pi)
            self.heading = yaw + turn
            self.turning = abs(turn) > g["aligned"]
            if abs(float(force @ right)) < g["turn_stop"]:       # little left to correct: stay, or it would chase centimetres for ever
                self.heading, self.turning = yaw, False
        # it travels only along a settled axis, so that it arrives in line with the target; while turning it just brakes
        along = float((brake if abs(wrap(self.heading - yaw)) > g["travel"] else force) @ ahead) + lift * math.sin(euler[1])   # and what the thrust loses to pitch
        most = 0.8 * lift * math.tan(k.tilt_max)         # leaves some tilt for turning
        self.along = along = min(max(along, -most), most)
        along += g["swing"] * gyro[1]
        rate = min(max(g["yaw"] * wrap(self.heading - yaw), -g["yaw_rate_max"]), g["yaw_rate_max"])
        yaw_moment = k.yaw_inertia * g["yaw_rate"] * (rate - gyro[2])
        # sideways: a lean of under half a degree against the balloon, from uneven thrust. Too weak to travel by, but it stops the
        # few mm/s left after a turn, which would otherwise carry the craft off in still air until it has to turn again
        lean_most = g["lean_share"] * lift * k.arm_m
        roll_moment = min(max(float(force @ right) / lift * k.righting_Nm, -lean_most), lean_most) - g["roll_damp"] * gyro[0]
        out = []
        for side in (1, -1):   # right, left
            f = along / 2 - side * yaw_moment / (2 * k.arm_m)
            up = max(lift / 2 - side * roll_moment / (2 * k.arm_m), 0.02)
            tilt = min(max(math.atan2(-f, up), -k.tilt_max), k.tilt_max)
            out.append((math.sqrt(min(up / math.cos(tilt) / k.max_thrust_N, 1.0)), tilt / k.tilt_max))
        (tr, ar), (tl, al) = out
        return tr, tl, ar, al


# errors of what the controller is given: position m (wanders over about 5 s), speed m/s, attitude deg, turn rate deg/s (these
# three are noise at each control step), delay of position and speed in s. Estimates, not figures of any real sensor
ERRORS = ("position", "speed", "attitude", "turn_rate", "delay")
SENSORS = {"ideal": (0, 0, 0, 0, 0), "small": (0.02, 0.02, 0.2, 0.2, 0.05), "large": (0.05, 0.05, 0.5, 0.5, 0.10)}


class Sensors:
    def __init__(self, errors, seed):
        self.errors, self.rng, self.wander = errors, np.random.default_rng(seed), np.zeros(3)
        self.kept = deque(maxlen=round(errors[4] * RATE) + 1)

    def read(self, pos, vel, euler, gyro):
        e, noise = self.errors, lambda size: self.rng.normal(0, size, 3)
        fade = math.exp(-1 / (5 * RATE))
        self.wander = fade * self.wander + noise(e[0] * math.sqrt(1 - fade ** 2))
        self.kept.append((pos + self.wander, vel + noise(e[1])))
        return *self.kept[0], np.array(euler) + noise(math.radians(e[2])), gyro + noise(math.radians(e[3]))


PLAN = [("climb", (0, 0, -10), 40), ("hover", (0, 0, -10), 30), ("north", (5, 0, -10), 60), ("east", (5, 5, -10), 60), ("back", (0, 0, -10), 60)]


def servos(craft):
    """The pods' tilt, right then left, in degrees: what the log's servo columns hold. It is what the thrust follows; with free
    play in the joint (the craft's tilt backlash_deg) the servo's own output differs from it by up to half the play."""
    return tuple(math.degrees(craft.tilt[n]) for n in craft.rotor_names)


def fly(p, k, sensors="ideal", seed=1, **gains):
    """One flight of PLAN and a landing. Returns the log's rows, as COLUMNS names them."""
    craft, control, rows = Bicopter(p), BalloonController(k, **gains), []
    rot, dt, sense = p["rotors"], 1 / RATE, Sensors(SENSORS[sensors] if isinstance(sensors, str) else sensors, seed)
    start = craft.imu_state()[0]

    def tick(phase, target, sink=None):
        pos, vel = craft.imu_state()
        euler = quat_to_euler(craft.q)
        tr, tl, ar, al = control.step(*sense.read(pos - start, vel, euler, craft.omega), target, dt, sink)
        pwm = [0] * 16
        for name, thr, tilt in (("right", tr, ar), ("left", tl, al)):
            pwm[rot[name]["throttle_ch"] - 1], pwm[rot[name]["tilt_ch"] - 1] = round(1000 + 1000 * thr), round(1500 + 500 * tilt)
        rows.append((craft.time, phase, *target, *(pos - start), *(math.degrees(a) for a in euler), tr, tl, ar, al, *servos(craft)))
        for _ in range(STEPS):
            craft.step(pwm, dt / STEPS)

    for phase, target, seconds in PLAN:
        for _ in range(seconds * RATE):
            tick(phase, target)
    for _ in range(90 * RATE):
        tick("land", (0, 0, 0), 0.25)
        if craft.on_ground:
            break
    return rows, craft


def score(rows, craft):
    d, at = {}, {}
    for r in rows:
        at.setdefault(r[1], []).append(r)
    off = lambda r: math.hypot(r[5] - r[2], r[6] - r[3])  # noqa: E731
    holds = [r for n in ("hover", "north", "east", "back") for r in at[n][-5 * RATE:]]
    d["hold_m"] = max(map(off, holds))
    d["height_m"] = max(abs(r[7] - r[4]) for r in holds)
    over, last = 0.0, np.zeros(2)
    for n in ("north", "east", "back"):                   # past the target, along the way there
        goal = np.array(at[n][0][2:4], float)
        way = (goal - last) / np.linalg.norm(goal - last)
        over, last = max(over, max(float((np.array(r[5:7]) - goal) @ way) for r in at[n])), goal
    d["overshoot_m"] = over
    d["touchdown_m_s"] = craft.touchdown_m_s if craft.touchdown_m_s is not None else math.inf
    d["tip_deg"] = max(max(abs(r[8]), abs(r[9])) for r in rows)
    d["landed_off_m"] = off(rows[-1])
    d["turned_deg"] = max(sum(abs(math.degrees(wrap(math.radians(b[10] - a[10])))) for a, b in zip(at[n][-15 * RATE:], at[n][-15 * RATE + 1:])) for n in ("hover", "north", "east", "back"))
    d["failed"] = [n for n, most in LIMITS.items() if not d[n] <= most]
    d["rotor_W"] = (craft.energy["rotor_J"] + craft.energy["spinup_J"]) / craft.time   # both rotors' shaft power, over the whole flight
    return d


SETS = []   # KEY=JSON overrides of bicopter.json, as flights.py --set; balloon_flights.py sets them in each worker


def params(payload_g=0, told_payload_g=None, thrust=1.0, buoyancy=None, wind=(0, 0), tilt_deg=None):
    """(the craft flown, the craft the controller is told). The balloon carries mission.BUOYANCY, or `buoyancy`, of the craft; the rotors lift the payload."""
    told = payload_g if told_payload_g is None else told_payload_g
    base = load_params(Path(__file__).resolve().parent / "bicopter.json", SETS)
    d, envelope = balloon(base)
    out = []
    for grams in (payload_g, told):
        p = json.loads(json.dumps(base))
        p["load"].update(mass_kg=grams / 1000, hang_m=PAYLOAD_HANG_M)
        p["balloon"].update(diameter_m=d, envelope_mass_kg=envelope)
        out.append(p)
    if tilt_deg:
        for p in out:
            p["tilt"]["max_deg"] = tilt_deg
    if buoyancy:
        out[0]["balloon"]["diameter_m"] *= (buoyancy / 0.9) ** (1 / 3)
    out[0]["rotors"]["max_thrust_N"] *= thrust
    out[0]["wind"]["ned_m_s"] = [*wind, 0]
    return out


CASES = {"as told, empty": {}, "as told, 125 g": {"payload_g": 125}, "as told, 250 g": {"payload_g": 250},
         "25 g more than told": {"payload_g": 150, "told_payload_g": 125}, "25 g less than told": {"payload_g": 100, "told_payload_g": 125},
         "thrust 6 N, told 8": {"payload_g": 125, "thrust": 0.75}, "thrust 10 N, told 8": {"payload_g": 125, "thrust": 1.25},
         "buoyancy 85%": {"payload_g": 125, "buoyancy": 0.85}, "buoyancy 95%": {"payload_g": 125, "buoyancy": 0.95}}


def leased(job):
    """flight(job) holding a core from the machine's scheduler: a core a case, so flight lanes get in between (report/jobs.py)."""
    with lease(1):
        return flight(job)


def flight(job):
    case, wind, tilt_deg, sensors, seed, gains, told_delay = job
    real, told = params(**case, wind=wind, tilt_deg=tilt_deg)
    rows, craft = fly(real, known(told, sensors[4] if told_delay is None else told_delay), sensors, seed, **gains)
    return rows, score(rows, craft)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="folder for each flight's CSV and summary.json")
    ap.add_argument("--wind", nargs=2, type=float, default=(0, 0), metavar=("N", "E"), help="m/s, still air by default")
    ap.add_argument("--tilt", type=float, metavar="DEG", help="tilt limit, bicopter.json's by default")
    ap.add_argument("--sensors", choices=SENSORS, default="ideal", help="errors of position, speed and attitude")
    ap.add_argument("--error", action="append", default=[], metavar="NAME=VALUE", help=f"another size for one sensor error: {', '.join(ERRORS)}")
    ap.add_argument("--told-delay", type=float, metavar="S", help="sensor delay the controller is told, the true one by default")
    ap.add_argument("--seeds", type=int, default=1, help="flights per case, each with other random sensor errors")
    ap.add_argument("--gain", action="append", default=[], metavar="NAME=VALUE", help="another value for one of GAINS")
    a = ap.parse_args()
    gains = {n: float(v) for n, v in (g.split("=") for g in a.gain)}
    changed = {n: float(v) for n, v in (e.split("=") for e in a.error)}
    if set(changed) - set(ERRORS):
        ap.error(f"no such error: {', '.join(set(changed) - set(ERRORS))}")
    errors = tuple(changed.get(n, v) for n, v in zip(ERRORS, SENSORS[a.sensors]))
    if set(gains) - set(GAINS):
        ap.error(f"no such gain: {', '.join(set(gains) - set(GAINS))}")
    summary = {}
    jobs = [(f"{name}, seed {seed}" if a.seeds > 1 else name, (case, a.wind, a.tilt, errors, seed, gains, a.told_delay)) for name, case in CASES.items() for seed in range(1, a.seeds + 1)]
    with ProcessPoolExecutor(cores()) as pool:
        flights = list(pool.map(leased, [job for _, job in jobs]))
    for (name, _), (rows, s) in zip(jobs, flights):
        summary[name] = s
        print(f"{'FAIL' if s['failed'] else 'PASS'}  {name:22}", " ".join(f"{n}={v:.2f}" for n, v in s.items() if n != "failed"), *s["failed"], flush=True)
        if a.out:
            Path(a.out).mkdir(parents=True, exist_ok=True)
            with open(Path(a.out) / f"{name.replace(' ', '-').replace(',', '').replace('%', '')}.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(COLUMNS)
                w.writerows(rows[::10])
    print(sum(not s["failed"] for s in summary.values()), "of", len(summary), "pass; worst", *(f"{n}={max(s[n] for s in summary.values()):.2f}" for n in LIMITS))
    if a.out:
        (Path(a.out) / "summary.json").write_text(json.dumps({"limits": LIMITS, "gains": {**GAINS, **gains}, "sensors": dict(zip(ERRORS, errors)), "wind": a.wind, "tilt_deg": a.tilt, "flights": summary}, indent=1) + "\n")
    sys.exit(any(s["failed"] for s in summary.values()))


if __name__ == "__main__":
    main()
