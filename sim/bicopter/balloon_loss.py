#!/usr/bin/env python3
"""Losing the balloon in flight: notice it, change to a landing controller, and land on the rotors. Physics model alone (no ArduPilot).

    ./balloon_loss.py [--out FOLDER] [--wind N E] [--tilt DEG] [--height M ...] [--sensors small --seeds 5]

balloon_control.py flies until `Detector` sees the loss in the accelerometer: under the balloon it reads 1 g, and after a burst only
the thrust over the weight. `LandingController` then levels the craft, stops it and lets it down. Nothing tells either of them of the burst.
The controllers are told 8 N per rotor whatever the rotors give. Each case is also flown without a burst, to catch false alarms.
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

from balloon_control import ERRORS, RATE, SENSORS, STEPS, BalloonController, Sensors, known, params, servos, wrap
from model import Bicopter, quat_from_euler, quat_to_dcm, quat_to_euler
from jobs import cores, lease  # noqa: E402 - report/, on the path through balloon_control

G = 9.80665
GAINS = dict(roll=7.0, pitch=6.0, damp=0.8, yaw_rate=4.0, yaw=1.0, brake=1.2, brake_i=0.6, lean_max=0.3, lift=4.0, lift_i=4.0, sink_max=1.0, sink_min=0.3, sink_slope=0.7,
             observe=3.0, learn_s=0.05, detect_s=0.1, detect_share=0.6, servo_rate=300.0)
# set before the gains were tuned

class Grounded(RuntimeError):
    """The craft could not stay up even with the balloon."""


COLUMNS = "t_s phase north east down v_north v_east v_down roll_deg pitch_deg yaw_deg throttle_r throttle_l tilt_r tilt_l servo_r_deg servo_l_deg".split()
"""A log's columns, as balloon_control.COLUMNS; phase is "balloon" until the burst is noticed, then "land"."""
LIMITS = {"touchdown_m_s": 0.6, "sideways_m_s": 0.45,   # the frame's landing case (params.LOADS)
           "lean_down_deg": 15, "tip_deg": 45}
ACCEL_NOISE = {"ideal": 0.0, "small": 0.5, "large": 2.0}     # m/s2 at each control step, mostly vibration; estimates
WATCH_S = 20                # seconds flown on without a burst, for false alarms


@dataclass
class Bare:
    """What the controllers are told of the craft without its balloon."""
    mass_kg: float
    inertia: np.ndarray        # roll, pitch, yaw
    centre: np.ndarray         # of mass, from the tilt axis
    max_thrust_N: float
    arm_m: float
    tilt_max: float
    delay_s: float
    motor_s: float             # lag of the rotors' speed


def bare(p, delay_s=0.0):
    c = Bicopter(p)
    c.lose_balloon()
    return Bare(c.mass, np.diag(c.inertia), c.cog, p["rotors"]["max_thrust_N"], p["rotors"]["right"]["pos_m"][1], math.radians(p["tilt"]["max_deg"]), delay_s, p["rotors"]["motor_time_constant_s"])


class Detector:
    """The balloon is lost when the upward specific force, smoothed over detect_s, has gone detect_share of the way from 1 g to what the rotors alone give."""
    def __init__(self, b, g):
        self.b, self.g, self.up = b, g, G

    def step(self, accel, lift, dt):
        self.up += (-accel[2] - self.up) * min(dt / self.g["detect_s"], 1)
        alone = min(lift / self.b.mass_kg, G)
        return self.up < G - self.g["detect_share"] * (G - alone)


