"""Shared numbers for the bicopter airframe (CAD/bicopter/PLAN.md, Shared parameters).

CAD frame: origin at the midpoint of the tilt axes, x forward, y right, z UP (PLAN.md's body frame is
FRD, z down; "below the axis" here is negative z). Lengths in mm, masses in g.
"""
# what airframe/check.py tests and how; every other value here is the design (report/README.md, Evidence)
CHECK_RULES = ("ATTACH", "CLEARANCE_EXEMPT", "COMPASS", "MAGNETIC", "OVERLAP_ALLOWED", "WASH_EXEMPT", "WASH_LENGTH", "tilt_sweep")
# The body is fixed: wall_y is the bulkhead's inner face, and the enclosure, bay, bulkheads and servo are placed from it. The reach,
# from the bulkhead's outer face to the pod's boss face, is the joint's length; the pod and the rotor axis follow from it, so R1 is
# derived. 33.4 mm gave 266 mm; tilt-joint/7 moved the servo inboard for 23.4 mm and 246 mm (the owner wants it short, 2026-12-18);
# airframe/9 makes the pod's arm the shaft, on 6701 bearings in the bulkhead's boss: 11.5 mm and 222 mm (owner, 2026-12-19)
wall_y = 38.0
reach = 11.5
# tilt-joint/7: the servo, coupling and bearings move inboard together by servo_in, so the coupling sits inside the body; the reach
# must shorten by as much to keep the pod on the axle (joint.py check measures boss_gap_mm). The two servo motors meet at about 10.9
servo_in = 10.0
POD_BOSS_TO_AXIS = 58.6     # the pod's boss face to its rotor axis, fixed by the pod's beam and duct
rotor_span = 2 * (wall_y + 3.0 + reach + POD_BOSS_TO_AXIS)   # R1
tilt_max, tilt_range = 40.0, 60.0  # deg: commanded without the balloon; hardware, which balloon flight uses in full (R2, R3). No mechanical stops (owner, 2026-12-27)
servo_travel = 60.0         # deg each way at 1000-2000 us: KST X08H Plus / X08 Plus, provisional (wiki, Bicopter Airframe: Tilt Servo)
servo_v = 8.2               # V, BEC setting; the servo's maximum is 8.4, and its speed at 7.4 is too low
tilt_sweep = (-65.0, -60.0, -45.0, -30.0, -15.0, 0.0, 15.0, 30.0, 45.0, 60.0, 65.0)  # V3; every 15°, as gear/5 showed a body can sit in the downwash between 0° and 45° only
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
    "tilt_backlash_deg": 0.5,       # free play between servo and pod: the servo's gears, the clamped coupling adding none (estimates.json)
    "tilt_deadband_deg": 0.12,      # the servo's own dead band; craft.py adds the joint's friction (tilt-joint/joint.py friction())
    "servo_stall_error_deg": 4.0,   # the error at which the servo gives its stall torque (estimates.json)
    "servo_stall_Nmm": 510.0,       # KST X08 Plus: 5.3 kg·cm at 8.4 V, 4.8 at 7.4 V, read at 8.2 V
    "body_CdA_m2": 0.010,
}
# The flight controllers' tune. TUNE_AP: ArduPilot parameters over its copter defaults and sim/bicopter/bicopter.parm
# (sim/bicopter/flights.py writes them to a parm file); ArduCopter 4.7's defaults but for roll D and yaw (firmware 0.0036; 0.18 and 0.018). It rolls by thrust
# difference, and pitches and yaws by tilt. TUNE_HOLD and TUNE_LAND: gains over sim/bicopter/balloon_control.py's and
# balloon_loss.py's GAINS, for the hold under the balloon and the landing after a burst; listed as those files set them.
# ATC_RAT_YAW_P and _I: half the 0.3 and 0.02 that SITL's copter.parm sets and earlier iterations flew. Yaw is made by the tilt
# servos, and at 0.3 their free play, or weak rotors, lose the craft with slow actuators. 0.25 still lost one corner of the actuator
# estimates; 0.20 lost none (flight-control/2)
# ATC_RAT_RLL_D: at yaw 0.15, 0.002 to 0.007 flew the seven hardest corners and 0.0075 thrashed a fast 10 N rotor (380-630 W against
# 100). Lower values leave less room in yaw: the firmware's 0.0036 lost the slow, weak, loose corner at yaw 0.18, where 0.006 did not
TUNE_AP = {"ATC_ANG_RLL_P": 4.5, "ATC_ANG_PIT_P": 4.5,
           "ATC_RAT_RLL_P": 0.135, "ATC_RAT_RLL_I": 0.135, "ATC_RAT_RLL_D": 0.006,
           "ATC_RAT_PIT_P": 0.135, "ATC_RAT_PIT_I": 0.135, "ATC_RAT_PIT_D": 0.0036,
           "ATC_RAT_YAW_P": 0.15, "ATC_RAT_YAW_I": 0.01}
