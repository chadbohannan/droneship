"""Shared numbers for the bicopter airframe (CAD/bicopter/PLAN.md, Shared parameters).

CAD frame: origin at the midpoint of the tilt axes, x forward, y right, z UP (PLAN.md's body frame is
FRD, z down; "below the axis" here is negative z). Lengths in mm, masses in g.
"""
# what airframe/check.py tests and how; every other value here is the design (report/README.md, Evidence)
CHECK_RULES = ("ATTACH", "CLEARANCE_EXEMPT", "COMPASS", "GPS", "MAGNETIC", "OVERLAP_ALLOWED", "SKY_MASK_LIMIT", "WASH_LENGTH", "tilt_sweep")
rotor_span = 266.0          # R1
tilt_max, tilt_range, tilt_stop = 40.0, 90.0, 95.0  # deg: commanded; balloon craft's hardware and stops (R2, R3)
servo_travel = 60.0         # deg each way at 1000-2000 us: KST X08H Plus / X08 Plus, provisional (PLAN.md, Servo choice)
servo_v = 8.2               # V, BEC setting; the servo's maximum is 8.4, and its speed at 7.4 is too low
tilt_sweep = (-95.0, -45.0, 0.0, 45.0, 95.0)        # V3
axle_d = 4.0
bearing_d, bearing_w, bearing_flange_d, bearing_flange_w = 9.0, 4.0, 10.3, 0.6  # F684ZZ
bearing_spacing = 12.0
boom_od = 10.0
motor_pattern, motor_d = 16.0, 27.0  # CAD/models/stealth_2207_2450kV.scad

# What flies and loads the craft besides its mass and shape. craft.py hands it to the simulator, the strength cases use it
# too, and estimates.json says how far each guess may be off.
FLIGHT = {
    "max_thrust_N": 8.0,            # per rotor: 2207 2450 KV motor with a Gemfan D4-5 on 4S; a guess until V2 measures it
    "max_omega_rad_s": 3040.0,      # 80% of the no-load speed at 14.8 V
    "torque_to_thrust_m": 0.010, "motor_time_constant_s": 0.03, "rotor_inertia_kg_m2": 7.0e-6,
    "servo_rate_deg_s": 435.0,      # the KST X08 Plus under the estimated load at 8.2 V (airframe/7)
    "body_CdA_m2": 0.010,
}
LOADS = {"gyro_Nmm": 130.0, "lip_share": 0.56}  # gyroscopic moment of tilting at 600°/s at hover speed (PLAN.md, Loads); thrust on the duct's lip
PETG = {"density_g_cm3": 1.27, "E_MPa": 2000.0, "poisson": 0.37}   # printed solid

# Tilt joint (tilt-joint/joint.py), right side, in the CAD frame. Servo: KST X08 Plus datasheet, 2021/03.
JOINT = {
    "case_top": 38.0, "case_h": 16.8, "case_x": (-17.4, 6.1),   # the servo's output face, at the bulkhead's inner face
    "flange_below_top": 5.3, "flange_t": 1.0, "flange_x": (-20.4, 9.1), "flange_holes_x": (7.6, -18.9), "flange_hole_z": 2.5,
    "spline_r": 1.95, "spline_l": 3.2,
    # beam coupling, 4 mm bores, clamp type: 12.7 x 19.1 mm (Ruland, Huco). One hub clamps straight onto the spline
    "coupling_r": 6.35, "coupling_l": 19.1, "coupling_gap": 0.3, "clamp_from_end": 2.4, "clamp_x": 4.2,
    "bearing_gap": 0.6, "collar_r": 4.0, "collar_l": 5.0, "axle_end": 48.0,
    "bulkhead_out": 41.0, "plate_t": 5.0, "plate_x": (-24.5, 15.0), "plate_z": 14.0,
    "bolt_x": (11.0, -20.5), "bolt_z": 10.5, "bolt_hole_r": 1.4,  # M2.5
    "barrel_r": 9.0, "cavity_r": 7.0, "ear_relief_r": 6.55, "skirt_r": 12.0, "skirt_h": 8.0, "nose_r": 8.0,
    "nose_thin_r": 6.0, "stop_l": 3.0, "tab_half_deg": 15.0,
    "ear_fore": (6.3, 11.0), "ear_aft": (-22.3, -17.6), "ear_z": 4.4, "screw_pilot_r": 0.55, "screw_depth": 5.2,  # M1.4
    "clamp_window": 5.5, "collar_hole_r": 1.5, "window_gap": 0.3, "window_coupling_gap": 0.65,
}