class LandingController:
    def __init__(self, b, g):
        self.given, self.asked, self.felt = 0.0, 0.3 * b.mass_kg * G, 0.3 * b.mass_kg * G
        self.b, self.g, self.speed, self.lift_i, self.heading, self.drift = b, g, None, 0.0, None, np.zeros(2)
        self.pods = [0.0, 0.0]   # where it reckons the pods point, right and left: its commands slewed at servo_rate, as the servos report nothing

    def step(self, pos, vel, euler, gyro, accel, dt):
        """(throttle right, left, tilt right, left) to stop and land. `pos` is from the craft's place on the ground."""
        b, g, (roll, pitch, yaw) = self.b, self.g, euler
        # the thrust the rotors really give, as a share of that asked for: without the balloon the accelerometer feels nothing else
        # but a little drag. A battery near empty gives 30% less than a full one
        share = 1.0
        if g["learn_s"] > 0:
            fade = min(dt / g["learn_s"], 1)
            self.asked += (self.given - self.asked) * fade
            self.felt += (-accel[2] * b.mass_kg - self.felt) * fade
            share = min(max(self.felt / max(self.asked, 1e-3), 0.4), 1.5)
        full = b.max_thrust_N * share
        # speed from the accelerometer, corrected by the readings against the estimate for the time they were taken
        if self.speed is None:
            self.speed, self.heading, self.past = np.array(vel, float), yaw, deque(maxlen=round(b.delay_s / dt) + 1)
        self.past.append(self.speed.copy())
        a = quat_to_dcm(quat_from_euler(*euler)) @ accel + np.array([0, 0, G])
        self.speed = self.speed + (a + g["observe"] * (np.array(vel) - self.past[0])) * dt
        v, height = self.speed, max(-(pos[2] + self.speed[2] * b.delay_s), 0.0)
        # height: sink slower near the ground
        sink = min(max(g["sink_slope"] * height, g["sink_min"]), g["sink_max"])
        error = v[2] - sink
        level = max(math.cos(roll) * math.cos(pitch), 0.5)
        lift = b.mass_kg * (G + g["lift"] * error + self.lift_i) / level
        # sideways: lean against the speed
        c, s = math.cos(yaw), math.sin(yaw)
        # `drift` finds the lean that a wind or a centre of mass off its place needs
        self.drift -= g["brake_i"] * v[:2] * dt
        self.drift *= min(1.0, G * g["lean_max"] / max(np.linalg.norm(self.drift), 1e-9))
        push = self.drift - g["brake"] * v[:2]
        ahead, right = float(push @ (c, s)), float(push @ (-s, c))
        lean = lambda x: min(max(x / G, -g["lean_max"]), g["lean_max"])  # noqa: E731
        turn = lambda w, off, rate: w * w * off - 2 * g["damp"] * w * rate  # noqa: E731
        m_roll = b.inertia[0] * turn(g["roll"], lean(right) - roll, gyro[0])
        m_pitch = b.inertia[1] * turn(g["pitch"], lean(-ahead) - b.centre[0] / b.centre[2] - pitch, gyro[1])   # balanced with the centre of mass under the thrust
        m_yaw = b.inertia[2] * g["yaw_rate"] * (g["yaw"] * wrap(self.heading - yaw) - gyro[2])
        # roll comes before lift: a rotor at full thrust leaves no roll control
        uneven = min(max(m_roll / (2 * b.arm_m), -0.4 * full), 0.4 * full)
        most = 2 * (full - abs(uneven))
        if 0 < lift < most:
            self.lift_i += g["lift_i"] * error * dt
        lift = min(max(lift, 0.3 * b.mass_kg * G), most)
        along = -(m_pitch + b.centre[0] * lift) / b.centre[2]
        out = []
        for k, side in enumerate((1, -1)):   # right, left
            f, up = along / 2 - side * m_yaw / (2 * b.arm_m), max(lift / 2 - side * uneven, 0.02)
            tilt = min(max(math.atan2(-f, up), -b.tilt_max), b.tilt_max)
            step = math.radians(g["servo_rate"]) * dt
            self.pods[k] += min(max(tilt - self.pods[k], -step), step)
            # thrust along where the pod points, not where it is asked to: a pod still swinging from the balloon's travel
            # would push the craft over (flight-control/1)
            out.append((math.sqrt(min(up / math.cos(tilt) * max(math.cos(self.pods[k] - tilt), 0.1) / full, 1.0)), tilt / b.tilt_max))
        self.given += (lift / share - self.given) * min(dt / b.motor_s, 1)
        (tr, ar), (tl, al) = out
        return tr, tl, ar, al


# what the craft is doing when the balloon bursts: (target, seconds towards it, sink speed)
MOMENTS = {"hover": ((0, 0, 0), 0.5, None), "ahead": ((5, 0, 0), 6, None), "turning": ((0, 5, 0), 1.5, None), "across": ((0, 5, 0), 9, None),
           "climbing": ((0, 0, -3), 2, None), "sinking": ((0, 0, 0), 0.8, 0.25)}


