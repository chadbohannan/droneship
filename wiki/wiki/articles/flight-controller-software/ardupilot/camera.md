# Camera Control — ArduPilot

ArduPilot's camera library triggers a survey or payload camera at set intervals or distances, and drives zoom and focus on servo-controlled lenses. Parameters are per camera instance, prefixed `CAM1_`, `CAM2_`, and so on.

## Overview

The camera library separates two jobs. Shutter triggering fires the camera when a mission command, a distance, or an interval calls for a picture. Lens control adjusts zoom and focus for cameras with servo-driven optics. Both are configured under `CAMx_` parameters, and the trigger method is selected by `CAMx_TYPE`.

Distance-based triggering (`CAMx_TRIGG_DIST`) is the standard mapping mode. The vehicle fires whenever it has moved the set distance, regardless of flight mode. A mission can change this distance mid-flight with the `DO_SET_CAM_TRIGG_DIST` command, which allows triggering to be turned on and off for specific legs.

Triggers are only useful if the camera records a timestamp. A hot-shoe feedback pin (`CAMx_FEEDBAK_PIN`) reports when the shutter actually fires, so the vehicle's log can be matched to each image. The same hot-shoe timing is what [PPK processing](../../gnss/ppk.md) uses to match images to GNSS positions.

## Trigger Types

| `CAMx_TYPE` | Method | Notes |
|-------------|--------|-------|
| 0 | None | Camera trigger disabled |
| 1 | Servo | PWM pulse on a servo output. Set the on and off positions with `CAMx_SERVO_ON` and `CAMx_SERVO_OFF` |
| 2 | Relay | Relay output pulse. Polarity set by `CAMx_RELAY_ON` |
| 3 | GoPro in Solo Gimbal | Solo gimbal integration |
| 4 | Mount | Siyi, Topotek, Viewpro, or Xacti mount-integrated camera |
| 5 | MAVLink | Trigger sent as MAVLink command to the camera |
| 6 | MAVLinkCamV2 | Gremsy and AVT cameras over MAVLink camera protocol v2 |
| 7 | Scripting | Trigger driven by a Lua script (see [Lua Scripting](lua-scripting.md)) |
| 8 | RunCam | RunCam camera control |

## Configuration

| Parameter | Default | Unit | Notes |
|-----------|---------|------|-------|
| `CAMx_TYPE` | 0 | enum | Trigger method; see table above |
| `CAMx_DURATION` | 0.1 | s | Shutter hold time, 0–5 s |
| `CAMx_SERVO_ON` | 1300 | µs | Servo PWM when the shutter is activated (Servo type) |
| `CAMx_SERVO_OFF` | 1100 | µs | Servo PWM when the shutter is released (Servo type) |
| `CAMx_TRIGG_DIST` | 0 | m | Trigger every N metres of travel. 0 disables distance triggering |
| `CAMx_RELAY_ON` | 1 | enum | Relay level on trigger: 0 low, 1 high. Set `RELAY_DEFAULT` to match |
| `CAMx_INTRVAL_MIN` | 0 | s | Skip a trigger if the previous picture was taken less than this long ago, 0–10 s |
| `CAMx_FEEDBAK_PIN` | -1 | enum | Feedback input pin. -1 disables. 50–55 map to AUX1–AUX6 |
| `CAMx_FEEDBAK_POL` | 1 | enum | Feedback polarity: 1 high on trigger, 0 low on trigger |
| `CAMx_OPTIONS` | 0 | bitmask | Camera options bitmask |
| `CAMx_MNT_INST` | 0 | integer | Mount instance this camera is associated with. 0 pairs camera 1 with mount 1 |
| `CAMx_HFOV` | 0 | deg | Horizontal field of view, 0–360. 0 if unknown |
| `CAMx_VFOV` | 0 | deg | Vertical field of view. 0 if unknown |
| `CAMx_ZOM_RAT_MAX` | 5 | %/s | Zoom rate for continuous zoom commands. Servo type only. Full range in about 20 s at the default |
| `CAMx_FOC_RAT_MAX` | 5 | %/s | Focus rate for continuous focus commands. Servo type only. Full range in about 20 s at the default |

Set `CAMx_HFOV` and `CAMx_VFOV` from the lens specification, or leave them at 0 if the values are unknown.

## Feedback and Timing

When `CAMx_FEEDBAK_PIN` is set, the autopilot records the time each shutter event is confirmed. The pin should stay high for at least 2 ms for reliable detection, per the parameter description. Wire the camera's hot-shoe output to the chosen AUX pin, and set the polarity to match the camera's output.

`CAMx_INTRVAL_MIN` postpones a trigger when the previous picture was taken too recently. Use it to protect a camera that cannot keep up with the distance trigger rate.

## Related Concepts

- [Mission Planning](mission-planning.md)
- [Lua Scripting](lua-scripting.md)
- [Sensors](sensors.md)
- [Parameters](parameters.md)
- [PPK — Post-Processed Kinematic](../../gnss/ppk.md)
- [ArduPilot](../ardupilot.md)

## Sources

- [AP_Camera_Params.cpp at Copter-4.7.3 — ArduPilot GitHub](https://github.com/ArduPilot/ardupilot/blob/Copter-4.7.3/libraries/AP_Camera/AP_Camera_Params.cpp) — 2026-11-28

<!-- linted: 2026-11-28 -->