TUNE_HOLD = {"pos": 0.25, "vel": 0.8, "yaw": 0.8, "yaw_rate": 2.0, "roll_damp": 0.12}
# brake: stock 1.2 left the empty craft crossing at 0.6-0.9 m/s when it landed from a sideways burst with a 300 °/s servo;
# 2.0 lands it at 0.43 (limit 0.5). servo_rate: the speed the landing controller reckons its pods swing at, the low end of
# servo-speed, so that it puts thrust along where a pod points while it swings (flight-control/1)
TUNE_LAND = {"roll": 7.0, "pitch": 6.0, "damp": 0.8, "yaw_rate": 4.0, "yaw": 1.0, "brake": 2.0, "brake_i": 0.6, "servo_rate": 300.0}
# Landing after a balloon burst (owner, 2026-12-21): 0.6 m/s down and 0.45 m/s sideways, about 1.7 times the worst descent simulated with
# the balloon (0.35 m/s) and the worst drift outside the joint-play corner (0.43 m/s); balloon_loss.LIMITS holds the controller to them
LOADS = {"gyro_Nmm": 130.0, "lip_share": 0.56, "touchdown_m_s": 0.6, "side_m_s": 0.45, "landing_kg": 0.88}  # gyroscopic moment of tilting at 600°/s at hover speed (wiki, Bicopter Design: Loads); thrust on the duct's lip
# Every printed part is ABS (owner's decision, 2026-12-16). UltiMaker ABS, printed pieces: stiffness 1962 MPa flat, 1699 upright;
# break 33.9 MPa along the layers, 19.0 across. Stress limits are half of those (wiki, Bicopter Airframe: PETG or ABS)
PRINT = {"density_g_cm3": 1.10, "E_MPa": 1950.0, "poisson": 0.35, "break_along_MPa": 33.9, "break_across_MPa": 19.0}   # printed solid
# How each printed part lies on the bed (prints.py): the script that builds it alone, its body, the side down in that
# script's frame, and how many are printed. The parts' own notes give the layer direction; where they leave the side open
# (pod, bay floor, web) the side with less overhang was taken (2026-12-18)
PRINTS = {"pod": ("tilt-pod/print.json", "pod", (0, 0, -1), 2),              # standing on the duct's rim, lip up (owner, 2026-12-27)
          "bulkhead": ("boom/print.json", "bulkhead_r", (0, 0, -1), 2),      # laid flat; the left one is its mirror
          "joint block": ("tilt-joint/block.json", "joint_block", (0, 0, -1), 2),  # nose down
          "tray": ("tray/tray.json", "tray", (0, 0, -1), 1),                 # floor down
          "bay floor": ("battery-rail/bay.json", "floor", (0, 0, 1), 1),     # flat
          "bay web": ("battery-rail/bay.json", "web_f", (-1, 0, 0), 1)}      # flat on its face
TUBE_E_MPa = 20000.0    # glass-fibre tube along its length; a low figure, as wound tube is softer than pultruded

