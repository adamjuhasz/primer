# Threat model

The child can tap, swipe, rotate, press every button, interrupt charging and attach accessories. Assume accidental escapes and curious repeated attempts. Physical attackers with bootloader access, a compromised Mac or a stolen signing key require separate controls.

## Debug AVD boundary

Only the debug APK includes the Home filter and protected device-admin receiver. The owner policy sets persistent Home, allows only the app package and verifies LOCKED state. Screen pinning fails this check. The policy retains global actions for safe shutdown and deliberately leaves debugging available for guarded tests. Inspect the actual power menu for escape paths. A locked keyguard defers entry. Keep content credential-encrypted. Release needs an independently reviewed provisioning mechanism and safe fallback before first unlock.

## Escape matrix

For each scenario record API, build, input, resumed package, visible windows, policy state and failure screenshot. Inspect the screen as well as the foreground package. Treat a chooser, settings surface, external app, crash or ANR dialog, interactive setup, keyboard or notification as an escape. A restricted safety dialog still needs review.

| Surface | Exercise |
|---|---|
| Navigation | Edge swipes, Home, Back, Recents, notification shade, split screen, rotation |
| Buttons | Volume panel, long press, power menu, emergency access, wake and sleep |
| Windows | Overlays, external intents, app links, assistant, accessibility shortcuts |
| USB | Accessory prompt, keyboard shortcuts, storage, charging, reconnect |
| System | Low battery, keyguard, reboot, repeated crash, process eviction, ANR |
| Input | Multitouch, canceled gestures, fast alternation, 1,000 seeded random actions |

Record unsupported scenarios separately. Require physical verification for vendor surfaces, safe power-off and recovery. An unlocked bootloader permits tampering outside the app's control.

## Observed gaps

After the first app launch on a newly provisioned AVD, the previous launcher still owned a live Home task. The device must remain with an adult through a cold boot and verification of the visible Home task. A successful preferred-intent lookup cannot qualify a handoff. A later crash and relaunch must also restore lock and the correct content.

The settled reader focus survived view changes while a real volume panel was visible. `make test-matrix` compares portrait captures to the starting frame as well as checking lock state, focus and resumed activity. A changed image needs review, even if focus stays on the reader. Landscape uses its own dimension and foreground checks. A known BlockedAppActivity may be dismissed with Back after capturing the failure. Recovery never erases the failed verdict. Transient windows between samples, safety menus and physical USB accessories remain separate checks.

## Trust boundaries

The Mac reviews normalized assets by hash and signs the ordered manifest. Reject unknown keys, extra files, malformed media and stale revisions. Keep previous verified content and a reviewed local fallback. A valid signature proves origin and integrity. Adult review determines suitability. Keep production keys private and separate from fixtures. Require authenticated owner-only transfer, recovery and key rotation before release. Exclude accounts, network permissions, sensors, exported import paths, test keys, debug receivers, ADB, root and open listeners from the deployed configuration. Audit ROM services separately.
