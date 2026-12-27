# Primer on the R1

The supervised connectedLab build tells a story about Maple, a little honey brown bear in a red scarf. Maple discovers a golden star under a curling fern. The next page is made on demand. A single app runs as Home. There is no desktop publisher, typing, review screen or child-accessible settings panel.

## Reading

- Tap a picture to move on. The clock starts on an accepted tap. For two seconds further taps are ignored. While a request is running they are discarded, never queued.
- At the newest page the current picture breaks into a gently swirling cloud of colored squares. A worker asks DeepSeek for a new scene, FLUX for one image, then DeepSeek for a short safety and continuity screen. The visual effect stops on loss of focus, pause, completion or after 24.5 seconds. The effect honors disabled animations and does not hold the display awake.
- Use the wheel to revisit saved pages immediately. Tapping on a saved page moves forward through the cache. Wake, reboot and wheel turns do not initiate purchases. The six-page trial includes the seed. It ends without a refill or automatic restart.
- A failed request keeps the previous picture and may show “Paused”. A lost text plan can use an unused local continuation on the next tap, reserving the lost plan at full cost. A missing image or review receipt blocks spending. Do not repeat an uncertain paid call.

## Generation and storage

The app uses [DeepSeek V4.1 Flash 1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214) via DeepInfra FP8 for scene choice and analysis. The writer receives up to three previous story descriptions. It uses low reasoning effort and returns only one short scene, requested at 8–14 words. The app checks its syntax, size, repetition and forbidden terms before putting the description into the fixed FLUX prompt. It does not display the caption or reasoning. These checks cannot establish semantic safety on their own. No touch location, camera photo, voice, account information or device identifiers are added to the prompt.

[FLUX 3 Image Klein](https://openrouter.ai/black-forest-labs/flux-3-image-klein) uses one 3:4 JPEG at the 768 tier from Black Forest Labs. Each continuation carries the last generated page as its single [image reference](https://openrouter.ai/docs/guides/overview/multimodal/image-generation). Klein is asked to advance the action from that picture while preserving Maple and the setting. No corrective image requests. Visual continuity and framing flags can change a subsequent prompt. A negative safety decision withholds the new page.

DeepSeek sees the exact center-cropped 480×640 image, plus the opening reference on later pages. It returns four booleans for safety, character consistency, scene match and framing. Object labeling is disabled. The app ignores previous annotation fields and sends no requests for labels before or after display.

Private no-backup storage under `maple-star-v1` retains the original responses, screen JPEGs, scene descriptions, validated verdicts and charge records. A digest ties the rendered page to its scene and verdict. Prior Pip images remain separate for later review. There is no upload to a review server. Deleting app data or uninstalling can destroy the archive.

The local spending limit is USD 0.10 for this trial. A draw is quoted at most USD 0.008, a plan or analysis reserves USD 0.0015. Even the maximum six images, five plans and six checks total USD 0.0645 at those limits. The app records reservations before POST and rounds receipts up to microdollars. Local accounting cannot enforce a provider invoice. A previous Pip review and the host grounding probe were separate.

## Supervised setup

Run `make test-host lint build-stock-lab`. The private test APK is `android/app/build/outputs/apk/connectedLab/app-connectedLab.apk`. Only connectedLab exposes setup and requests INTERNET. The non-debuggable TEST_ONLY provider requires shell UID and DUMP permission. Use only a verified, authorized, awake device with a locked owner and explicit spend authority. A one-time 73-byte pipe at `content://org.primer.book.setup/maple-credential` provisions and starts the seed. With an existing credential and an empty Maple archive, a privileged insert at `content://org.primer.book.setup/start-maple` with `book:s:maple-star-v1` starts the run. No caller-defined prompts, models, page counts or spend limits. Read-only `status` and `screening` paths report the ledger and sanitized scene information. The shell-only `content://org.primer.book.setup/timing` query returns the most recent generation’s monotonic offsets in microseconds, measured in memory from the accepted request. For HTTP steps, sent marks completion of the body write, headers marks receipt of the status, and body marks completion of the read. Network intervals include transit, upstream queueing and compute. The Android [frame commit callback](https://developer.android.com/reference/android/view/ViewTreeObserver#registerFrameCommitCallback(java.lang.Runnable)) marks submission to the swap chain. Actual panel timing requires external measurement.

This is an adult-operated lab trial. [OpenRouter terms](https://openrouter.ai/terms) require users to be at least 18. Automated checks do not establish suitability for a child. The unattended connected reader is not cleared for handoff.

Pass credentials only on private standard input. No secret in command arguments, URIs, shared storage, clipboard, logs, source, Git or build configuration. Android Keystore holds a non-exportable AES key. The app stores authenticated AES-256-GCM ciphertext and IV in no-backup private storage. The bearer key is available in memory during requests. Hardware backing has not been verified. A compromised OS or app can misuse it. Prefer a separate low-limit key and revoke it at OpenRouter if compromised. This trial uses the owner's existing shared key. Do not revoke it without considering other users.

The offline APK can leave an explicit UID network restriction attached after an in-place upgrade. The [hardware record](HARDWARE_SESSION.md) documents the one-time correction. No firmware update is needed for the native app.