# Tilt joint (tilt-joint/joint.py), right side, in the CAD frame. Servo: KST X08 Plus datasheet, 2021/03.
JOINT = {
    "case_top": wall_y, "servo_in": servo_in, "case_h": 16.8, "case_x": (-17.4, 6.1),   # the servo's output face at the bulkhead's inner
    # face, less servo_in
    "flange_below_top": 5.3, "flange_t": 1.0, "flange_x": (-20.4, 9.1), "flange_holes_x": (7.6, -18.9), "flange_hole_z": 2.5,
    "spline_r": 1.95, "spline_l": 3.2,
    # beam coupling, 4 mm bores, clamp type: 12.7 x 19.1 mm (Ruland, Huco). One hub clamps straight onto the spline
    "coupling_r": 6.35, "coupling_l": 19.1, "coupling_gap": 0.3, "clamp_from_end": 2.4, "clamp_x": 4.2,
    "bearing_gap": 0.6, "collar_r": 4.0, "collar_l": 5.0, "axle_end": wall_y + 10.0 - servo_in,
    "bulkhead_out": wall_y + 3.0, "plate_t": 5.0, "plate_x": (-24.5, 15.0), "plate_z": 14.0,
    "bolt_x": (11.0, -20.5), "bolt_z": 10.5, "bolt_hole_r": 1.4,  # M2.5
    "barrel_r": 9.0, "cavity_r": 7.0, "ear_relief_r": 6.55, "skirt_r": 12.0, "skirt_h": 8.0, "nose_r": 8.0,
    "nose_thin_r": 6.0, "stop_l": 3.0, "tab_half_deg": 15.0, "stop_deg": 65.0,   # the last three: the stop of the old axle drive's block
    "ear_fore": (6.3, 11.0), "ear_aft": (-22.3, -17.6), "ear_z": 4.4, "screw_pilot_r": 0.55, "screw_depth": 5.2,  # M1.4
    "clamp_window": 5.5, "collar_hole_r": 1.5, "window_gap": 0.3, "window_coupling_gap": 0.65,
    # variants (tilt-joint/6): "ball" bearings with a collar, or "plain": the axle turns in the printed block, the pod's boss and the
    # coupling hold it along its axis. Servo held by 4 screws or 2 across a diagonal. The block "bolt"ed through the bulkhead into nuts,
    # or held by thread-forming "screw"s driven from inside the bulkhead into pilot holes in its plate
    "pivot": "ball", "servo_screws": 2, "mount": "screw", "bore_gap": 0.1, "pilot_r": 1.05,   # pilot: M2.5 thread-forming in ABS
    # airframe/9: "axle" (a steel axle in the block's bearings, through a beam coupling) or "shaft": the pod's arm goes on as a
    # printed shaft through a greased bushing bored in a boss of the bulkhead, and the servo's horn is screwed to its end. The
    # boss, the servo's ears and the stop's sector are then printed with the bulkhead; there is no block, axle, bearing or coupling
    "drive": "shaft", "shaft_r": 5.985, "boss_in": 6.0, "boss_out": 8.0, "boss_wall": 2.8, "shaft_gap": 0.1, "seat_l": 4.0,
    # airframe/9: with "shaft_bearing", the shaft turns in two 6701 ball bearings (12 x 18 x 4 mm) pressed into pockets at the boss's
    # ends, in place of the greased bore (wiki: bearings-for-tilt-joints)
    "shaft_bearing": True, "shaft_bearing_d": 18.0, "shaft_bearing_w": 4.0, "shaft_bearing_bore": 12.0,
    # shaft_r: a slip fit in the 6701's 12 mm bore (shaft_bearing_bore): the load stands still on the inner ring, so a loose
    # fit does not let it creep round, and a press fit would hold the ABS at about 26 MPa per 0.1 mm, past its creep strength.
    # (at r 6.0 and below, the shaft's end face lay on a surface of the duct wall and Gmsh failed: pod.py ends it deeper)
    "horn_r": 8.0, "horn_t": 2.0, "horn_gap": 0.6,   # horn_gap: shaft drive, horn to boss end (airframe/9: 0.5 sat at B2's limit)
    "horn_hub": 1.5, "horn_screw_r": 4.5, "slab_r": 20.0,
    "friction": {"ball": 0.003, "plain": 0.35, "shaft": 0.12},   # shaft: greased ABS on ABS (estimates.json)   # at the axle's radius: shielded ball bearings; dry ABS on steel (estimates.json)
}

