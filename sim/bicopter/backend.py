#!/usr/bin/env python3
"""ArduPilot SITL JSON physics backend for the tilting bicopter.

Start this first, then SITL:
    ./backend.py bicopter.json [--set balloon.diameter_m=0.9 ...]
    sim_vehicle.py -v ArduCopter -f quad --model JSON:127.0.0.1 --add-param-file=bicopter.parm
"""

import argparse
import json
import socket
import struct

from model import Bicopter, load_params, quat_to_euler

MAGIC_16 = 18458
FORMAT_16 = "HHI16H"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("params")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="override a parameter, e.g. load.mass_kg=0.1")
    parser.add_argument("--port", type=int, default=9002)
    args = parser.parse_args()

    craft = Bicopter(load_params(args.params, args.set))
    print(f"mass {craft.mass:.3f} kg, buoyancy {craft.buoyancy_N:.2f} N, net weight {craft.net_weight_N():.2f} N, "
          f"hover throttle {craft.hover_throttle():.3f}")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", args.port))
    print(f"waiting for SITL on UDP {args.port}")

    last_frame = -1
    size = struct.calcsize(FORMAT_16)
    while True:
        data, address = sock.recvfrom(256)
        if len(data) != size:
            print(f"ignoring packet of {len(data)} bytes (only 16-channel packets are supported)")
            continue
        magic, frame_rate, frame_count, *pwm = struct.unpack(FORMAT_16, data)
        if magic != MAGIC_16:
            continue
        if frame_count < last_frame:
            craft.reset()
            print("SITL restarted: vehicle reset")
        elif frame_count == last_frame:
            # repeated frame while SITL waits for us: answer without stepping
            pass
        else:
            craft.step(pwm, 1.0 / frame_rate)
        last_frame = frame_count

        gyro, accel = craft.imu()
        pos, vel = craft.imu_state()
        reply = {
            "timestamp": craft.time,
            "imu": {"gyro": list(gyro), "accel_body": list(accel)},
            "position": list(pos),
            "attitude": list(quat_to_euler(craft.q)),
            "velocity": list(vel),
        }
        # SITL's parser needs compact JSON: no space after the colon
        sock.sendto((json.dumps(reply, separators=(",", ":")) + "\n").encode("ascii"), address)


if __name__ == "__main__":
    main()
