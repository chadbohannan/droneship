"""Rigid-body physics for a two-rotor tilting copter with an optional balloon and hanging load.

Frames: world is NED, body is FRD, origin at the midpoint of the rotor tilt axis.
The state is integrated about the inertial centre, which includes the balloon's added air mass.
"""

import copy
import json
import math
import os

import numpy as np


CRAFT = ("components", "imu_pos_m", "gear_pos_m", "rotors", "tilt", "drag")


def load_params(path, overrides=()):
    """Parameters from `path`, with the craft from the file it names as "craft" (made by CAD/bicopter/craft.py)."""
    with open(path) as f:
        params = json.load(f)
    if "craft" in params:
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), params["craft"])) as f:
            craft = json.load(f)
        for key in CRAFT:
            params[key] = {**params.get(key, {}), **craft[key]} if isinstance(craft[key], dict) else craft[key]
    for item in overrides:
        key, value = item.split("=", 1)
        node = params
        parts = key.split(".")
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = json.loads(value)
    return params


def cross(a, b):
    """np.cross of two 3-vectors, which spends most of a step's time on generality."""
    (a0, a1, a2), (b0, b1, b2) = a.tolist(), b.tolist()
    return np.array([a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0])


# --- quaternion helpers (w, x, y, z), body to world ---

def quat_to_dcm(q):
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])


def quat_from_euler(roll, pitch, yaw):
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return np.array([
        cr * cp * cy + sr * sp * sy,
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
    ])


def quat_to_euler(q):
    w, x, y, z = q
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return roll, pitch, yaw


def quat_integrate(q, omega_body, dt):
    wx, wy, wz = omega_body
    omega_mat = np.array([
        [0, -wx, -wy, -wz],
        [wx, 0, wz, -wy],
        [wy, -wz, 0, wx],
        [wz, wy, -wx, 0],
    ])
    q = q + 0.5 * dt * omega_mat @ q
    return q / np.linalg.norm(q)


def box_inertia(mass, size):
    lx, ly, lz = size
    return mass / 12.0 * np.diag([ly * ly + lz * lz, lx * lx + lz * lz, lx * lx + ly * ly])


def point_inertia(mass, r):
    return mass * (np.dot(r, r) * np.eye(3) - np.outer(r, r))


