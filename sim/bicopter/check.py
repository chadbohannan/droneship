#!/usr/bin/env python3
"""Standalone checks of the bicopter model, without ArduPilot.

    ./check.py bicopter.json [--set KEY=JSON ...]

Prints the mass budget and control authority, then runs open-loop sign and
equilibrium tests. Each test prints PASS or FAIL.
"""

import argparse
import math
import sys

import numpy as np

from model import Bicopter, load_params, quat_to_euler

DT = 1.0 / 1000.0


def pwm_for(craft, throttle_right, throttle_left, tilt_right=0.0, tilt_left=0.0):
    """Throttles 0..1, tilts -1..1, mapped to the FRAME_CLASS 10 output channels."""
    pwm = [0] * 16
    rot = craft.p["rotors"]
    pwm[rot["right"]["throttle_ch"] - 1] = int(round(1000 + 1000 * throttle_right))
    pwm[rot["left"]["throttle_ch"] - 1] = int(round(1000 + 1000 * throttle_left))
    pwm[rot["right"]["tilt_ch"] - 1] = int(round(1500 + 500 * tilt_right))
    pwm[rot["left"]["tilt_ch"] - 1] = int(round(1500 + 500 * tilt_left))
    return pwm


def run(craft, pwm, seconds):
    for _ in range(int(round(seconds / DT))):
        craft.step(pwm, DT)


def airborne(params, euler=(0.0, 0.0, 0.0)):
    craft = Bicopter(params)
    craft.reset(position_ned=(0.0, 0.0, -20.0), euler=euler)
    # start the rotors at hover speed so the test is not dominated by spin-up
    omega = craft.hover_throttle() * craft.p["rotors"]["max_omega_rad_s"]
    craft.rotor_omega = {n: omega for n in craft.rotor_names}
    return craft


