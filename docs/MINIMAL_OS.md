# PrimerOS virtual Linux

**Development only.** This is a working ARM64 Linux guest for Apple Virtualization with a 480 × 640 virtual display and a synthetic signed TEST book. The ISO contains a read-only root filesystem. The host supplies the kernel separately. Neither artifact targets the R1 boot chain.

## Run

On the Apple Silicon development Mac, use `make build-os` to build and sign a new local app bundle, `make demo-os` to also open it, or `make test-os` to run the suite and package the tested demo. The printed path ends in `PrimerOS VM.app`. Output lives under ignored `.local/minimal/`. Use the normal close button to dispose of the VM. The Mac desktop remains fully accessible to its owner.

Click a picture to turn one page. Drag to cancel. Scroll or press an arrow to go forward or back. At the moon, taps stop. Go back to revisit the last page. Press Space to blank the display or resume the same page. Holding Space for at least two seconds and releasing it cleanly powers off the guest. Cold boots deliberately forget the page. There is no writable bookmark disk.

Requires Python 3.11+, Go 1.26, Swift and macOS developer tools including codesign and hdiutil. Development used Go 1.26.0 with local toolchain selection, Swift 6.4 and macOS 27.2.1. No package downloads are needed. Build and launch verify SHA-256 `6747bf2ef8eebe6d5b0c45278b55b8f91524e671597a4553523b8ece6af5d9bb` for the existing ARM64 LinuxKit kernel in `/Applications/Docker.app/Contents/Resources/linuxkit/kernel`. Docker Desktop need not run. The kernel stays on the Mac. Review a changed kernel and rerun the suite before changing either pin. App signing is local ad hoc signing.

## What runs

- A VM with two virtual CPUs, 512 MiB memory, virtual entropy, one read-only block device and a private binary console. No NIC, shared folders, port forwarding, USB pass-through, camera, microphone, clipboard service or physical device integration.
- The checked ISO directory contains only an empty dev mount point and a reader directory containing the static ARM64 executable, public TEST key and signed book. There is no other user application, shell, login service, launcher, window manager, volume UI or package manager. Linux mounts devtmpfs and starts the book supervisor at `/reader/init` as PID 1.
- The supervisor owns input, page state, the last complete frame sent to the display and power-off. A separate instance of the same executable verifies and renders the book under UID and GID 65534, confined to the reader directory with a separate network namespace. It checks its identity and absence of /dev before reading the pack. Its request pipe accepts one page index, its response after startup is exactly one BGRA frame. No commands, files or URLs can be supplied from the window.
- The guest timestamps incoming events separately from rendering. A 64-event queue bounds pending work. Lost input disables further interaction until a new session. An overflow ends the session. A stalled renderer has 1.5 seconds per warm request, with three seconds to verify a complete book on start. Only one retry is allowed per failed draw. Failed boot validation twice produces a neutral development fallback. A blocked display write times out in three seconds. No periodic rendering or idle health checks.
- The host translates mouse and key events to Linux event triples. This simulates an input source over virtio console. It never forwards keystrokes to a shell. The guest sends fixed headers with an optional complete frame. The viewer waits for a frame before showing a window. A vanished host process causes the VM helper to exit. The desktop is outside the guest trust boundary.
- Only the separately compiled fault image accepts kill, stop and synthetic time controls. The packaged window uses the demo image. A separate corruption image uses the same demo executable with a bad book. ISO timestamps can change the disk digest between builds. The logs record executable and ISO digests separately.

## Test boundaries

`make test-os` runs Go race tests for the verifier and reducer, cross-target vet, separate ordinary and fault image replays, every shared invalid fixture in an independent guest, and an AppKit rendering smoke test. `minimal/test_vm.py` checks every response header, exact expected frame size, and hashes of guest frame bytes against the host build of the same renderer. The cross-build comparison catches transport and state errors. It shares a decoder and cannot qualify artwork. The Mac smoke test checks actual AppKit drawing against guest bytes. Captures are saved under `.local/evidence/minimal/`.

The OS test addresses the earlier Android escapes by eliminating those system surfaces from this guest. It does not repair Android E03 or establish H08 for Linux. This generic VM kernel has features beyond the final appliance's needs. Physical display ownership, kernel consoles, boot splash, recovery menus, accessory behavior, calibration, emergency functions, crash loops involving PID 1 or the kernel, verified boot and authenticated parent maintenance still require platform work. The test key is public, and test art and fallback require replacement and review. Blanking pixels tests logical sleep only.

## R1 boundary

Preserve the stock installation. Read [recovery](RECOVERY.md) before any hardware proposal. Identify the exact installed rabbitOS build and verify a compatible, authenticated recovery procedure for this unit. Establish a supported kernel and hardware interface for panel, touch, wheel, button, safe power, charging and thermal management. Preserve protected components. A hardware port needs those interfaces in place of the VM's console and virtual disk, plus independent security, power, recovery and physical acceptance. There is no R1 installer in this build.
