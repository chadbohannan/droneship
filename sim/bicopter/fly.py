#!/usr/bin/env python3
"""Fly a scripted test in ArduPilot SITL and log telemetry to CSV.

Run backend.py and arducopter first (see README.md), then:
    ./fly.py --out flight.csv

Sequence: wait for EKF, GUIDED, arm, take off to --alt, hover, fly
--dist metres north and back, land. Requires pymavlink.
"""

import argparse
import csv
import math
import time

from pymavlink import mavutil

# the bicopter reports MAV_TYPE_VTOL_DUOROTOR, so pymavlink would guess Plane mode numbers
COPTER_MODES = {name: num for num, name in mavutil.mode_mapping_acm.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--connect", default="tcp:127.0.0.1:5760")
    parser.add_argument("--out", default="flight.csv")
    parser.add_argument("--alt", type=float, default=5.0)
    parser.add_argument("--dist", type=float, default=5.0)
    parser.add_argument("--hover", type=float, default=10.0, help="seconds to hold each point")
    args = parser.parse_args()

    m = mavutil.mavlink_connection(args.connect, source_system=255)
    m.wait_heartbeat(timeout=60)
    print(f"heartbeat from system {m.target_system}")
    m.mav.request_data_stream_send(m.target_system, m.target_component, mavutil.mavlink.MAV_DATA_STREAM_ALL, 20, 1)

    rows = []
    t0 = time.time()
    state = {"phase": "init"}

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            msg = m.recv_match(blocking=True, timeout=0.2)
            if msg is None:
                continue
            kind = msg.get_type()
            if kind == "STATUSTEXT":
                print(f"[{time.time() - t0:6.1f}] {msg.text}")
            elif kind == "ATTITUDE":
                state["att"] = (math.degrees(msg.roll), math.degrees(msg.pitch), math.degrees(msg.yaw))
            elif kind == "LOCAL_POSITION_NED":
                state["pos"] = (msg.x, msg.y, msg.z)
                if "att" in state:
                    rows.append([round(time.time() - t0, 2), state["phase"], *state["pos"], *state["att"],
                                 state.get("thr", "")])
            elif kind == "VFR_HUD":
                state["thr"] = msg.throttle
            elif kind == "SERVO_OUTPUT_RAW":
                state["servo"] = (msg.servo1_raw, msg.servo2_raw, msg.servo3_raw, msg.servo4_raw)

    def wait_until(predicate, timeout, label):
        end = time.time() + timeout
        while time.time() < end:
            pump(0.5)
            if predicate():
                return True
        print(f"timed out waiting for {label}")
        return False

    def goto(north, east, down):
        state["target"] = (north, east, down)
        m.mav.set_position_target_local_ned_send(
            0, m.target_system, m.target_component, mavutil.mavlink.MAV_FRAME_LOCAL_NED,
            0b0000111111111000, north, east, down, 0, 0, 0, 0, 0, 0, 0, 0)

    # wait for position estimate
    state["phase"] = "ekf"
    wait_until(lambda: "pos" in state, 120, "position estimate")
    pump(15)

    m.set_mode(COPTER_MODES["GUIDED"])
    state["phase"] = "arm"
    for _ in range(10):
        m.arducopter_arm()
        if wait_until(lambda: m.motors_armed(), 5, "arming"):
            break
    if not m.motors_armed():
        raise SystemExit("could not arm")
    print("armed")

    state["phase"] = "takeoff"
    m.mav.command_long_send(m.target_system, m.target_component, mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
                            0, 0, 0, 0, 0, 0, 0, args.alt)
    wait_until(lambda: state["pos"][2] < -0.9 * args.alt, 30, "takeoff altitude")

    state["phase"] = "hover"
    goto(0, 0, -args.alt)
    pump(args.hover)

    state["phase"] = "north"
    goto(args.dist, 0, -args.alt)
    pump(args.hover)

    state["phase"] = "return"
    goto(0, 0, -args.alt)
    pump(args.hover)

    state["phase"] = "land"
    m.set_mode(COPTER_MODES["LAND"])
    wait_until(lambda: not m.motors_armed(), 60, "landing and disarm")

    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "phase", "north_m", "east_m", "down_m", "roll_deg", "pitch_deg", "yaw_deg", "throttle_pct"])
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