def report(craft):
    p = craft.p
    print("Mass budget")
    for c in p["components"]:
        print(f"  {c['name']:<20} {c['mass_kg'] * 1000:7.1f} g  ({c.get('source', '')})")
    if p["load"]["mass_kg"] > 0:
        print(f"  {'hanging load':<20} {p['load']['mass_kg'] * 1000:7.1f} g  at {p['load']['hang_m']:.2f} m")
    if craft.has_balloon:
        b = p["balloon"]
        print(f"  {'balloon (gas+skin)':<20} {(craft.mass - sum(c['mass_kg'] for c in p['components']) - p['load']['mass_kg']) * 1000:7.1f} g  diameter {b['diameter_m']:.2f} m")
    print(f"  total {craft.mass * 1000:.1f} g, weight {craft.weight_N():.2f} N, buoyancy {craft.buoyancy_N:.2f} N, "
          f"net weight {craft.net_weight_N():.2f} N")
    print(f"  CoM {craft.cog[2] * 1000:.1f} mm below tilt axis, {craft.cog[0] * 1000:+.1f} mm forward of it; inertia diag "
          f"{np.diag(craft.inertia)[0]:.5f} {np.diag(craft.inertia)[1]:.5f} {np.diag(craft.inertia)[2]:.5f} kg m^2")

    rot = p["rotors"]
    t_max = 2 * rot["max_thrust_N"]
    tilt = math.radians(p["tilt"]["max_deg"])
    w_net = craft.net_weight_N()
    print("Control authority")
    print(f"  thrust-to-net-weight {t_max / w_net:.2f}" if w_net > 0 else "  net weight <= 0: the craft floats")
    print(f"  hover throttle {craft.hover_throttle():.3f}")
    h = craft.cin[2]
    print(f"  rotation centre {h * 1000:.1f} mm below tilt axis (includes balloon gas, skin and added air mass)")
    if h < 0:
        print("  NOTE: rotation centre is above the rotors, so aft tilt pitches the nose down."
              " The tilt's horizontal force dominates this weak moment, so do not flip the tilt outputs")
    if w_net > 0:
        print(f"  pitch moment at hover, full tilt: {w_net * math.sin(tilt) * h:+.3f} N m (lever {h * 1000:+.0f} mm)")
        f_level = w_net * math.tan(tilt)
        print(f"  max horizontal force at constant altitude: {f_level:.2f} N (net weight x tan {p['tilt']['max_deg']:.0f} deg)")
        if craft.has_balloon:
            area = craft.balloon_area * p["balloon"]["Cd"] + p["drag"]["body_CdA_m2"]
            v_hold = math.sqrt(2 * f_level / (craft.rho * area))
            print(f"  balloon + body drag area {area:.3f} m^2: holds position in wind up to about {v_hold:.1f} m/s")
    if craft.has_balloon:
        d = craft.cog[2] - craft.balloon_pos[2]
        print(f"  balloon righting moment at 10 deg: {craft.buoyancy_N * d * math.sin(math.radians(10)):.3f} N m")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("params")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON")
    args = parser.parse_args()
    params = load_params(args.params, args.set)

    craft = Bicopter(params)
    report(craft)
    print("Tests")
    failures = 0

    def check(name, ok, detail):
        nonlocal failures
        failures += 0 if ok else 1
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")

    # 1. resting on the ground with motors off
    c = Bicopter(params)
    if c.net_weight_N() > 0:
        c.reset()
        run(c, pwm_for(c, 0, 0), 1.0)
        _, accel = c.imu()
        check("rests on ground", c.on_ground and abs(accel[2] + c.g) < 0.01,
              f"on_ground={c.on_ground}, accel_z={accel[2]:.3f} m/s^2")

    hover = craft.hover_throttle()
    if craft.net_weight_N() > 0:
        # 2. hover trim; short, because nothing steers here and a centre of mass off the rotors' line tips the craft over
        c = airborne(params)
        run(c, pwm_for(c, hover, hover), 0.1)
        check("hover trim holds altitude", abs(c.vel[2]) < 0.005, f"vertical speed {c.vel[2]:+.4f} m/s after 0.1 s")

        # 3. pitch: aft tilt pitches the nose up when the rotation centre is below the rotors, down when above
        c = airborne(params)
        run(c, pwm_for(c, hover, hover, 0.5, 0.5), 0.05)
        expect_up = c.cin[2] > 0
        ok = (c.omega[1] > 0) == expect_up
        check(f"aft tilt pitches nose {'up' if expect_up else 'down'}", ok, f"pitch rate {math.degrees(c.omega[1]):+.1f} deg/s")

        # 4. roll: more right thrust rolls left (negative roll)
        c = airborne(params)
        run(c, pwm_for(c, hover + 0.05, hover - 0.05), 0.05)
        check("right thrust rolls left", c.omega[0] < 0, f"roll rate {math.degrees(c.omega[0]):+.1f} deg/s")

        # 5. yaw: right rotor aft, left forward yaws nose right (positive)
        c = airborne(params)
        run(c, pwm_for(c, hover, hover, 0.5, -0.5), 0.05)
        check("differential tilt yaws right", c.omega[2] > 0, f"yaw rate {math.degrees(c.omega[2]):+.1f} deg/s")

        # 6. righting moment at 10 deg roll with hover thrust
        c = airborne(params, euler=(math.radians(10), 0, 0))
        run(c, pwm_for(c, hover, hover), 0.02)
        roll_acc = math.degrees(c.omega_dot[0])
        if craft.has_balloon:
            check("balloon rights a roll", roll_acc < 0, f"roll acceleration {roll_acc:+.1f} deg/s^2 at +10 deg")
        else:
            check("no righting without balloon", abs(roll_acc) < 5, f"roll acceleration {roll_acc:+.1f} deg/s^2 at +10 deg")

    if craft.has_balloon:
        # 7. losing the balloon: no jump in motion, and the rotors then carry the craft, load and envelope
        c = airborne(params)
        c.vel, c.omega = np.array([0.3, -0.2, 0.1]), np.array([0.2, -0.1, 0.3])
        before = c.imu_state()
        c.lose_balloon()
        jump = max(np.abs(a - b).max() for a, b in zip(before, c.imu_state()))
        left = sum(x["mass_kg"] for x in params["components"]) + params["load"]["mass_kg"] + params["balloon"]["envelope_mass_kg"]
        check("balloon loss leaves the motion unchanged", jump < 1e-9, f"largest change {jump:.1e}")
        check("balloon loss leaves craft, load and envelope", abs(c.net_weight_N() - left * c.g) < 1e-9, f"net weight {c.net_weight_N():.2f} N")
        c = airborne(params)
        c.lose_balloon()
        c.rotor_omega = {n: 0.0 for n in c.rotor_names}
        run(c, pwm_for(c, 0, 0), 0.5)
        check("falls without thrust", abs(c.vel[2] - 0.5 * c.g) < 0.1, f"{c.vel[2]:.2f} m/s after 0.5 s")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
