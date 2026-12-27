# Primer on the R1

One native Android package, `org.primer.book`, runs as Home. **Pip and the Pocket Moon** has six scenes and a finite ending. Tap to advance, turn the wheel to go either way. There is no authoring screen, approval queue, chat, keyboard, free-form prompt or desktop companion.

## Pictures and cost

The connectedLab reader uses the cached 480×640 JPEG for a scene or draws its local illustration. This means the whole book works without connectivity. Opening, waking, turning pages and rebooting never initiate paid requests. Only a fresh, explicitly authorized one-time setup can initiate generation. The fixed prompt and six scenes live in `android/illustrations/src/main/java/org/primer/illustrations/Book.kt`. There is no separate review step. Model output can be unexpected. This TEST_ONLY build is for supervised trials and is not cleared for child handoff.

The original V4 run submitted six requests. Four network illustrations were cached. Pages one and six use local drawings. The first response failed normalization before raw-response persistence was implemented. The last request ended without a cached result. Treat both as chargeable. The maximum reserved is USD 0.24. No additional generation was authorized. See the [hardware results](HARDWARE_SESSION.md).

The next setup uses Recraft V4.1 Flash V2 with a quote ceiling of USD 0.007 per output, USD 0.042 for six. [Price comparison](pricing/OpenRouter.md). This does not replace cached images or initiate a new run. The original budget guard remains to read earlier ledger entries. Per-page reservations are made before transmission. A missing receipt never authorizes an automatic retry. Bounded responses are retained in private storage while the device converts them to JPEG. The decoder checks dimensions and media type, scales and center-crops for the panel. File replacement is atomic. Each cache digest binds the JPEG to the specific scene.

## Credentials and setup

Run `make test-host lint build-stock-lab` for the supervised artifact at `android/app/build/outputs/apk/connectedLab/app-connectedLab.apk`. Only connectedLab contains the setup provider and INTERNET permission. There is no account or setup control in the reader. The lab provider accepts one 73-byte credential on a pipe restricted to Android shell UID and DUMP permission, on a verified enrolled, locked and awake unit. The current write path is `content://org.primer.book.setup/pip-six-flash-v2`. Writing a fresh credential requests the six-scene batch. Do not provision without explicit spending authority. An already provisioned unit rejects further writes. The read-only status URI `content://org.primer.book.setup/status` reports only state, presence of the key, cached count, unresolved reservations and amount accounted for in millionths of a dollar.

Pass credentials only on private standard input. No secret in command arguments, URIs, shared storage, clipboard, logs, source, Git or build configuration. Android Keystore holds a non-exportable AES key. The app stores authenticated AES-256-GCM ciphertext and IV in no-backup private storage. The bearer key is available in memory during requests. Hardware backing has not been verified. A compromised OS or app can misuse it. Prefer a separate low-limit key and revoke it at OpenRouter if compromised. This trial uses the owner's existing shared key. Do not revoke it without considering other users.

The offline APK can leave an explicit UID network restriction attached after an in-place upgrade. The [hardware record](HARDWARE_SESSION.md) documents the one-time correction. No firmware update is needed for the native app.