# Tilt pod (tilt-pod/pod.py), right side, in the pod's frame: the origin on the tilt axis under the rotor, y outboard
POD = {
    "plate_top": 1.0, "plate_t": 3.5, "hub_r": 11.2, "hub_hole_r": 5.1,   # motor seat; its top puts the blades in the duct's band
    "bolt_hole_r": 1.6, "bolt_head_r": 2.85, "bolt_head_h": 1.65, "bolt_l": 8.0,   # M3 x 8 button heads, from below
    "wall": 0.8,                                           # duct wall, thinned from outside v3's airflow surface; two print lines
    # the arm from the duct's wall to the seat is a streamlined strut with the three motor wires inside it (wiki: duct-arm). "beam": the 7 x 8 mm
    # beam up to tilt-pod/8. tilt-pod/12: it lies between the duct's rim and the blades, none of it below the rim (owner, 2026-12-27)
    "arm": "slim", "arm_w": 5.4, "arm_tail": 0.8,                     # streamlined across the jet: its width and its blunt tail
    "arm_low": -6.0, "arm_top": 13.0,                                 # its tail, at the duct's rim, and its nose, under the blades: heights over the tilt axis
    "arm_end": 9.5,                                                   # its far end, inside the seat: at 11 it grazed the seat's round edge and Gmsh failed
    "arm_seat": 3.9, "arm_drop": (-25.0, -15.5), "arm_clear": 10.9,   # its nose comes down to this under the motor's bell, over this y, and goes on to the motor's base, with this radius left free for it
    "arm_root": -53.6, "arm_cone": -43.0,                             # its end, in the duct's wall; where the shaft's taper has gone into it, y
    "arm_flare": 0.0, "arm_flare_y": (-53.6, -40.0),                  # tilt-pod/13: none, not needed. How much wider it is at the duct's wall, and the y over which that fades
    "hub_low": -6.2,                                                  # the seat's underside, trimmed at arm_low; the screws' heads lie in pockets
    "arm_neck": 3.0, "arm_neck_y": (-27.0, -19.0, -11.0, -5.0),       # and at the motor's end, in slow air, where the wires' channel opens: they lie between two cheeks
    "wire_r": 1.15, "chan_gap": 0.25, "chan_skin": 0.85,              # 18 AWG over its insulation (estimates.json, motor-wire), the channel's play, and the thinnest print beside it
    # tilt-pod/13 (owner's idea, 2026-12-27): the wires lie one above another in the arm round chan_z, turn down in that plane outside the
    # duct's wall, and leave under the shaft towards the ESC. bend_r: the slot's inner edge; chan_out: its outer edge, y; chan_end: at the motor, y
    "chan_z": 5.2, "bend_r": 3.5, "chan_out": -60.65, "chan_end": -10.0,
    # the hood over the bend, on the shaft between the duct's wall and the joint's boss: the print beside the wires and over them
    "hood_in": -53.2, "hood_cheek": 1.6, "hood_roof": 1.2,
    "loop_l": 57.0, "loop_tie": (2.4, wall_y + 12.5, -51.0),            # each wire's free length from the slot to a tie on the rail under the ESC: the pitch of the wires there (x), y in the CAD frame, z
    "beam_h": 8.0, "beam_w": 7.0,                          # the beam: grips the axle and runs to the motor seat
    "hump_z": 4.2, "hump_y": (-37.0, -11.5),               # the beam's top past the axle, below the motor's bell
    "gusset": (4.0, 8.0),                                  # flare each side where the beam meets the seat: across, along
    "keel_w": 5.0, "keel_end": 11.0,                       # the beam goes on under the seat, between the screw heads
    "grip_end": -33.0, "axle_gap": 0.5, "boss_r": 4.5, "boss_face": wall_y + 3.0 + 8.0 + 0.6,   # the hood ends 0.6 mm off the joint's boss (JOINT boss_out)
    "spigot_r": 2.9, "spigot_face": wall_y + 2.65 + reach,  # faces in the CAD frame
    "grub_y": (-49.0, -41.0), "flat": 0.5, "nut": (5.5, 1.8), "nut_slot": (5.7, 2.0), "nut_skin": 0.8, "grub_floor": 2.5,  # M3 x 5 grubs, DIN 562 nuts
    "grub_boss_w": 9.0, "grub_boss_y": (-53.0, -37.0),
    "spoke_w": 1.2, "spoke_z": (-6.0, -1.0), "spoke_end": 54.05,   # at fore, aft and outboard; on the print's bed. The end is inside the duct's leaning wall: 53.9 to 54.7 at the rim, 53.4 to 54.2 at the spokes' top
    "esc": (5.0, 30.0, 10.0), "esc_y": 31.0, "esc_top": 1.5,   # on edge against the outboard spoke, tied on. Size and 8 g estimated
    "prop_r": 50.5, "prop_z": (18.0, 24.0), "bell_z": (5.0, 18.0), "base_r": 10.5,   # CAD/models/stealth_2207_2450kV.scad on the seat
}

# Bulkhead (boom/bulkhead.py), right side, in the CAD frame: one print, flat. Above z = low_top it is a solid plate round the joint;
# below, members of width `w` and depth `t_low` between the nodes, with `skin` left in the bays (0: open)
BULKHEAD = {
    "in": wall_y, "t": 3.0, "t_low": 3.0, "w": 3.0, "skin": 0.0, "low_top": -15.5,
    "low_x": 45.0, "bottom": -102.0, "up_x": (-28.0, 18.5), "up_top": 22.0,
    "window_gap": 0.3, "coupling_gap": 0.65, "bolt_hole_r": 1.4,
    "socket_r": 7.5, "socket_l": 6.0, "tube_gap": 0.1,       # the tie tube's socket, inboard, bonded
    "rail_z": (-21.0, -50.0, -98.5), "side_x": 42.0, "top_x": (-25.0, 15.5), "mid_x": -4.75,
    "tray_holes": ((-25.0, -21.0), (15.5, -21.0), (-40.0, -47.0), (40.0, -47.0)), "node_r": 4.5,   # the upper two right under the joint
    # legs: a column outboard of each lower corner, holding a wire foot in a blind hole drilled up from below (gear/gear.py). It reaches
    # up to just under the enclosure's lower screw, so that the wire's moment, out of the plate's plane, goes up the column and not
    # through the thin truss (boom/7)
    "foot_x": 40.0, "foot": (10.0, 10.0, 52.0),   # airframe/11: under the 0.6 m/s landing, 10 gives 12.4 MPa at the root (G6) and 9.5 fails with friction 0.8
    "foot_hole_r": 1.3,
    # boom/10: the ESC's clip on the outer face, across the open bay under the joint (owner, 2026-12-25). The ESC's lower edge tucks under a lip
    # on the middle rail; a bar along its upper edge, rooted on the aft diagonal and free at its fore end, springs up and snaps over it. The
    # bar bends in the plate's plane, along the print's layers. Its ends are open for the wires. None: no clip
    "clip": {"esc": (32.0, 6.0, 19.0), "gap": 0.2, "wall": 1.6, "lip": 1.2, "lip_t": 1.2, "bar_t": 1.6, "bar_x": (-20.5, 7.0), "bite_x": -4.0,
             "stop": 1.6, "stop_h": 3.0},
    "floor_tie": True,      # the battery floor is bolted along both bottom rails and ties them across: strength.py holds them in y
}