# Tilt pod (tilt-pod/pod.py), right side, in the pod's frame: the origin on the tilt axis under the rotor, y outboard
POD = {
    "plate_top": 4.0, "plate_t": 3.5, "hub_r": 11.2, "hub_hole_r": 5.1,   # motor seat; its top puts the blades in the duct's band
    "bolt_hole_r": 1.6, "bolt_head_r": 2.85, "bolt_head_h": 1.65, "bolt_l": 8.0,   # M3 x 8 button heads, from below
    "wall": 0.8,                                           # duct wall, thinned from outside v3's airflow surface; two print lines
    "beam_h": 8.0, "beam_w": 7.0,                          # grips the axle and runs to the motor seat
    "hump_z": 7.0, "hump_y": (-37.0, -11.5),               # the beam's top past the axle, below the motor's bell
    "gusset": (4.0, 8.0),                                  # flare each side where the beam meets the seat: across, along
    "keel_w": 5.0, "keel_end": 11.0,                       # the beam goes on under the seat, between the screw heads
    "grip_end": -33.0, "axle_gap": 0.5, "boss_r": 4.5, "boss_face": 74.4, "spigot_r": 2.9, "spigot_face": 74.05,  # faces in the CAD frame
    "tab_tip": 71.0, "tab_r": (6.4, 9.0), "tab_web_t": 3.0, "tab_web_w": 6.0,      # the stop, hanging under the joint's nose
    "grub_y": (-49.0, -41.0), "flat": 0.5, "nut": (5.5, 1.8), "nut_slot": (5.7, 2.0), "nut_skin": 0.8, "grub_floor": 2.5,  # M3 x 5 grubs, DIN 562 nuts
    "grub_boss_w": 9.0, "grub_boss_y": (-53.0, -37.0),
    "spoke_w": 1.2, "spoke_z": (-1.0, 4.0),                # at fore, aft and outboard
    "esc": (5.0, 30.0, 10.0), "esc_y": 31.0, "esc_top": 4.5,   # on edge against the outboard spoke, tied on. Size and 8 g estimated
    "prop_r": 50.5, "prop_z": (21.0, 27.0), "bell_z": (8.0, 21.0), "base_r": 10.5,   # CAD/models/stealth_2207_2450kV.scad on the seat
}

# v3 duct (CAD/quad/ducted-motor-mount/gen_ducted_mount.V3)
duct_h = 41.0
# the duct's mid-height above the tilt axis: the axle runs at the motor beam's height (PLAN.md, Tilt pod), because at
# the duct's mid-height it could only end under the blades
duct_z = 17.5
mass_limit = 600.0              # R0 (580 g budget; 600 g allowed while the layout settles)
com_below_axis = (30.0, 50.0)   # R7