def fly(p, k, b, height, moment, sensors="ideal", seed=1, burst=True, settle_s=40, react_s=None, gains=()):
    """(rows, result). `react_s` replaces the detector by a fixed delay after the burst."""
    g = {**GAINS, **dict(gains)}
    craft, control, land, detector = Bicopter(p), BalloonController(k), LandingController(b, g), Detector(b, g)
    start = craft.imu_state()[0]
    target, seconds, sink = MOMENTS[moment]
    height += (sink or 0) * seconds
    craft.reset((0, 0, -height - 4))          # it sags while the rotors start, and then comes down to the height
    sense, noise = Sensors(SENSORS[sensors], seed), np.random.default_rng(1000 + seed)
    rot, dt, rows, hold = p["rotors"], 1 / RATE, [], np.array([0, 0, -height])
    ticks, seen, d = round((settle_s + seconds) * RATE), None, {"false_alarm": False}
    for i in range(ticks + (60 if burst else WATCH_S) * RATE):
        if burst and i == ticks:
            craft.lose_balloon()
            lost = craft.imu_state()
            d["burst_at_m"] = float(start[2] - lost[0][2])
        pos, vel = craft.imu_state()
        euler = quat_to_euler(craft.q)
        reading = sense.read(pos - start, vel, euler, craft.omega)
        accel = craft.imu()[1] + noise.normal(0, ACCEL_NOISE[sensors], 3)
        moving = i >= settle_s * RATE
        if seen is None and (detector.step(accel, control.lift, dt) if react_s is None else burst and i >= ticks + react_s * RATE):
            seen, land.given = i, control.lift
            land.pods = [out[2] * b.tilt_max, out[3] * b.tilt_max]   # the hold controller's last commands
            if not burst or i < ticks:
                d["false_alarm"] = True
                break
        if seen is None:
            out = control.step(*reading, hold + (target if moving else (0, 0, -3 if i < 0.4 * settle_s * RATE else 0)), dt, sink if moving else None)
        else:
            out = land.step(*reading, accel, dt)
        pwm = [0] * 16
        for name, thr, tilt in (("right", out[0], out[2]), ("left", out[1], out[3])):
            pwm[rot[name]["throttle_ch"] - 1], pwm[rot[name]["tilt_ch"] - 1] = round(1000 + 1000 * thr), round(1500 + 500 * tilt)
        if i >= ticks - RATE:
            rows.append(((i - ticks) * dt, "balloon" if seen is None else "land", *(pos - start), *vel, *(math.degrees(a) for a in euler), *out, *servos(craft)))
        for _ in range(STEPS):
            # the model levels and stops the craft on contact, so keep how it arrived
            before = craft.vel.copy(), quat_to_dcm(craft.q)[2, 2]
            craft.step(pwm, dt / STEPS)
            if craft.on_ground:
                break
        if craft.on_ground:
            if burst and i < ticks:
                raise Grounded(f'on the ground before the burst: {height} m, {moment}')
            break
    if burst and not d["false_alarm"]:
        after = [r for r in rows if r[0] >= 0]
        d["noticed_s"] = (seen - ticks) / RATE if seen is not None else math.inf
        d["touchdown_m_s"] = float(before[0][2]) if craft.on_ground else math.inf
        d["sideways_m_s"] = float(np.linalg.norm(before[0][:2]))
        d["lean_down_deg"] = math.degrees(math.acos(min(max(before[1], -1), 1)))
        d["tip_deg"] = max(max(abs(r[8]), abs(r[9])) for r in after)
        d["sink_worst_m_s"] = max(r[7] for r in after)
        d["drift_m"] = max(math.hypot(r[2] - (lost[0] - start)[0], r[3] - (lost[0] - start)[1]) for r in after)
        d["land_s"] = after[-1][0]
    d["failed"] = ["false_alarm"] if d["false_alarm"] else [n for n, most in LIMITS.items() if burst and not d[n] <= most]
    return rows, d


# rotor thrust and payload; thrust-to-weight without the balloon is printed
CRAFT = [(n, g) for n, loads in ((10, (0, 125, 250, 440)), (8, (0, 125, 250, 440)), (5.6, (0, 125, 250)), (4.2, (0,))) for g in loads]


def leased(job):
    """flight(job) holding a core from the machine's scheduler: a core a case, so flight lanes get in between (report/jobs.py)."""
    with lease(1):
        return flight(job)