# Enclosure (tray/tray.py): one ABS print, open at the top, floor down (its layers square to z). Fore and aft walls, a rail along each
# side and a boss at each of the bulkheads' screws (BULKHEAD tray_holes), where heat-set M2 inserts take the screws driven from outside.
# The sides stop side_gap short of the bulkheads, so that only the bosses bear on them. The Pi stands on four printed standoffs.
TRAY = {
    "x": (-45.0, 45.0), "floor_top": -50.0, "floor_t": 1.0, "wall_t": 0.8, "top": -20.0,   # the walls end at the rails;
    # the floor 1.0 mm again (tray/8): battery-rail/6's corner bending at 1 mm came before boss_to_wall; with it, 8 MPa of 17
    # walls 0.8 mm, two lines of a 0.4 mm nozzle (tray/8, for the 12 g budget)
    # width (y), height (z) and height of the centre of the rail along each side. It carries the upper bosses' sideways load to the
    # walls by bending flat, so it is wide in y, up to the Pi's side (tray/6: 3 x 4 mm gave 31.1 Hz, 8 x 2 mm 32.7 Hz;
    # tray/8: 4.5 x 2 mm, 67 Hz once the bulkheads carry the frame; 4 x 2 mm would not mesh)
    "rail": (4.5, 2.0, -21.0),
    "brace": False,                     # diagonals in each side, from the upper bosses down to the floor's corners
    "corner_pad": (32.0, 22.0, 0.0),   # from |x|, from |y|, thickness of a pad under each corner (battery-rail/6 tried 1 mm; the thicker floor does more)
    "boss_to_wall": True,   # battery-rail/6: the lower bosses, alone on the 1 mm floor, reached 21 MPa where the legs' moment comes in
    "boss_r": 4.2, "boss_l": 5.5, "insert_r": 1.6, "insert_l": 5.0, "side_gap": 0.2,   # boss 0.5 mm longer than the insert: a blind hole (tray/8)
    "standoff_r": 2.5, "pilot_r": 1.1,
    # [(x range, y range)] cut from the floor: its middle, under the wiring, which is strapped across it. Bays beside it (tray/6) and
    # forward of the Pi's standoffs put 20-27 MPa at their corners once the floor's landing loads were in the model (battery-rail/6)
    "floor_holes": [((-27.0, 27.0), (-20.0, 20.0))],
    # ports: x, y and z ranges cut through the walls; the Pi's USB and Ethernet face forward, its SD card aft (R12)
    # a USB-A lead's moulded plug, at the Pi's upper port of the outer stack (y, z); the Ethernet and the other stack lie beside it
    "usb_plug": ((-24.0, -8.0), (-33.5, -25.5)),
    "openings": {"usb": ((43.0, 46.0), (-26.0, 26.0), (-41.0, -24.0)), "sd": ((-46.0, -43.0), (-8.0, 8.0), (-46.5, -41.5)),
                  "aft": ((-46.0, -43.0), (-29.0, 29.0), (-40.0, -23.0))},   # a window, for mass
}

# Battery bay (battery-rail/bay.py): an ABS floor welded (solvent) along the bulkheads' bottom rails and an X-braced fore web.
# The floor is a flat truss: a lip on each rail's inner face (lip: thickness in y, height), cross beams under the battery
# (beam: width in x, height), end bars and an X across (width, height), and a plate the position sensor hangs under. The web
# (thickness in x, member width) stands on the fore end bar and reaches up to under the enclosure's floor. Aft is open for the battery.
BAY = {
    "lip_x": 43.0, "lip": (1.2, 5.0), "lip_lift": 0.0,
    "beam_x": (-30.0, 30.0), "beam": (5.0, 5.0), "end_bar": (3.0, 4.0), "diagonal": (3.0, 3.0),
    "sensor_plate": (32.0, 22.0), "sensor_plate_t": 1.0,
    "web_x": 41.5, "web_t": 1.5, "web_w": 4.0, "web_top": -52.0,
}

