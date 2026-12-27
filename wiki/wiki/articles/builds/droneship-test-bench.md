# Droneship Test-Bench Build

The droneship propulsion setup as assembled and flown on the test bench: a Navio2 Quad X with XILO Stealth 2207 2450 KV motors, Gemfan D4-5 props in printed fan shrouds, and a 4S 1550 mAh LiPo.

## Overview

This article records the as-built hardware of the droneship project. The assembly flew on the test bench on a Navio2 flight controller, with printed fan shrouds and a large amount of heavy wiring hanging from it.

The as-built propulsion differs from the plan in `CAD/README.md`, which lists 2000 KV motors, 6″ two-blade props, and a 4S pack. The Navio2 matches the plan. The README's "Actual" section (3800 KV motor, 4″ two-blade props, two 4S packs) describes an earlier configuration, not this build.

## Hardware

| Component | As built | Planned |
|-----------|----------|---------|
| [Flight controller](../flight-controller-hardware/navio2/navio2.md) | Navio2 | Navio2 |
| [Layout](../airframes/rotor-configurations.md) | 4 motors, Quad X | Not specified |
| [Motor](../propulsion/motors.md) | XILO Stealth 2207, 2450 KV | 2000 KV brushless |
| [Propeller](../propulsion/propellers.md) | Gemfan D4-5 Ducted CineWhoop, 4″, 5 blades | 6″, 2 blades |
| [ESC](../propulsion/esc.md) | HAKRC BLHeli_32 35 A, 2–5S | Not specified |
| [Battery](../power-systems/battery.md) | LiPo 4S1P, 1550 mAh, 14.8 V, 22.9 Wh | 4S |
| Propeller distance from center of gravity (CG) | 5¼″ (133 mm) | Not specified |
| Fan shroud | 3D printed; `CAD/parts/ducted_motor_mount_4in_prop.scad` | Not specified |

## Propeller Specifications

These are retailer-listed values, not measurements of the installed props.

| Property | Value |
|----------|-------|
| Diameter | 4″ (listed as 101 mm) |
| Pitch | 3.8″ |
| Blades | 5 |
| Material | Polycarbonate (PC) |
| Mass | 5.5 g each |
| Center thickness | 6 mm |

> **Conflict:** NewBeeDrone lists an M5 mount. Lumenier describes a 5 mm shaft but also lists "T Mount 1.5mm" as the center hole.

### Blade width, from a photo

Measured on 2026-12-23 from the owner's face-on photo of two props: ten blades, scaled by the listed 101 mm diameter. The width is along the circle at each radius, as seen from the front.

| Radius, mm | 20 | 25 | 30 | 35 | 40 | 45 | 49.5 |
|---|---|---|---|---|---|---|---|
| Width seen from the front, mm | 15.1 | 17.1 | 18.3 | 18.1 | 17.0 | 15.5 | 14.4 |

Single blades differ by about ±2 mm at 40 mm, mostly because the camera sees the tilted blades from slightly different sides; the average is good to about ±1 mm. At the listed pitch the blade is tilted 21° at 40 mm, so its chord there is about 18.2 mm. The blades are swept like a sickle, so a wake reaches a straight radial beam at different times along its length. Tilt, thickness and curve cannot be read from this view.

## Fan Shroud

The printed shroud is `fan_shroud()` in `CAD/parts/ducted_motor_mount_4in_prop.scad`, on an arm that seats the 2207 motor's 16 mm M3 hole pattern. Its shroud geometry is the same as the earlier `motor_mount_arm_v3.scad`, which used a 12 mm pattern; v2 and v3 were removed from `CAD/` and remain in git history. Radial clearance is the shroud's inner radius minus the 50.5 mm listed prop radius. These are nominal CAD values; printed parts can differ.

| CAD file | Inner diameter | Height | Nominal radial clearance |
|----------|----------------|--------|--------------------------|
| `parts/ducted_motor_mount_4in_prop.scad` (printed) | 102–106 mm (tapered) | 43.5 mm | About 1.4 mm at the modeled blade height (20 mm) |
| `motor_mount_arm_v2.scad` (git history) | 104 mm | 35 mm | 1.5 mm |

## Derived Values

No-load RPM is KV × voltage. Tip speed is π × propeller diameter × RPM / 60. Loaded RPM and tip speed are lower than these figures.

| Pack state | Voltage | No-load RPM | Tip speed |
|------------|---------|-------------|-----------|
| Nominal | 14.8 V | 36,300 | 192 m/s |
| Fully charged | 16.8 V | 41,200 | 218 m/s |

In the CAD the frame is a square (True X) layout: each mounting pin sits on a box corner, 77.8 mm from the centre (110 mm hole square), and the motor sits `mounting_arm_pin_to_motor_length` further out along the diagonal. Iteration quad-0004 lengthened that arm from 58 to 67 mm to make room for a 10 mm duct inlet lip (see [Shroud Simulation](shroud-simulation.md)). These distances assume the CG is at the box centre.

| Arm length | Motor to centre | Adjacent motors | Diagonal motors |
|------------|-----------------|-----------------|-----------------|
| 58 mm (printed) | 136 mm | 192 mm | 272 mm |
| 67 mm (from quad-0004) | 145 mm | 205 mm | 290 mm |

## Open Tasks

- [ ] Weigh the assembly to get all-up weight, with and without the hanging wiring.
- [x] Record which fan shroud CAD revision was printed.
- [ ] Record the battery C-rating.
- [x] Record the electronic speed controller (ESC) model and current rating (HAKRC BLHeli_32 35 A).
- [ ] Measure current, thrust, and motor temperature, and record the test date.

Thrust-to-weight ratio cannot be calculated without all-up weight and thrust data for this motor, propeller, shroud, and voltage. See [Propulsion System Design](../propulsion/propulsion-system-design.md).

## Related Concepts

- [Bicopter Airframe](bicopter-airframe.md) — reuses this propulsion and electronics
- [Fan Shroud Simulation Investigation](shroud-simulation.md)
- [Propulsion System Design](../propulsion/propulsion-system-design.md)
- [Brushless Motors](../propulsion/motors.md)
- [Propellers](../propulsion/propellers.md)
- [Battery](../power-systems/battery.md)
- [Navio2](../flight-controller-hardware/navio2/navio2.md)
- [Rotor Configurations](../airframes/rotor-configurations.md)
- [Design Iteration Reports](../cad-tooling/design-iteration-reports.md)

## Sources

- Owner's build notes — 2026-11-29
- [NewBeeDrone – Gemfan D4-5 Ducted](https://newbeedrone.com/a/p/products/gemfan-d4-5-ducted-101mm-4inch-m5-2ccw-2cw) — 2026-11-29
- [Lumenier – Gemfan D4-5 Ducted 5-Blade 4″](https://www.lumenier.com/products/gemfan-d4-5-ducted-5-blade-4-cinewhoop-propeller-set-of-4) — 2026-11-29

<!-- linted: 2026-12-27 -->