class Bicopter:
    def __init__(self, params):
        self.p = copy.deepcopy(params)
        p = self.p
        self.g = p["gravity_m_s2"]
        self.rho = p["air_density_kg_m3"]
        self.load_pos = np.array([0.0, 0.0, p["load"]["hang_m"]])
        self.balloon_lost = False
        self.touchdown_m_s = None  # vertical speed at the latest contact with the ground
        self.build_masses()

        rot = p["rotors"]
        self.k_thrust = rot["max_thrust_N"] / rot["max_omega_rad_s"] ** 2
        self.rotor_names = ("right", "left")
        self.imu_pos = np.array(p["imu_pos_m"], float)
        self.gear_pos = np.array(p["gear_pos_m"], float)
        if p["load"]["mass_kg"] > 0 and self.load_pos[2] > self.gear_pos[2]:
            self.gear_pos = self.load_pos.copy()
        self.reset()

    def build_masses(self):
        """Mass, centres, inertia and buoyancy, with the balloon as it is now."""
        p = self.p
        # real masses: (mass, position, own inertia)
        masses = []
        for c in p["components"]:
            own = np.array(c["inertia_kg_m2"], float) if "inertia_kg_m2" in c else box_inertia(c["mass_kg"], c.get("size_m", [0, 0, 0]))
            masses.append((c["mass_kg"], np.array(c["pos_m"], float), own))

        load = p["load"]
        if load["mass_kg"] > 0:
            masses.append((load["mass_kg"], self.load_pos, np.zeros((3, 3))))

        b = p["balloon"]
        self.has_balloon = b["diameter_m"] > 0 and not self.balloon_lost
        if self.balloon_lost:  # the empty envelope hangs at its mount
            masses.append((b["envelope_mass_kg"], np.array([0.0, 0.0, -b["mount_gap_m"]]), np.zeros((3, 3))))
        self.balloon_added_mass = 0.0
        self.buoyancy_N = 0.0
        if self.has_balloon:
            r = b["diameter_m"] / 2
            volume = 4.0 / 3.0 * math.pi * r ** 3
            self.balloon_pos = np.array([0.0, 0.0, -(b["mount_gap_m"] + r)])
            self.balloon_area = math.pi * r * r
            self.buoyancy_N = self.rho * volume * self.g
            gas_mass = b["gas_density_kg_m3"] * volume
            balloon_mass = gas_mass + b["envelope_mass_kg"]
            shell = (2.0 / 3.0) * balloon_mass * r * r * np.eye(3)
            masses.append((balloon_mass, self.balloon_pos, shell))
            self.balloon_added_mass = b["added_mass_coeff"] * self.rho * volume

        self.mass = sum(m for m, _, _ in masses)
        self.cog = sum(m * r for m, r, _ in masses) / self.mass

        # inertial centre and inertia include the balloon's added air mass (weightless)
        inertial = list(masses)
        if self.has_balloon:
            inertial.append((self.balloon_added_mass, self.balloon_pos, np.zeros((3, 3))))
        self.inertial_mass = sum(m for m, _, _ in inertial)
        self.cin = sum(m * r for m, r, _ in inertial) / self.inertial_mass
        inertia = np.zeros((3, 3))
        for m, r, own in inertial:
            inertia += own + point_inertia(m, r - self.cin)
        self.inertia = inertia
        self.inertia_inv = np.linalg.inv(inertia)

    def lose_balloon(self):
        """The balloon bursts: its gas, lift, drag and added air mass go at once and the envelope stays. The motion carries on."""
        dcm, old = quat_to_dcm(self.q), self.cin
        self.balloon_lost = True
        self.build_masses()
        self.pos = self.pos + dcm @ (self.cin - old)
        self.vel = self.vel + dcm @ cross(self.omega, self.cin - old)

    # --- derived figures ---

    def weight_N(self):
        return self.mass * self.g

    def net_weight_N(self):
        return self.weight_N() - self.buoyancy_N

    def hover_throttle(self):
        per_rotor = self.net_weight_N() / 2
        rot = self.p["rotors"]
        if per_rotor <= 0:
            return 0.0
        return math.sqrt(per_rotor / rot["max_thrust_N"])

    # --- state ---

    def reset(self, position_ned=(0.0, 0.0, 0.0), euler=(0.0, 0.0, 0.0)):
        """position_ned is the gear point; 0 down is on the ground."""
        self.q = quat_from_euler(*euler)
        dcm = quat_to_dcm(self.q)
        self.pos = np.array(position_ned, float) + dcm @ (self.cin - self.gear_pos)
        self.vel = np.zeros(3)
        self.omega = np.zeros(3)
        self.rotor_omega = {n: 0.0 for n in self.rotor_names}
        self.tilt = {n: 0.0 for n in self.rotor_names}    # the pod, which the thrust follows
        self.servo = {n: 0.0 for n in self.rotor_names}   # the servo's output; the pod lags it by up to half the free play
        self.energy = {"rotor_J": 0.0, "spinup_J": 0.0, "friction_J": 0.0, "servo_travel_rad": 0.0}   # since the reset
        self.time = 0.0
        self.accel_world = np.zeros(3)
        self.omega_dot = np.zeros(3)
        self.on_ground = position_ned[2] >= 0.0

    def point_world(self, r_body):
        return self.pos + quat_to_dcm(self.q) @ (r_body - self.cin)

    def wind(self):
        w = self.p["wind"]
        v = np.array(w["ned_m_s"], float)
        if w["gust_start_s"] <= self.time < w["gust_start_s"] + w["gust_duration_s"]:
            v = v + np.array(w["gust_ned_m_s"], float)
        return v

    # --- dynamics ---

    def step(self, pwm, dt):
        p = self.p
        rot = p["rotors"]
        tilt_cfg = p["tilt"]
        release = p["balloon"].get("release_ch")
        if release and self.has_balloon and pwm[release - 1] > 1700:
            self.lose_balloon()
        dcm = quat_to_dcm(self.q)
        dcm_t = dcm.T

        force_body = np.zeros(3)
        torque_body = np.zeros(3)

        def apply(f_body, r_body):
            nonlocal force_body, torque_body
            force_body += f_body
            torque_body += cross(r_body - self.cin, f_body)

        for name in self.rotor_names:
            r_cfg = rot[name]
            throttle = (pwm[r_cfg["throttle_ch"] - 1] - 1000) / 1000.0
            throttle = min(max(throttle, 0.0), 1.0)
            target = throttle * rot["max_omega_rad_s"]
            alpha = min(dt / rot["motor_time_constant_s"], 1.0)
            w0 = self.rotor_omega[name]
            self.rotor_omega[name] += (target - self.rotor_omega[name]) * alpha
            w1 = self.rotor_omega[name]
            # shaft power: the prop's drag torque times its speed, plus the work spinning it up (not recovered on slowing)
            self.energy["rotor_J"] += rot["torque_to_thrust_m"] * self.k_thrust * w1 ** 3 * dt
            self.energy["spinup_J"] += max(0.0, 0.5 * rot["rotor_inertia_kg_m2"] * (w1 * w1 - w0 * w0))

            tilt_pwm = pwm[r_cfg["tilt_ch"] - 1]
            tilt_cmd = 0.0 if tilt_pwm == 0 else (tilt_pwm - 1500) / 500.0
            tilt_cmd = min(max(tilt_cmd, -1.0), 1.0) * math.radians(tilt_cfg["max_deg"]) * tilt_cfg["sign"]
            max_step = math.radians(tilt_cfg["rate_deg_s"]) * dt
            # the servo leaves an error within half its dead band alone (friction in the joint widens it), and moves at its rate;
            # the pod moves only when the servo reaches an end of the free play between them
            band = math.radians(tilt_cfg.get("deadband_deg", 0.0)) / 2
            play = math.radians(tilt_cfg.get("backlash_deg", 0.0)) / 2
            servo_was = self.servo[name]
            err = tilt_cmd - self.servo[name]
            if abs(err) > band:
                self.servo[name] += min(max(err - math.copysign(band, err), -max_step), max_step)
            moved = abs(self.servo[name] - servo_was)
            # energy tally: the pivot's friction torque grows with the seats' load, which is about proportional to thrust
            t_f = tilt_cfg.get("friction_Nmm", 0.0) / 1000 * self.k_thrust * self.rotor_omega[name] ** 2 / rot["max_thrust_N"]
            self.energy["friction_J"] += t_f * moved
            self.energy["servo_travel_rad"] += moved
            old_tilt = self.tilt[name]
            self.tilt[name] = min(max(old_tilt, self.servo[name] - play), self.servo[name] + play)
            tilt_rate = (self.tilt[name] - old_tilt) / dt

            d = self.tilt[name]
            axis_up = np.array([-math.sin(d), 0.0, -math.cos(d)])  # thrust direction, body
            omega_r = self.rotor_omega[name]
            thrust = self.k_thrust * omega_r * omega_r
            pos = np.array(r_cfg["pos_m"], float)
            apply(thrust * axis_up, pos)
            # aerodynamic reaction torque: a clockwise-from-above prop yaws the body anticlockwise
            torque_body += r_cfg["spin"] * rot["torque_to_thrust_m"] * thrust * axis_up
            # gyroscopic torque from tilting and body rotation
            h_rotor = rot["rotor_inertia_kg_m2"] * omega_r * (-r_cfg["spin"]) * axis_up
            turn = self.omega + np.array([0.0, tilt_rate, 0.0])
            torque_body += -cross(turn, h_rotor)

        wind = self.wind()

        def drag(r_body, cda):
            v_point = self.vel + dcm @ cross(self.omega, r_body - self.cin)
            v_rel = wind - v_point
            f_world = 0.5 * self.rho * cda * np.linalg.norm(v_rel) * v_rel
            apply(dcm_t @ f_world, r_body)

        drag(np.zeros(3), p["drag"]["body_CdA_m2"])
        if p["load"]["mass_kg"] > 0:
            drag(self.load_pos, p["drag"]["load_CdA_m2"])
        if self.has_balloon:
            drag(self.balloon_pos, p["balloon"]["Cd"] * self.balloon_area)
            apply(dcm_t @ np.array([0.0, 0.0, -self.buoyancy_N]), self.balloon_pos)

        apply(dcm_t @ np.array([0.0, 0.0, self.weight_N()]), self.cog)

        force_world = dcm @ force_body
        accel = force_world / self.inertial_mass
        omega_dot = self.inertia_inv @ (torque_body - cross(self.omega, self.inertia @ self.omega))

        gear_down = self.point_world(self.gear_pos)[2]
        if self.on_ground or gear_down >= 0.0:
            if force_world[2] >= 0.0:
                # resting on the ground: hold position, keep yaw, level the body
                if not self.on_ground:
                    self.touchdown_m_s = float(self.vel[2])
                self.on_ground = True
                _, _, yaw = quat_to_euler(self.q)
                self.q = quat_from_euler(0.0, 0.0, yaw)
                self.vel[:] = 0.0
                self.omega[:] = 0.0
                self.accel_world = np.zeros(3)
                self.omega_dot = np.zeros(3)
                shift = self.point_world(self.gear_pos)[2]
                self.pos[2] -= shift
                self.time += dt
                return
            self.on_ground = False

        self.vel += accel * dt
        self.pos += self.vel * dt
        self.omega += omega_dot * dt
        self.q = quat_integrate(self.q, self.omega, dt)
        self.accel_world = accel
        self.omega_dot = omega_dot
        self.time += dt

    # --- sensor outputs ---

    def imu(self):
        """Gyro (rad/s) and specific force (m/s^2) at the IMU, body frame."""
        dcm = quat_to_dcm(self.q)
        r = self.imu_pos - self.cin
        a_body = dcm.T @ self.accel_world + cross(self.omega_dot, r) + cross(self.omega, cross(self.omega, r))
        g_body = dcm.T @ np.array([0.0, 0.0, self.g])
        return self.omega.copy(), a_body - g_body

    def imu_state(self):
        """Position and velocity of the IMU point, world NED."""
        dcm = quat_to_dcm(self.q)
        r = self.imu_pos - self.cin
        pos = self.pos + dcm @ r
        vel = self.vel + dcm @ cross(self.omega, r)
        return pos, vel
