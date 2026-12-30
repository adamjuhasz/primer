# Primer trust boundaries

See the [hardware handoff](HARDWARE_SESSION.md) for the supervised R1 configuration. The [1750 session](HARDWARE_SESSION.md#stage-5-linked-side-button-update) booted into a locked book with the local speech model ready. The boot check did not exercise the physical controls, microphone or a paid turn. **An adult must operate this test device.** Assume a child can repeat gestures, reach the launcher and encounter unsuitable content.

## Which build can do what?

| Build | Access and trust |
| --- | --- |
| Offline `debug`, `fault`, `lab`, `stockLab` and `stockFault` | No app internet or microphone permission. Debug and fault builds accept private test staging. Lab builds bundle a finite fixture book. The public TEST key allows anyone to sign a fixture. |
| Offline `release` and `appliance` | The [release placeholder](../android/app/src/release/java/org/primer/book/Edition.kt) has no content trust root or owner enrollment. The [appliance](../android/app/src/appliance/java/org/primer/book/Edition.kt) requires lock task and uses its bundled book configuration. Neither provides an approved production import path. |
| `connectedLab` and `voiceLab` | Both are test-only and request [internet access](../android/illustrations/src/main/AndroidManifest.xml). Only `voiceLab` also requests [microphone access](../android/speech/src/main/AndroidManifest.xml). Both expose supervised setup and history. |
| `connectedOs` | Separate engineering build with internet and setup. Its [edition](../android/app/src/connectedOs/java/org/primer/book/Edition.kt) disables shell history and screening. |

The [build configuration](../android/app/build.gradle.kts) selects these sources and assets. An offline APK's permission boundary says nothing about other apps or system services.

## Content and spending

The [offline importer](IMPORT.md) checks trusted signatures, page digests, structure, size and revision before switching books. It can recover the previous validated book. A signature establishes origin and integrity under the selected key. Suitability requires separate adult review.

The connected reader sends story context to a writer, scene descriptions and a preceding picture to an image model, and narration text to a speech service. The [transport](../android/illustrations/src/main/java/org/primer/illustrations/Router.kt) uses HTTPS to OpenRouter with redirects disabled. Requests ask providers to deny data collection. Provider handling remains outside the app's control. Local checks reject malformed results and some unsafe wording. Images and spoken stories can appear without review.

**There is no app spending cap.** A single turn can buy eight pages and start another eight. Automatic reading stops when the last narration in the current eight-page set finishes, even with another set ready. Waiting on **Keep going** does not initiate a refill. Any tap on that screen or a single click can trigger the next paid set. It is a pacing control, and anyone holding the device can continue. Pausing with the wheel stops automatic advance after the clip. Work already sent can still finish and incur charges. The [reader ledger](R1_BOOK.md#inference-history) tracks purchases and uncertain receipts. Check provider charges before retrying.

## Credentials, speech and records

- [Vault](../android/illustrations/src/main/java/org/primer/illustrations/Vault.kt) encrypts the OpenRouter credential with AES-256-GCM using Android Keystore. The private no-backup directory holds the IV and ciphertext. The app decrypts the credential for requests. Hardware backing is unverified. A compromised app or OS can use the account.
- [Local recognition](PUSH_TO_TALK.md) uses a bounded memory queue and Vosk. Primer does not upload or save microphone audio or maintain a transcript history. The filtered idea goes to the writer. A name can resemble an allowed word. Only adults should speak, without personal details.
- [Private inference records](R1_BOOK.md#inference-history) can contain prompts, outputs, references, timings and charges. Voice-directed branches omit prompt and result text from these logs. Saved scenes, images, narration and later requests can still reflect the idea. The reader keeps inference records in private files rather than Logcat. System and policy diagnostics remain possible.
- The [setup provider](../android/app/src/connectedLab/java/org/primer/book/SeedProvider.kt) requires Android's DUMP permission and shell UID 2000. It checks exact paths. The credential pipe accepts a one-time write without readback. Provisioning or starting an empty book can incur charges. An authorized shell can inspect status and timings and, on the supervised builds, read story records and images. Treat shell access and exports as sensitive.

The [supervised reader trace](../tooling/reader_host/README.md#replay-a-supervised-reader-trace) exposes recent interaction types, relative timing and eligibility flags to the authenticated shell. These can reveal usage patterns. Keep captures private. The bounded in-memory trace resets with the reader process. It is separate from the on-device inference archive.

## Lockdown and physical access

The [owner policy](../android/policy/src/main/kotlin/org/primer/policy/Kiosk.kt) restricts installation, USB file transfer and other settings. The [stock reader](../android/app/src/stockLab/java/org/primer/book/HomeActivity.kt) checks dedicated lock task, unlock and wake state. Screen pinning fails the lock check. The [button relay](BUTTON_GESTURES.md) and reader check physical press linkage, sender identity and session before accepting speech. V3 also checks the layout selected by Android. A privileged change to the [layout](../tooling/device/BUTTON_LAYOUT.md) swaps the speech and power gestures for the next sequence. Physical gesture and shutdown testing remains open.

The [exit gesture](R1_CONTROLS.md#leave-the-book-adjust-brightness-and-return) intentionally stops lock task and opens the system launcher. It has no PIN. Anyone who learns it can reach available Android surfaces. Owner restrictions persist. The unlocked bootloader and authorized USB maintenance path are outside the reader's protection. Keep the device and authorized Mac under adult control.

## Before child use

Require a reviewed offline book and fallback, production signing and key custody, authenticated owner-only transfer, and tested recovery. Remove test keys, debug access and supervised services from the child build. Verify the final firmware and app together, including launcher access, system dialogs, overlays, accessories, sleep, power-off and recovery after crashes. Check network and sensor access across the OS. The [hardware record](HARDWARE_SESSION.md) and [recovery limits](RECOVERY.md) describe the current evidence and remaining risks.
