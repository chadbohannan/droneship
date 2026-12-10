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
mass_limit = 600.0              # R0 (580 g budget; 600 g allowed while the layout settles)
com_below_axis = (30.0, 50.0)   # R7

# Stand-in bodies: name -> (mass g, centre [x, y, z], size [x, y, z]), right side for the paired parts.
# Masses are PLAN.md's budget; centres and sizes are sim/bicopter/bicopter.json's, z negated, except
# where noted.
STANDINS = {
    # airframe/6: no carbon or metal in the structure (GPS sky view and R13). Printed PETG bulkheads, framed; a
    # glass-fibre tube ties the bulkhead tops; the enclosure lid is structural and carries the GPS. Each bulkhead's
    # upper part is cut back from the front so the GPS sees past it. Axles and bearings stay steel.
    "tilt-pod": {"motor_prop": (38.5, [0, 0, 0], None),  # duct (DUCT_MASS) added by the generator
                 # motor-seat beam along y at the axle's height, its ends in the duct wall; 5 g of the pod's 25 g
                 "beam": (5.0, [0, 0, -1.5], [10, 105, 4]),
                 "esc": (8.0, [0, -33, -4], [10, 30, 5]),  # faired into the beam's underside, inboard half
                 "axle": (2.0, [0, -56, 0], None)},  # 4 mm steel, beam end to the bearing housing's outer face (y 71)
    "tilt-joint": {"joint_block": (15.0, [0, 56, -3], [20, 30, 18]),  # bearings, y 41–71, bolted to the bulkhead
                   "coupling": (2.0, [0, 47, 0], [12, 18, 12]),      # servo shaft (y 38) through the bulkhead
                   "servo": (15.0, [0, 25.5, 0], [23, 25, 12])},     # mini class, ears on the bulkhead's inner face
    "boom": {"boom": (7.3, [0, 0, 11.5], None),  # glass-fibre tube 10 × 1 mm through the bulkhead tops, y ±41
             # bulkhead: lower plate to the lid and below; upper plate only where the housing and servo need it
             "bulkhead_r": (9.0, [0, 39.5, -58.5], [90, 3, 87]),   # z −15 to −102
             "upper_r": (4.0, [-7.5, 39.5, -6.75], [45, 3, 46.5]),  # x −30 to 15, z −30 to 16.5, overlapping the lower plate
             "bulkhead_l": (9.0, [0, -39.5, -58.5], [90, 3, 87]),
             "upper_l": (4.0, [-7.5, -39.5, -6.75], [45, 3, 46.5]),
             # bolts and inserts (housings, servos, tray, floor, bars), about 16 M2–M2.5, spread on the bulkheads
             "hardware_r": (3.0, [0, 39.5, -43], [90, 3, 20]), "hardware_l": (3.0, [0, -39.5, -43], [90, 3, 20])},
    "tray": {"tray": (12.0, [0, 0, -32.5], [90, 76, 35]),  # lid (structural) and floor; the bulkheads are its sides
             "gps_pedestal": (2.5, [40, 0, -8.5], [25, 25, 13]),  # printed, hollow; overhangs the lid's front edge 7.5 mm
             "gps": (17.0, [40, 0, 1.5], [25, 25, 7]),   # on the pedestal, forward of the tube
             "pi_navio": (69.0, [0, 0, -29], [85, 56, 27]),  # Navio2 on top, near the tilt axis (R8)
             "power_wiring": (35.0, [0, 0, -47], [60, 60, 6]),
             "receiver": (5.0, [37.5, 0, -47.5], [15, 20, 5])},
    "battery-rail": {"floor": (3.0, [0, 0, -96], [90, 76, 2]),  # battery slides out along x, strapped
                     # PETG webs closing the bay fore and aft against racking; the aft one removable
                     "web_f": (2.0, [44, 0, -73], [2, 76, 46]), "web_a": (2.0, [-44, 0, -73], [2, 76, 46]),
                     "battery": (180.0, [0, 0, -80], [75, 35, 30])},
    "gear": {"bar_f": (3.0, [40, 0, -104], [8, 156, 4]), "bar_a": (3.0, [-40, 0, -104], [8, 156, 4]),
             "skid_r": (3.2, [0, 74, -108], [160, 8, 4]), "skid_l": (3.2, [0, -74, -108], [160, 8, 4])},
}
COMPASS = "pi_navio"
MAGNETIC = ("servo", "esc", "motor_prop", "battery")  # current and magnet sources (R13)
# body -> the body that carries it; a body in another part is found in the placement on the same side
# body -> the body or bodies that carry it. A carrier named _r is the same-side one for a left placement; a
# carrier in another part is found in the placement on the same side. Overlap between carried and carrier is allowed.
ATTACH = {"beam": "shroud", "motor_prop": "beam", "esc": "beam", "axle": "joint_block",
          "joint_block": "upper_r", "servo": "upper_r", "coupling": ("servo", "upper_r", "joint_block"),
          "upper_r": "bulkhead_r", "upper_l": "bulkhead_l", "boom": ("upper_r", "upper_l"),
          "tray": ("bulkhead_r", "bulkhead_l"), "gps_pedestal": "tray", "gps": "gps_pedestal",
          "web_f": ("floor", "bulkhead_r", "bulkhead_l"), "web_a": ("floor", "bulkhead_r", "bulkhead_l"), "pi_navio": "tray", "power_wiring": "tray",
          "receiver": "tray", "floor": ("bulkhead_r", "bulkhead_l"), "battery": "floor",
          "hardware_r": "bulkhead_r", "hardware_l": "bulkhead_l",
          "bar_f": ("bulkhead_r", "bulkhead_l"), "bar_a": ("bulkhead_r", "bulkhead_l"),
          "skid_r": ("bar_f", "bar_a"), "skid_l": ("bar_f", "bar_a")}
GPS = "gps"
SKY_MASK_LIMIT = 30.0  # deg: worst elevation the craft blocks around the GPS, pods level
CLEARANCE_EXEMPT = ("axle",)  # pod bodies meant to touch the joint; still in the overlap check
WASH_LENGTH = 2 * 108.0       # downwash keep-out: the duct exit circle carried two diameters downstream
DUCT_MASS = 20.0  # duct, spokes and boss; the motor-seat beam is a body of its own
BOOM_LENGTH = 2 * 41.0  # bulkhead outer face to outer face
# placements: part -> [(name, z-rotation deg)]; the right side is authored, the left is it turned 180° about z
PLACEMENTS = {"tilt-pod": [("pod_r", 0), ("pod_l", 180)], "tilt-joint": [("joint_r", 0), ("joint_l", 180)],
              "boom": [("boom", 0)], "tray": [("tray", 0)], "battery-rail": [("battery_rail", 0)],
              "gear": [("gear", 0)]}
