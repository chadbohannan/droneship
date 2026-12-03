"""Shared numbers for the bicopter airframe (CAD/bicopter/PLAN.md, Shared parameters).

CAD frame: origin at the midpoint of the tilt axes, x forward, y right, z UP (PLAN.md's body frame is
FRD, z down; "below the axis" here is negative z). Lengths in mm, masses in g.
"""
rotor_span = 266.0          # R1
tilt_max, tilt_range, tilt_stop = 40.0, 90.0, 95.0  # deg: commanded, hardware, stops (R2, R3)
tilt_sweep = (-95.0, -45.0, 0.0, 45.0, 95.0)        # V3
axle_d = 4.0
bearing_d, bearing_w, bearing_flange_d, bearing_flange_w = 9.0, 4.0, 10.3, 0.6  # F684ZZ
bearing_spacing = 12.0
boom_od = 10.0
motor_pattern, motor_d = 16.0, 27.0  # CAD/models/stealth_2207_2450kV.scad

# v3 duct (CAD/quad/ducted-motor-mount/gen_ducted_mount.V3): its axis sits on the tilt axis at mid-height, as bicopter.json places the pod
duct_h = 41.0
mass_limit = 580.0              # R0
com_below_axis = (30.0, 50.0)   # R7

# Stand-in bodies: name -> (mass g, centre [x, y, z], size [x, y, z]), right side for the paired parts.
# Masses are PLAN.md's budget; centres and sizes are sim/bicopter/bicopter.json's, z negated, except
# where noted.
STANDINS = {
    "tilt-pod": {"motor_prop": (38.5, [0, 0, 0], None)},  # duct (25 g) added by the generator
    "tilt-joint": {"joint_block": (15.0, [0, 62, 0], [20, 20, 25]),
                   "servo": (15.0, [0, 38, 0], [23, 29, 12])},
    # boom: bicopter.json's 300 mm would run through the ducts; it ends at the joint blocks' outer faces
    "boom": {"boom": (25.0, [0, 0, 10], None),
             "esc_r": (8.0, [0, 50, 15], [30, 15, 5]), "esc_l": (8.0, [0, -50, 15], [30, 15, 5]),
             "gps_mast": (20.0, [0, 0, 70], [30, 30, 80])},
    "tray": {"tray": (25.0, [0, 0, -45], [90, 70, 70]),
             "pi_navio": (69.0, [0, 0, -40], [85, 56, 27]),
             "power_wiring": (35.0, [0, 0, -35], [60, 120, 30]),
             "receiver": (5.0, [0, 0, -40], [20, 15, 5])},
    "battery-rail": {"battery": (180.0, [0, 0, -80], [75, 35, 30])},
    "gear": {"gear": (15.0, [0, 0, -95], [120, 150, 10])},
}
DUCT_MASS = 25.0  # duct, spokes, motor seat and boss
BOOM_LENGTH = 2 * 72.0
# placements: part -> [(name, z-rotation deg)]; the right side is authored, the left is it turned 180° about z
PLACEMENTS = {"tilt-pod": [("pod_r", 0), ("pod_l", 180)], "tilt-joint": [("joint_r", 0), ("joint_l", 180)],
              "boom": [("boom", 0)], "tray": [("tray", 0)], "battery-rail": [("battery_rail", 0)],
              "gear": [("gear", 0)]}