# Landing gear (gear/gear.py): four steel spring-wire feet, each a 90° arc that leaves its leg straight down and meets the floor level.
# The straight end is roughened and glued into the leg's blind hole (glue weightless). Each arc lies in a vertical plane turned
# out from x by the angle that puts its tip at tip_y: R10's stance needs y ≥ 75, and the downwash keep-out starts at 79.1
GEAR = {
    "wire_d": 2.5, "R": 60.0, "socket_l": 21.0, "tip_y": 76.5,
    "E_MPa": 207000.0, "density_g_cm3": 7.85,
    # music wire, ASTM A228: least tensile strength at 2.0 mm, scaled by d^-0.145 (Shigley, Table 10-4); a static bend may reach 0.78 of it
    # (Shigley, torsion springs: Sy = 0.78 Sut for music wire; applied so in a Purdue ME 354 exam solution, textbook page not rechecked)
    "Sut_MPa_2mm": 1950.0, "Sut_exp": 0.145, "bend_share": 0.78,
    "floor_mu": 0.5,        # friction at the tip, sideways, while the craft slides at touchdown: the most the floor can give
    "side_stiffness": 1.0,  # the arc's sideways stiffness at the tip over its vertical one; an estimate (estimates.json)
}

# v3 duct (CAD/quad/ducted-motor-mount/gen_ducted_mount.V3)
duct_h = 41.0
# the duct's mid-height above the tilt axis. The duct's rim is then 6 mm under the axis, level with the underside of the 12 mm shaft: nothing of the pod
# is below the rim, and the pod prints standing on it (owner, 2026-12-27). It was 17.5 up to airframe/14, set by an older arm. Heights in POD go with it
duct_z = 14.5
mass_limit = 610.0              # R0 (owner, 2026-12-24: 610 g before wiring; held here with the wiring counted)
com_below_axis = (30.0, 50.0)   # R7

# What the "power_wiring" stand-in is made of, 45.8 g (sources and doubts: wiki, Bicopter Airframe, Mass). Totals are plain numbers
# below, as `tool ranges` varies them:
#   26.0  Emlid's Navio2 power module with its XT60s: one owner's weighing
#   10.8  four ESC leads of 0.18 m, 18 AWG silicone at 15 g/m (16 AWG: 21), for 30 A bursts and 13.5 A in the powered landing
#    4.0  regulator, 4S to 8.2 V, 3.3 A, for the servos (Pololu D30V33MAS); weight not published, judged by its 23 x 30 mm board
#    5.0  ESC signal leads 2, regulator leads 1, solder, sleeves and ties 2: estimated
# The capacitors, 2.7 g each (470 uF 35 V, 10 x 20 mm; listings 2.0 and 2.7 g), are weighed with the ESCs, in the pods.

