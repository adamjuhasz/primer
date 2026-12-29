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
The [first R1 measurements](../../../bench/power/COVERED_LIGHT.md) cover
continuous processed-luma metering. The separate [burst protocol](../../../bench/power/BURST_LIGHT.md)
measures two-second requests at five-minute intervals. Raw red remains untested.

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

## Supervised two-level experiment

This **development-only pair** targets the verified stage 3 build. The normal
reader is unchanged. The test temporarily removes ordinary photography. The
diagnostic HAL accepts a single 320 × 240 YUV output at the 90° parked
position. It retains Haretic's provider, kernel, private libcamera implementation,
Android permission checks and access indicators. Do not deploy the single-view
configuration separately. It is only intended to be used with the scalar HAL.

The HAL allocates private sensor buffers. It sends the app a uniform luma
value with neutral chroma in separate buffers, plus allowlisted timing and
exposure metadata. Controls use the fixed preview template. Client crop,
flash and raw requests cannot vary the sensor region. A test marker in
Camera2 characteristics must match before the test app opens the lens.
Any other foreground Camera2 client granted camera access on this engineering
image could also request the scalar stream. Use a supervised device and
restore it after the test. The HAL checks the reported park angle and
rejects a nondefault override. Software cannot detect a slipped motor or
prove the physical cover is closed. The driver still homes on boot.

The result is processed mean Y, rounded and limited to 16–235. The app uses
`(Y − 16) × 10⁹ / (ISO × exposure_ns)` as a **relative signal**. Exposure
control, tone mapping, black clipping and digital gain affect it. Uniform
dark readings might mask useful red-channel information upstream of the ISP.
This experiment cannot measure lux or panel luminance.

### Build and check offline

Start with the private, verified stage 3 inputs and AOSP host tools used by
the other increments. The Mac cross-compiler uses Homebrew LLVM, the local
SDK linker and arm64 libraries from the matching system image or runtime APEX
in `.local/increments/lightlab/systemlibs` (libc, libdl, libnativewindow
and libcamera_metadata). The one-time `hal/headers.py` fetches the small
Android header subset at revisions in `haretic/resolved.lock` and checks
the camera module ABI. The kernel compatibility include linux/compiler.h
is empty because the selected UAPI headers require no definitions from it.

```sh
source tooling/env.sh
a=haretic/increments/ambient
lab=.local/increments/lightlab
python3 -B "$a/hal/test/run.py"
sh "$a/hal/build.sh"
python3 -B -m unittest discover -s "$a/packaging"
python3 -B -m unittest discover -s bench/power
android/gradlew -p bench/ambient-app --offline assembleDebug testDebugUnitTest lintDebug \
  -PlightlabIncremental=1797958529 \
  -PlightlabHalSha256=c4775aeb701bdaf03546d26f19bd8cb089111b490e1bc00c21e02de1e7568032
```

The last digest is the exact meter.yaml hash. Without both properties
the test cannot start. The separate APK is test-only, debug-only, with
CAMERA as its only declared permission. The test never runs from boot.
The native harness runs with address and undefined-behavior sanitizers,
synthetic frames, fake Camera3 callbacks, metadata and gralloc buffers.
It exercises the real meter source with the Android headers. Device
gralloc, motor movement, provider loading and battery readings require the R1.

Use an unprivileged, isolated Linux amd64 environment with the host tools
at /tools, stage 3 at /stage3 and haretic/increments at /tools-src, all
read-only. Mount a private output folder as /lab. Use a fresh output path
and the reviewed SHA-256 values printed by each preceding step.

```sh
python3 -B /tools-src/ambient/vendor.py /stage3/images/vendor.img /lab/vendor.erofs \
  --module /lab/camera.primer.lightmeter.so --sha256 "$MODULE_SHA"
python3 -B /tools-src/ambient/packaging/assemble.py /tools /stage3 /lab/ambient-output \
  --vendor /lab/vendor.erofs --vendor-sha256 "$VENDOR_SHA"
```

Back on the Mac with the verified Haretic 1.0.1 packer inputs, run
`python3 -B "$a/packaging/pack.py" "$lab/ambient-output" --vendor-sha256 "$VENDOR_SHA"`.
It independently unpacks, checks AVB, compares the protected images and
logical extents and rehearses the two updates before publishing either
package. Use the same command with `--verify-only` to recheck. Public AOSP
development signing only. The restore archive returns the exact stage 3
super image with a later package version so the installer accepts it as
a forward update. Both stock updates rewrite both LK copies with the same
Haretic payloads. Interruption can prevent boot. No physical write target
is built into these tools.

### Two matched unplugged runs

1. Keep the R1 under adult supervision and away from people. During boot
   shield both camera openings with a loose, light-diffusing, detail-obscuring
   cover that cannot touch the motor. Keep the shield fixed for both runs.
   Verify the module has parked before starting. If it moves during a
   metering phase, cancel. Keep the camera access indicator visible.
2. In Light Lab, choose **Start 50%** with USB connected. A visible
   meter check waits up to eight seconds for three fresh matched readings.
   These are discarded. Only unplug when the screen says **Unplug USB**.
   Stay unplugged at the first finish and tap **Start 100%**. This starts
   the second warmup immediately. Repeat under the same light, angle and
   placement. Brightness is a temporary window request. Record the actual
   light source and any display cap.
   For DARK, shade both openings by hand without pressure. For ROOM, remove
   the hand. For BRIGHT, use bright indirect daylight. Keep the diffuser
   in place. Avoid warming the R1. Each phase lasts 20 seconds. The revised
   prompts allow ten seconds to set up the lighting, then ten seconds to
   hold still. The original trial used a single 20-second countdown.
3. The schedule is warm, static, dark, room, bright, static, bright, room,
   dark, static. In each timed run the camera runs only during the six
   light phases. Shade both openings from 0:40 to 1:00 and 2:40 to 3:00
   on each run. The on-screen countdown takes precedence. The app
   stops on an interruption or invalid trial. An entire completed run saves
   only numeric readings and phase names in app-private storage. Reconnect
   after the second countdown, or if the app reports a failure. Retrieve
   files/ambient.csv and files/ambient-100.csv
   from the verified test APK before removing it and restoring the normal OS.
4. Run `python3 -B bench/power/ambient_compare.py "$lab/ambient.csv" "$lab/ambient-100.csv" --settle-ms 10000`.
   Compare settled readings across both repeats and both screen settings.
   The two-state decision only needs daylight to separate from the combined
   dark and room samples. Overlap or inadequate coverage suppresses candidate
   thresholds. A successful separation needs confirmation under different
   grips, lamp spectra and daylight. A diffuser itself can attenuate the signal.
5. Whole-device continuous metering overhead includes Camera2, the HAL,
   buffer validation and the display update. The estimate interpolates
   neighboring static controls and omits the setup interval of each
   phase (ten seconds above, three by default for the original protocol).
   A charge counter mismatch limits conclusions. These figures
   cannot predict the cost of periodic camera startup or daily endurance.