def flight(job):
    (thrust, grams), moment, height, burst, seed, o = job
    real, told = params(payload_g=grams, thrust=thrust / 8, wind=o["wind"], tilt_deg=o["tilt"])
    for part in real["components"]:               # the whole craft, payload apart, sits off its place
        part["pos_m"] = [x + mm / 1000 for x, mm in zip(part["pos_m"], (*o["off"], 0))]
    delay = SENSORS[o["sensors"]][4]
    rows, d = fly(real, known(told, delay), bare(told, delay), height, moment, o["sensors"], seed, burst, react_s=o["react"], gains=o["gains"])
    b = bare(real)
    return rows, {"thrust_N": thrust, "payload_g": grams, "moment": moment, "height_m": height, "burst": burst, "seed": seed, "twr": 2 * b.max_thrust_N / b.mass_kg / G, **d}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="folder for the failed flights' CSV and summary.json")
    ap.add_argument("--wind", nargs=2, type=float, default=(0, 0), metavar=("N", "E"), help="m/s, still air by default")
    ap.add_argument("--tilt", type=float, metavar="DEG", help="tilt limit, bicopter.json's by default")
    ap.add_argument("--height", type=float, nargs="+", default=[10.0], help="of the skids above the floor when the balloon bursts, m")
    ap.add_argument("--sensors", choices=SENSORS, default="ideal")
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--react", type=float, metavar="S", help="change over this long after the burst, without the detector")
    ap.add_argument("--off", type=float, nargs=2, default=(0, 0), metavar=("AHEAD", "RIGHT"), help="mm the craft's masses sit off their place, which the controllers are not told")
    ap.add_argument("--gain", action="append", default=[], metavar="NAME=VALUE", help="another value for one of GAINS")
    a = ap.parse_args()
    gains = {n: float(v) for n, v in (g.split("=") for g in a.gain)}
    if set(gains) - set(GAINS):
        ap.error(f"no such gain: {', '.join(set(gains) - set(GAINS))}")
    o = {"wind": tuple(a.wind), "tilt": a.tilt, "sensors": a.sensors, "react": a.react, "off": tuple(a.off), "gains": gains}
    jobs = [(c, m, h, burst, s, o) for h in a.height for c in CRAFT for m in MOMENTS for burst in ((True, False) if a.react is None and h == a.height[0] and m != "sinking" else (True,))
            for s in range(1, a.seeds + 1)]
    with ProcessPoolExecutor(cores()) as pool:
        flights = list(pool.map(leased, jobs))
    for h in a.height:
        for c in CRAFT:
            fs = [d for _, d in flights if d["height_m"] == h and (d["thrust_N"], d["payload_g"]) == c and d["burst"]]
            good = [d for d in fs if not d["false_alarm"]]
            worst = " ".join(f"{n}={max(d[n] for d in good):.2f}" for n in ("noticed_s", *LIMITS, "sink_worst_m_s", "drift_m")) + f" burst_at_m={min(d['burst_at_m'] for d in good):.2f}-{max(d['burst_at_m'] for d in good):.2f}" if good else ""
            bad = sorted({f"{d['moment']}:{n}" for d in fs for n in d["failed"]})
            print(f"{h:5.2f} m  {c[0]:4} N {c[1]:3} g  TWR {fs[0]['twr']:.2f}  {sum(not d['failed'] for d in fs):2}/{len(fs)}  {worst}", *bad)
    quiet = [d for _, d in flights if not d["burst"]]
    print(sum(not d["failed"] for _, d in flights if d["burst"]), "of", sum(d["burst"] for _, d in flights), "landings pass;", sum(d["false_alarm"] for d in quiet), "false alarms in", len(quiet), "flights without a burst")
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for rows, d in flights:
            if d["failed"]:
                name = f"{d['height_m']}m-{d['thrust_N']}N-{d['payload_g']}g-{d['moment']}-{d['seed']}{'' if d['burst'] else '-no-burst'}.csv"
                with open(out / name, "w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(COLUMNS)
                    w.writerows(rows)
        (out / "summary.json").write_text(json.dumps({"limits": LIMITS, "gains": {**GAINS, **gains}, "options": o, "errors": dict(zip(ERRORS, SENSORS[a.sensors])), "flights": [d for _, d in flights]}, indent=1) + "\n")
    sys.exit(any(d["failed"] for _, d in flights))


if __name__ == "__main__":
    main()