# Stand-in bodies: name -> (mass g, centre [x, y, z], size [x, y, z]), right side for the paired parts.
# Masses are estimates (estimates.json) or the designed parts'. The simulator flies these too: craft.py weighs the same parts as airframe/check.py layout.
STANDINS = {
    # No carbon or metal in the structure (R13). A glass-fibre tube ties the bulkheads' tops, and the enclosure is structural.
    # Axles and bearings stay steel.
    "tilt-pod": {"motor_prop": (38.5, [0, 0, 12.5], None),  # duct (DUCT_MASS) added by the generator
                 # tilt-pod/pod.py's beam, seat, spokes and boss (5.5 cm³) with 4.1 g of M3 screws and nuts; a box round the beam
                 "beam": (5.5 * PRINT["density_g_cm3"] + 4.1, [0, -28, 0], [7, 62, 11]),
                 "axle": (4.9, [0, -59.25, 0], None)},  # 4 mm steel, 51.5 mm: from the beam through both bearings into the coupling
    "tilt-joint": {"joint_block": (11.5, [-4.75, wall_y + 15 - servo_in / 2, 0], [39.5, 40.7, 28]),  # box round joint.py's block; standin.json only
                   "bearing_in": (1.0, [0, wall_y + 22 - servo_in, 0], [10.3, 4, 10.3]), "bearing_out": (1.0, [0, wall_y + 34 - servo_in, 0], [10.3, 4, 10.3]),
                   "collar": (1.5, [0, wall_y + 29.5 - servo_in, 0], [8, 5, 8]),
                   "coupling": (5.0, [0, wall_y + 9.85 - servo_in, 0], [12.7, 19.1, 12.7]),  # on the servo's spline, through the bulkhead. Mass estimated
                   # KST X08H Plus / X08 Plus, 9 g by its datasheet, split 6 + 3 by estimate. Shaft on the axis, 6.1 mm
                   # from the case's end; the case's top is on the bulkhead's inner face; the motor reaches 27.1 mm
                   # from that top. Its long side points aft on the right and, turned with the placement, forward on
                   # the left; in the build both can point aft, as the case is symmetrical in z.
                   "servo": (6.0, [-5.65, wall_y - 8.4 - servo_in, 0], [23.5, 16.8, 8]),
                   "servo_motor": (3.0, [-13.2, wall_y - 21.95 - servo_in, 0], [7.5, 10.3, 7.5])},
    # the bulkheads themselves are boom/bulkhead.py's
    "boom": {"boom": (7.3, [0, 0, 14.0], None),  # glass-fibre tube 10 × 1 mm through the bulkhead tops, y ±(wall_y + 3)
             # bolts and inserts (housings, servos, tray, floor, bars), about 16 M2–M2.5, spread on the bulkheads
             "hardware_r": (3.0, [0, wall_y + 1.5, -43], [86, 3, 20]), "hardware_l": (3.0, [0, -wall_y - 1.5, -43], [86, 3, 20]),
             # airframe/13: the ESCs, flat on the bulkheads' outer faces under the shaft's boss, inboard of the arms (owner, 2026-12-23). Lumenier
             # 36 A, 6 g listed without wires, and a 2.7 g capacitor, which is not drawn. Held by BULKHEAD clip
             "esc_r": (8.7, [0, wall_y + 3.0 + 3.0, -38.8], [32, 6, 19]), "esc_l": (8.7, [0, -wall_y - 3.0 - 3.0, -38.8], [32, 6, 19])},
    "tray": {"tray": (12.0, [0, 0, -32.5], [90, 76, 35]),  # lid (structural) and floor; the bulkheads are its sides
             "pi_navio": (69.0, [0, 0, -29], [85, 56, 27]),  # Navio2 on top, near the tilt axis (R8)
             "power_wiring": (45.8, [0, 0, -47], [60, 42, 6]),   # between the Pi's standoffs
             "receiver": (5.0, [37.0, 0, -47.5], [12, 20, 5])},  # inside the fore wall
    "battery-rail": {"position_sensor": (5.5, [0, 0, -104.5], [30, 18, 15]),  # looks down from under the floor, for R17: MicoAir MTF-01 optical flow and range, 4.5 g and a 1 g lead
                     # the floor and the fore web are battery-rail/bay.py's; the battery slides out aft, strapped
                     # Ovonic 4S 1550 mAh 100C (owner, 2026-12-23), as listed; its underside stays on the cross beams at z = -95
                     "battery": (184.0, [0, 0, -77.5], [72, 37, 35])},
    # the gear is gear/gear.py's
}
COMPASS = "pi_navio"
MAGNETIC = ("servo", "servo_motor", "esc_r", "esc_l", "motor_prop", "battery")  # current and magnet sources (R13)
# body -> the body or bodies that carry it. A carrier named _r is the same-side one for a left placement; a
# carrier in another part is found in the placement on the same side.
ATTACH = {"beam": "shroud", "boss": "beam", "motor_prop": "beam", "esc_r": "bulkhead_r", "esc_l": "bulkhead_l", "axle": ("bearing_in", "bearing_out"), "bearing_in": "joint_block", "bearing_out": "joint_block",
          "collar": "bearing_out",
          "joint_block": "bulkhead_r", "servo": "joint_block", "servo_motor": "servo", "coupling": ("servo", "axle"),  # must clear joint_block and the bulkhead
          "boom": ("bulkhead_r", "bulkhead_l"),
          "tray": ("bulkhead_r", "bulkhead_l"), "position_sensor": "floor",
          "web_f": ("floor", "bulkhead_r", "bulkhead_l"), "pi_navio": "tray", "power_wiring": "tray",
          "receiver": "tray", "floor": ("bulkhead_r", "bulkhead_l"), "battery": "floor",
          "hardware_r": "bulkhead_r", "hardware_l": "bulkhead_l",
          "foot_fr_stem": "bulkhead_r", "foot_ar_stem": "bulkhead_r", "foot_fl_stem": "bulkhead_l", "foot_al_stem": "bulkhead_l",
          "foot_fr": "foot_fr_stem", "foot_ar": "foot_ar_stem", "foot_fl": "foot_fl_stem", "foot_al": "foot_al_stem"}
if JOINT["pivot"] == "plain":   # no bearings or collar: the axle turns in the block
    for _b in ("bearing_in", "bearing_out", "collar"):
        STANDINS["tilt-joint"].pop(_b)
        ATTACH.pop(_b)
    ATTACH["axle"] = "joint_block"
