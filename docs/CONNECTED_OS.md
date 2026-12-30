# Supervised connected reader

Check the [hardware handoff](HARDWARE_SESSION.md) for the installed firmware and separate test-only voiceLab APK. [Stage 5](../haretic/increments/voice/STAGE5.md) uses V2. [Stage 6](../haretic/increments/voice/STAGE6.md) requires a V3-compatible reader. The integrated connectedOs image is a different product and signer. [Do not install the failed integrated build](INSTALL_VALIDATION.md) or substitute it for voiceLab.

The [increment guide](../haretic/increments/README.md) covers the host build and independent checks. The [controls](R1_CONTROLS.md) and [voice guide](PUSH_TO_TALK.md) cover supervised use. The [1750 session](HARDWARE_SESSION.md#stage-5-linked-side-button-update) verified boot, lock, Wi-Fi, speech readiness and receiver registration. Physical gestures and the [forward return](../haretic/increments/voice/RETURN.md) remain unverified.

For a reader update, verify the unit, authenticated USB transport, active firmware, same package and signer, test-only flag, permissions, owner and archive state. Keep the matching reader and recovery evidence. Never replay a recorded transport number or remove the owner without a verified re-enrollment path. Check the owner, lock, microphone grant, cached story and matching receiver again afterward. For V3, verify the active preset with the [layout tool](../tooling/device/BUTTON_LAYOUT.md). A compatible APK can register for V3 on V2 firmware.

## Wi-Fi setup during installation from a Mac

The [Wi-Fi helper](../tooling/device/primer_wifi.py) checks the private profile and Keychain entry. After restart it can wait up to five minutes for authenticated USB and check the exact target and build. It enables Wi-Fi if needed and requests one saved connection with auto-join. It expects Android to report both the chosen SSID and validated Wi-Fi Internet. Complete this step before owner enrollment. Simulation, a failed flash and a Haretic restore never run the connection step.

The profile lives at `~/Library/Application Support/PrimerOS/install.json` on the Mac. Use a private directory (0700) and a regular file owned by the current user (0600). This example shows the fields. Replace the placeholders with previously verified digests for the specific unit and build.

```json
{
  "ssid": "Example home network",
  "security": "wpa3",
  "serial_sha256": "<64 lowercase hex characters>",
  "vbmeta_sha256": "<64 lowercase hex characters>"
}
```

Use `wpa2` or `wpa3` for a personal network. The serial digest covers the exact ADB serial without a trailing newline. The build digest covers the signed vbmeta data, excluding partition padding, for this unchained image. Keep these pins when changing the network. Review them before switching targets. A different SSID uses a different Keychain entry.

Run these from the checkout root as needed. Use the incremental mode for the supervised Haretic builds with the verified digest for the active firmware.

| Command | Purpose |
| --- | --- |
| `python3 tooling/device/primer_wifi.py --set-password` | Enter or replace the selected network's password at the hidden macOS prompt. The service is `org.primer.install.wifi`, keyed by SSID. The Mac's own saved network entry stays unchanged. |
| `python3 tooling/device/primer_wifi.py --check` | Check file permissions, fields and Keychain metadata without accessing a device or reading the password. |

For a supervised incremental build retaining Haretic's upstream USB policy, use `python3 tooling/device/primer_wifi.py --apply-haretic-increment --wait-for-boot` manually. Pin the incremental build's own vbmeta digest in the private profile. This mode requires Haretic `haretic-20261222-1654-nightly`, slot A, orange verified boot state, completed boot with stopped animation, user 0 and authenticated USB shell UID 2000. Both the ADB serial and boot serial must match the profile. The helper checks that the transport and kernel boot ID stay consistent before sending the password. The default `--apply` still requires PrimerOS enrolled-only USB policy.

The credential stays out of the JSON, image, Git, host command line and tool output. The helper supplies it to Android over authenticated USB using standard input. Android receives and saves it. An already validated connection skips the secret lookup. A changed transport during credential access aborts the operation. No password is sent to a device that fails the identity, boot, USB, shell or image checks. If setup fails, retry network setup only. The 1750 boot record confirms validated Wi-Fi.
