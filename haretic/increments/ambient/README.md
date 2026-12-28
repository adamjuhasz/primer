# Can the R1 measure light with the camera covered?

The installed stage 3 image exposes no Android light sensor. Haretic configures
one HI846 module as two camera views. The current front and rear streams move
the lens to 0° and 180° respectively. The default resting position is 90°.
An empty parking override selects the default. Changing the resting position
alone cannot hold a normal stream at 90°.

## Findings

- [Haretic's camera code](https://github.com/haretic/android_external_libcamera/blob/8cc8d955265fb68243c6648cd5826dc31e5e9461/src/android/camera_device.cpp#L700-L713)
  commands the view angle at stream configuration. A camera handle alone
  yields no readings. In a host simulation, a hypothetical 90° request
  produced zero motor moves across 100 sessions when the device was homed,
  already parked and using the default rest setting. Both stock views moved
  out and back. This suggests the kernel can support stationary metering.
- [The motor driver](https://github.com/haretic/android-kernel-mt6765-rabbitr1/blob/e42080cd962bd07dab4475663e35740c281505d6/drivers/misc/ms35774.c#L128-L170)
  homes at startup. Its readback is a software position estimate. A crash,
  stall or movement in progress can make it wrong. The camera code can
  continue after a movement timeout. A commanded angle cannot certify that
  the lens is covered. A nondefault parking override can move it on close.
- [The R1 calibration notes](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/camera/hi846.yaml#L15-L23)
  report mostly red leakage when parked. [Haretic's software ISP](https://github.com/haretic/android_external_libcamera/blob/8cc8d955265fb68243c6648cd5826dc31e5e9461/src/libcamera/software_isp/swstats_cpu.cpp#L177-L202)
  accumulates red, green and blue totals before reducing brightness to 64
  bins. On synthetic uniform raw10 inputs with green and blue held at 64,
  red levels 64 and 96 fell into the same bin. Red 128 separated. The red
  totals distinguished all three. The test cannot establish the actual
  leakage, spectral response, signal-to-noise ratio or lux.

## OS implications

Keep the shipping front and rear views intact. A global change to either view
would give normal camera clients a covered stream. It would also leave
initialization and closing behavior dependent on the parking override. The
read-only vendor partition and [current increment builder](../base.py)
preclude an app-only change to this behavior.

The smallest useful experiment is a supervised foreground meter in a
separate engineering build. Preserve Android camera permission, access
switch, camera-use indicator and exclusive access. Require a visible test
screen, an independently confirmed covered position, and an explicit start.
Reject a nondefault park override or uncertain position. Stop on focus loss,
privacy changes, timeout or motor activity. No general camera view or
image output from the meter. The sensor and ISP still process pixels.
Only a scalar should leave that pipeline. Keep the production reader free
of camera access.

Before considering automatic brightness, compare a black-level-corrected
red average normalized for exposure and gain under repeated dark, indoor
and daylight conditions. Vary screen brightness with the room held fixed
to detect screen feedback. Check warm and cool lamps, grip, orientation,
saturation and drift. Keep manual brightness if the ranges overlap.
Measure unplugged energy per reading before choosing a sampling interval.
These optical and energy tests remain unrun.

## Reproduce the host checks

Place the following unmodified upstream files by basename in a local directory.
The checker verifies SHA-256 before compiling selected control flow. It uses
synchronous simulated motor I/O and synthetic samples. It never opens a
camera, connects to a device, patches firmware or writes a camera config.

| Source | Files |
| --- | --- |
| [R1 device tree](https://github.com/haretic/android_device_rabbit_r1/tree/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506) | `camera/camera_hal.yaml` |
| [R1 Linux](https://github.com/haretic/android-kernel-mt6765-rabbitr1/tree/e42080cd962bd07dab4475663e35740c281505d6) | `drivers/misc/ms35774.c` |
| [Haretic libcamera](https://github.com/haretic/android_external_libcamera/tree/8cc8d955265fb68243c6648cd5826dc31e5e9461) | `src/android/camera_device.cpp`, `src/android/camera_hal_config.cpp`, `src/ipa/simple/algorithms/awb.cpp`, `src/libcamera/software_isp/swstats_cpu.cpp`, `include/libcamera/internal/software_isp/swisp_stats.h` |

```sh
python3 -B haretic/increments/ambient/check.py .local/increments/ambient
```

The device's camera configuration matches the tested file by hash. The R1
kernel reports the expected release string. Those checks do not prove that
the installed kernel and camera binaries were built from these exact sources.