if JOINT["drive"] == "shaft":   # the arm is the shaft: no axle, bearings, collar, coupling or block; the boss is the bulkhead's
    for _b in ("bearing_in", "bearing_out", "collar", "coupling", "joint_block"):
        STANDINS["tilt-joint"].pop(_b, None)
        ATTACH.pop(_b, None)
    STANDINS["tilt-pod"].pop("axle", None)
    _m, _c, _s = STANDINS["tilt-pod"]["beam"]   # the printed shaft, about 28 mm of 12.1 mm ABS, on the beam: 3.5 g by its volume
    STANDINS["tilt-pod"]["beam"] = (_m + 3.5, _c, _s)
    ATTACH.pop("axle", None)
    _hg = JOINT["horn_gap"]
    STANDINS["tilt-joint"]["horn"] = (1.0, [0, wall_y - JOINT["boss_in"] - _hg - JOINT["horn_t"] / 2, 0], [16, 2, 16])   # the servo's disc horn; 1 g estimated
    for _b in ("servo", "servo_motor"):   # their output face follows the horn: servo_in assumed a 0.5 mm gap
        _m, _c, _s = STANDINS["tilt-joint"][_b]
        STANDINS["tilt-joint"][_b] = (_m, [_c[0], _c[1] - (_hg - 0.5), _c[2]], _s)
    ATTACH.update({"servo": "bulkhead_r", "horn": ("servo", "boss")})
    if JOINT["shaft_bearing"]:   # two 6701ZZ, about 3 g each (distributor listings), in the boss's end pockets
        _w = JOINT["shaft_bearing_w"]
        for _b, _y in (("bearing_in", wall_y - JOINT["boss_in"] + _w / 2), ("bearing_out", JOINT["bulkhead_out"] + JOINT["boss_out"] - _w / 2)):
            STANDINS["tilt-joint"][_b] = (3.0, [0, _y, 0], [18, _w, 18])
            ATTACH[_b] = "bulkhead_r"
# pod bodies left out of the smallest gap (not of the overlap check), and why
CLEARANCE_EXEMPT = {"axle": "it turns in the joint's bearings", "boss": "it bears on the joint and carries the stop; pod.py check sweeps it"}
# Pairs of bodies that may share volume with the pods level: "a+b" in alphabetical order -> (most mm3, why). Any other
# overlap, or more than this, counts in undeclared_overlap_mm3. Left-side bodies are judged as their right-side twins.
OVERLAP_ALLOWED = {
    "bulkhead_r+hardware_r": (1830, "a body that only spreads the bolts' mass over the bulkhead"),
    "beam+boss": (1000, "one printed part, split to weigh it"),
    "beam+shroud": (1000, "one printed part, split to weigh it"),
    "boss+shroud": (1000, "one printed part, split to weigh it"),
    "beam+motor_prop": (39, "the motor is drawn full width down to its seat; pod.py check uses its real steps"),
}
# bodies the downwash keep-out excuses, by name prefix after the part: the owner's ruling, 2026-12-19. The wire feet are thin and round,
# so their drag is negligible, and they are usually out of the flow: in the simulated hold against a 1.3 m/s draught the pods sit
# near 17° and pass 20° for 15 % of the flight, and the jet reaches the feet somewhere between 15° and 30°
WASH_EXEMPT = {"foot_": "round 2 mm wire, negligible drag, usually out of the flow (owner, 2026-12-19)"}
WASH_LENGTH = 2 * 108.0       # downwash keep-out: the duct exit circle carried two diameters downstream
DUCT_MASS = 12.44 * PRINT["density_g_cm3"]  # the duct alone: 12.44 cm³ with the 0.8 mm wall (tilt-pod/pod.py)
BOOM_LENGTH = 2 * (wall_y + 3.0)  # bulkhead outer face to outer face
# the craft as designed so far: part -> its script, relative to this folder
PARTS = {"tilt-pod": "tilt-pod/pod.json", "tilt-joint": "tilt-joint/joint.json", "boom": "boom/frame.json", "tray": "tray/tray.json",
         "battery-rail": "battery-rail/bay.json", "gear": "gear/gear.json"}
# placements: part -> [(name, z-rotation deg)]; the right side is authored, the left is it turned 180° about z
PLACEMENTS = {"tilt-pod": [("pod_r", 0), ("pod_l", 180)], "tilt-joint": [("joint_r", 0), ("joint_l", 180)],
              "boom": [("boom", 0)], "tray": [("tray", 0)], "battery-rail": [("battery_rail", 0)],
              "gear": [("gear", 0)]}