# Stand-in bodies: name -> (mass g, centre [x, y, z], size [x, y, z]), right side for the paired parts.
# Masses are PLAN.md's budget. The simulator flies these too: craft.py weighs the same parts as airframe/check.py layout.
STANDINS = {
    # airframe/6: no carbon or metal in the structure (GPS sky view and R13). Printed PETG bulkheads, framed; a
    # glass-fibre tube ties the bulkhead tops; the enclosure lid is structural and carries the GPS. Each bulkhead's
    # upper part is cut back from the front so the GPS sees past it. Axles and bearings stay steel.
    "tilt-pod": {"motor_prop": (38.5, [0, 0, 15.5], None),  # duct (DUCT_MASS) added by the generator
                 # tilt-pod/pod.py's beam, seat, spokes and boss (7.0 g) with 4.1 g of M3 screws and nuts; a box round the beam
                 "beam": (11.2, [0, -28, 0], [7, 62, 11]),
                 "esc": (8.0, [3.1, 31, -0.5], [5, 30, 10]),  # on edge against the outboard spoke
                 "axle": (4.9, [0, -59.25, 0], None)},  # 4 mm steel, 51.5 mm: from the beam through both bearings into the coupling
    "tilt-joint": {"joint_block": (11.5, [-4.75, 53, 0], [39.5, 40.7, 28]),  # box round joint.py's block; standin.json only
                   "bearing_in": (1.0, [0, 60, 0], [10.3, 4, 10.3]), "bearing_out": (1.0, [0, 72, 0], [10.3, 4, 10.3]),
                   "collar": (1.5, [0, 67.5, 0], [8, 5, 8]),
                   "coupling": (5.0, [0, 47.85, 0], [12.7, 19.1, 12.7]),  # on the servo's spline, through the bulkhead. Mass estimated
                   # KST X08H Plus / X08 Plus, 9 g by its datasheet, split 6 + 3 by estimate. Shaft on the axis, 6.1 mm
                   # from the case's end; the case's top is on the bulkhead's inner face; the motor reaches 27.1 mm
                   # from that top. Its long side points aft on the right and, turned with the placement, forward on
                   # the left; in the build both can point aft, as the case is symmetrical in z.
                   "servo": (6.0, [-5.65, 29.6, 0], [23.5, 16.8, 8]),
                   "servo_motor": (3.0, [-13.2, 16.05, 0], [7.5, 10.3, 7.5])},
    "boom": {"boom": (7.3, [0, 0, 14.0], None),  # glass-fibre tube 10 × 1 mm through the bulkhead tops, y ±41
             # bulkhead: lower plate to the lid and below; upper plate only where the housing and servo need it
             "bulkhead_r": (9.0, [0, 39.5, -58.5], [90, 3, 87]),   # z −15 to −102
             "upper_r": (4.0, [-7.5, 39.5, -5.5], [45, 3, 49]),  # x −30 to 15, z −30 to 19, overlapping the lower plate
             "bulkhead_l": (9.0, [0, -39.5, -58.5], [90, 3, 87]),
             "upper_l": (4.0, [-7.5, -39.5, -5.5], [45, 3, 49]),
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
MAGNETIC = ("servo", "servo_motor", "esc", "motor_prop", "battery")  # current and magnet sources (R13)
# body -> the body or bodies that carry it. A carrier named _r is the same-side one for a left placement; a
# carrier in another part is found in the placement on the same side.
ATTACH = {"beam": "shroud", "boss": "beam", "motor_prop": "beam", "esc": "beam", "axle": ("bearing_in", "bearing_out"), "bearing_in": "joint_block", "bearing_out": "joint_block",
          "collar": "bearing_out",
          "joint_block": "upper_r", "servo": "upper_r", "servo_motor": "servo", "coupling": ("servo", "axle", "upper_r"),  # must clear joint_block; upper_r has no window yet

          "upper_r": "bulkhead_r", "upper_l": "bulkhead_l", "boom": ("upper_r", "upper_l"),
          "tray": ("bulkhead_r", "bulkhead_l"), "gps_pedestal": "tray", "gps": "gps_pedestal",
          "web_f": ("floor", "bulkhead_r", "bulkhead_l"), "web_a": ("floor", "bulkhead_r", "bulkhead_l"), "pi_navio": "tray", "power_wiring": "tray",
          "receiver": "tray", "floor": ("bulkhead_r", "bulkhead_l"), "battery": "floor",
          "hardware_r": "bulkhead_r", "hardware_l": "bulkhead_l",
          "bar_f": ("bulkhead_r", "bulkhead_l"), "bar_a": ("bulkhead_r", "bulkhead_l"),
          "skid_r": ("bar_f", "bar_a"), "skid_l": ("bar_f", "bar_a")}
GPS = "gps"
SKY_MASK_LIMIT = 30.0  # deg: worst elevation the craft blocks around the GPS, pods level
# pod bodies left out of the smallest gap (not of the overlap check), and why
CLEARANCE_EXEMPT = {"axle": "it turns in the joint's bearings", "boss": "it bears on the joint and carries the stop; pod.py check sweeps it"}
# Pairs of bodies that may share volume with the pods level: "a+b" in alphabetical order -> (most mm3, why). Any other
# overlap, or more than this, counts in undeclared_overlap_mm3. Left-side bodies are judged as their right-side twins.
OVERLAP_ALLOWED = {
    "pi_navio+tray": (129000, "the tray is drawn as a solid box, without its cavity"),
    "power_wiring+tray": (21700, "the tray is drawn as a solid box, without its cavity"),
    "receiver+tray": (1510, "the tray is drawn as a solid box, without its cavity"),
    "bulkhead_r+hardware_r": (5410, "a body that only spreads the bolts' mass over the bulkhead"),
    "bulkhead_r+upper_r": (2030, "two plates of the same bulkhead"),
    "coupling+upper_r": (309, "the bulkhead has no window for the joint yet"),
    "joint_block+upper_r": (239, "the bulkhead has no window for the joint yet"),
    "servo+upper_r": (36, "the bulkhead has no window for the joint yet"),
    "boom+upper_r": (236, "the tube's hole is not drawn"),
    "floor+web_a": (153, "the web's foot in the floor; its joint is not designed yet"),
    "floor+web_f": (153, "the web's foot in the floor; its joint is not designed yet"),
    "beam+boss": (1000, "one printed part, split to weigh it"),
    "beam+shroud": (1000, "one printed part, split to weigh it"),
    "boss+shroud": (1000, "one printed part, split to weigh it"),
    "beam+motor_prop": (39, "the motor is drawn full width down to its seat; pod.py check uses its real steps"),
}
WASH_LENGTH = 2 * 108.0       # downwash keep-out: the duct exit circle carried two diameters downstream
DUCT_MASS = 15.8  # the duct alone, 0.8 mm wall (tilt-pod/pod.py)
BOOM_LENGTH = 2 * 41.0  # bulkhead outer face to outer face
# the craft as designed so far: part -> its script, relative to this folder
PARTS = {"tilt-pod": "tilt-pod/pod.json", "tilt-joint": "tilt-joint/joint.json", "boom": "boom/standin.json", "tray": "tray/standin.json",
         "battery-rail": "battery-rail/standin.json", "gear": "gear/standin.json"}
# placements: part -> [(name, z-rotation deg)]; the right side is authored, the left is it turned 180° about z
PLACEMENTS = {"tilt-pod": [("pod_r", 0), ("pod_l", 180)], "tilt-joint": [("joint_r", 0), ("joint_l", 180)],
              "boom": [("boom", 0)], "tray": [("tray", 0)], "battery-rail": [("battery_rail", 0)],
              "gear": [("gear", 0)]}
