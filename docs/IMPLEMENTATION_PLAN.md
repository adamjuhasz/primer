# PrimerOS — Codex implementation plan
**Revision 1.0 | December 26, 2026 | Target: one Rabbit R1, development begins without hardware**

## 1. Mission and boundaries

Build a dedicated, offline-first illustrated picture book for Adam's daughter, with a foundation for future educational activities. The R1 is an appliance, not a smartphone.

Priority order: (1) child safety and no unintended OS access; (2) battery life; (3) interaction responsiveness; (4) maintainability; (5) optional connected features. Battery is the primary performance optimization; safety is a non-negotiable release gate.

**V0.1 experience:** a finite collection of original, adult-approved pictures. Tap on a visible page to reveal the next one; wheel moves through the collection; at the end show a gentle, finite ending without autoplay or automatic restart. Physical button wakes and sleeps the R1 once integration is tested. No text entry, browser, account, chat, camera, microphone, advertising, notifications, rewards, background animation or open-ended conversation. The child's device should never call a cloud AI API. Adults independently generate, review and sign collections on the Mac. Direct use of OpenRouter by minors is not permitted under its current terms; do not equate parental ownership of an API key with eligibility. Check provider terms before any future child-driven inference or media generation. No child identity, images, recordings or location in service requests, fixtures, analytics or logs.

**Scope now:** build, run, test and document the app; build the adult content CLI and review UI; build a repeatable virtual-device test environment; prepare recovery and test plans; implement emulator-only hardware abstractions and a fixture-backed firmware inventory harness. Do not connect to, unlock, erase, flash, relock, provision or alter any physical device until a specific later human-approved hardware session. Do not try to build a new kernel first. Preserve charging, thermal and battery protection. No assumed availability of the user's Mac, R1, credentials or paid remote build infrastructure in a cloud Codex session.

**Success:** landed, tested code in a local Git repo, a reproducible installable debug APK, a signed fixture pack, a native app demonstration at 480 × 640 pixels, verified negative tests, a test/evidence ledger, and safe day-one instructions for the physical R1. An emulator pass does not prove real battery life, real screen/wheel/button behavior, physical recovery, or complete lockdown on a custom ROM.

## 2. Architecture decisions and repository

Use a single-purpose **Kotlin native Android View/Canvas application**, separate pure Kotlin JVM modules for state and pack validation, and an adult-only **TypeScript/Node CLI** with a localhost review interface. Prefer simple JVM/JCA and standard Android platform APIs to elaborate frameworks. No WebView or JS runtime on the R1. No persistent network or background worker in V0.1. A later OS decision can replace parts of the Android stack without rewriting the book logic. Keep a debug flavor and a separate release candidate; neither is authorized for child use solely by being compiled.

Suggested repository structure (create, then adapt names only with documented reasons):

```text
primer-os/
  AGENTS.md                         # persistent scope and device safety rules
  README.md                         # quickstart and demo walkthrough
  Makefile                          # discoverable reproducible commands
  docs/
    IMPLEMENTATION_PLAN.md          # this document
    DECISIONS.md                    # ADRs with alternatives and evidence
    STATUS.md                       # milestone and test ledger
    THREAT_MODEL.md                 # accidental escapes, content and USB
    PACK_FORMAT.md                  # strict versioned contract
    HARDWARE_SESSION.md             # staged, read-only first
    RECOVERY.md                     # candidate sources, verification, stop rules
    BENCHMARK_PROTOCOL.md
  android/
    gradlew, gradlew.bat, gradle/wrapper/
    settings.gradle.kts, build.gradle.kts
    gradle/libs.versions.toml
    core/                           # pure JVM: reducer, navigation, sleep policy
    content/                        # pure JVM: strict parser, validation, pack IO
    app/                            # native renderer, home activity, lifecycle
    policy/                         # DPC integration, provisioning checks
    benchmark/                      # instrumentation/benchmark module
  parent-tools/
    src/
      generate/                     # provider abstraction; mock default
      review/                       # adult localhost contact sheet and decisions
      normalize/                    # trusted image decode, resize and re-encode
      packs/                        # manifest, hashes, signature, verify
      cli.ts
    test/
    package.json, package-lock.json
  contracts/
    manifest-v1.schema.json
    vectors/                        # shared positive/negative files and signatures
  fixtures/
    art/                            # deterministic nonpersonal synthetic images
    packs/
    traces/                         # simulated input/ADB/current data, labeled fake
  bench/
    replay/                         # reproducible action sequences
    power/                          # energy spreadsheet/model CLI, parser tests
    results/                        # machine-readable run records (gitignore raw)
  tooling/
    doctor/
    emulator/
    device/                         # read-only probe plan; no active flash scripts
  firmware/
    candidates.md
    source-manifest.json            # upstream repos, revs, hashes, prerequisites
    recovery-manifest.template.json # no actual device serial or personal info
  .github/workflows/                 # optional CI, local tests remain authoritative
  .gitignore
```

Keep dependencies and lockfiles in Git; don't commit SDKs, AVDs, SDK local paths, secrets, unreviewed real media, downloaded firmware or proprietary vendor binaries. No GitHub repository creation/push unless asked. Do not commit a personal signing key or OpenRouter key. Test keys are public fixtures with an unmistakable TEST designation and must be rejected by the release production trust store. Do not generate a real production signing key until the owner has selected its custody and recovery strategy.

### Execution environment

- Run Codex locally from the project root on the Mac. Start workspace-scoped with on-request approvals. Ask for required SDK/network installation access; never disable safety gates.
- Inventory `uname -m`, `sw_vers`, Java/JDK, Node, package managers, Android SDK paths, available SDK packages and emulator acceleration. Install a compatible stable JDK/Gradle/Android Gradle Plugin trio and commit the Gradle wrapper and checksum. Prefer JDK 17 if compatible with the chosen AGP. Pin versions after consulting current compatibility documentation rather than blindly using newest packages. Use a supported Node LTS with a lockfile. Record versions in `docs/STATUS.md`.
- Provisional Android: minSdk 30, compile/target SDK 36 if tooling supports it; confirm candidate ROM APIs before freezing targets, test API 33 and 34 plus a recent target API. No native NDK dependency for initial app.
- AVD: non-Google AOSP image if available, ARM64 on Apple Silicon / compatible x86_64 image on Intel Mac; no Play services required. Simulate R1 geometry: portrait 480 × 640 physical pixels (3:4), test density examples 160/240/320 dpi and actual effective window insets, not just CSS dimensions. Use emulator-only `wm size 480x640` and `wm density 240` if required. Restore emulator overrides on cleanup. The R1 hardware, density, drivers, sleep and InputReader mappings are NOT emulated accurately by this profile.
- If accelerated emulator unavailable in the current environment, complete pure JVM/Node tests and build where toolchains permit; mark instrumentation as BLOCKED. Do not substitute a web demo for the native app or call host-only tests an emulator pass.
- A full AOSP source build usually belongs on a separate supported x86-64 Linux builder. Prepare manifests and review candidate branches now, but no big paid build, no broad source sync and no device flash on the preconnection phase.

## 3. Work packages: implement before the R1 arrives

### P0 — Reproducible scaffold and evidence harness

**Deliverable:** Git repo that builds on a clean Mac and runs offline fixture tests.

1. Create repo, copy this plan and companion agent rules into the root/docs; set up dependency pinning and small module boundaries.
2. Implement `make doctor`: prints tools, versions, emulator availability, selected emulator serial only; distinguishes missing prerequisites and never installs or modifies devices.
3. Define the Make targets in section 7, each returns nonzero on failure and writes readable logs. Bootstrap scripts must be idempotent; install dependencies only after approval and verify versions. Use SDK package manager names discovered at runtime. Pin CI references.
4. Separate unit, integration, instrumentation, security and hardware test categories. Each test ledger row includes commit, command, environment, expected result, actual result, artifact path and classification (HOST, EMULATOR, REAL_R1).
5. Add deterministic image fixtures and repeatable seed data so build/test never needs an AI API key. Use programmatically rendered simple colored shapes/indexed test patterns; all synthetic fixture images are clearly test-only.

**Acceptance:** clean clone (or separate empty worktree) builds and runs core tests without cloud credentials, personal data or attached hardware. If tooling cannot run, exact blocking command and error are logged. No fabricated passes.

### P1 — Native book engine and interaction design

**Deliverable:** Kotlin application runs on virtual R1 and plays a finite fixture book entirely offline.

- Use a pure deterministic reducer. Inputs: Tap, WheelPrevious, WheelNext, Wake, SleepRequested, Resume, ImportCommitted, DecodeSucceeded/Failed, MemoryTrim and ClockAdvance (test fake clock). Events are serialized. Model modes BOOT/FALLBACK, PAGE, END, ASLEEP and optional internal MAINTENANCE (never reachable from normal touch). No privileged call in core.
- Tap on a page advances exactly one page if accepted; one logical action per valid pointer-up, suppress duplicates from multi-touch, pointer cancellation, down/up repeat or rapid noise. Wheel rotates backward/forward through pages, one logical event per accepted detent. Specify coalescing and debounce with a configurable deterministic window (start 100 ms independent of physical hardware; tune after mapping). Do not require every raw event in a burst to advance; test accepted events and report coalesced events separately. No out-of-bounds indices, infinite cycling or random page selection. An ending page is stable; a parent selects/restarts a collection. Turning the wheel backward can revisit a page.
- Input abstraction: emulator/backing tests inject semantic action events; emulator keyboard mapping e.g. left/right arrows and a dedicated synthetic power action via debug instrumentation only. Native Android touch dispatch and emulator device power-key testing are separate from semantic fake events. Real R1 physical power/wake is OS behavior, not guaranteed interceptable by the app.
- Use Activity + custom View and Canvas, fullscreen immersive API compatible with selected Android versions, no reusable phone navigation layout. At 480 × 640, let the page fill screen without accidental controls; use deterministic center crop in normalized adult pack. Make large art and a simple ending; no small target buttons. Design useful fixed-layout fallback with a baked-in **approved** safe local image, not remotely loaded artwork. Fixtures are for dev only, approved baked-in art required before release.
- Decode off UI thread with a bounded executor, cache current + adjacent pages and prefetch only when visible and active. 480 × 640 × 4 = 1,228,800 B (~1.17 MiB) per ARGB_8888 bitmap; three pages ~3.52 MiB raw. Provisional cache cap 12 MiB of decoded bitmap bytes (track allocation size); prevent unbounded decode jobs and stale results on rapid navigation; do not recycle a bitmap in use. No periodic repaint or polling; render once when state changes, then idle. No permanent wake lock or active keep-screen-on. Respect OS sleep lifecycle and cancel unnecessary decode tasks on stop. On resume reconstruct current book and page, not a blank network loading screen.
- Persist last page and active pack safely (atomic small-file or transactional update), defined crash semantics; never do blocking disk or crypto on tap/UI thread. Boot with last validated collection or baked-in fallback. Memory trim drops nonvisible cached pages, with safe reload. Avoid animations until performance evidence.

**Acceptance:** 100 synthetic pages, all presented at target dimensions; 1,000 deterministic semantic actions across tap/wheel/multitouch/burst/rotation/cancel boundaries; no index failure, ANR, external activity or unbounded memory. 20 process-kill/relaunch cases recover valid last state or last committed page. Run emulator screenshot checks at 3 densities, end-of-book and fallback, app lifecycle/background/resume. Render invalid-pack errors as fallback to last-known-good, not a system picker or raw error. Track app size, memory, frame callbacks and cache behavior, not a claim of real latency or endurance.

### P2 — Signed content pack contract and transactional importer

**Deliverable:** a verifiable, portable signed image collection shared by parent tooling and Android app.

Use a versioned ZIP container treated as hostile input. Define the following with a JSON schema and same validation semantics in both languages. Keep the manifest exact UTF-8 bytes for signatures; no reliance on cross-language JSON property order or reserialization.

```json
{
  "schemaVersion": 1,
  "packId": "uuid-string",
  "revision": 1,
  "keyId": "test-v1",
  "title": "Forest creatures",
  "pages": [
    {
      "id": "page-001",
      "path": "pages/page-001.jpg",
      "sha256": "64-lowercase-hex-characters",
      "bytes": 12345,
      "width": 480,
      "height": 640,
      "mime": "image/jpeg"
    }
  ]
}
```

The example contains placeholders, not a valid signed pack. ZIP layout: manifest.json, manifest.sig (binary DER ECDSA signature), pages/*.jpg. Optional future content types need a schema change. Standardize ECDSA P-256 + SHA-256, Node crypto.sign and JVM/Android Signature SHA256withECDSA, public key in X.509 SubjectPublicKeyInfo. Sign the exact manifest bytes; verify against pinned trusted public key selected by bounded keyId lookup. No embedded untrusted key. Hash actual normalized bytes; every displayed page must be in signed manifest. Validate a golden shared positive vector and mutations across Node and JVM, not by signature byte equality (ECDSA signatures may differ). Approval evidence on adult side is linked to normalized asset hash; signing records a deliberate adult publication action, not automated moderation.

Initial resource limits (engineering choices; test and change explicitly): 1–100 pages, 256 KiB manifest, 512 KiB per JPEG, 60 MiB total archive/expanded bytes, max exact 480 × 640 decoded pixels per file, strict pack IDs and path grammar, reject unknown fields/version, duplicate IDs, duplicate ZIP names or JSON keys, traversal, absolute paths, alternate separators/symlinks, unsigned extra files, mismatched sizes/hashes, malformed/oversized media. Read with bounded stream counters even if ZIP metadata lies; avoid extraction into user-selected paths. Decode bounds before allocation. Restrict MIME and re-encode, JPEG baseline format, strip metadata from approved media. If available, use secure standard libraries rather than implementing crypto or ZIP handling independently. Test image decoding on Android.

Importer:
1. Read only from known incoming staging location; no generic browsable intent or exported import receiver in release. Debug/test-only ingress via controlled test harness or emulator ADB `run-as` app test staging. Verify actual mechanism on R1 later.
2. Verify detached signature before trusting page metadata, validate all files and decoding limits, enforce storage capacity, stage in app-private storage.
3. Flush/commit staged immutable version and switch active pointer through atomic same-filesystem transaction. Keep current and previous validated packs; prevent stale or lower revision for same packId by default, support parent-authorized rollback only to a still-verified retained version. Crash during verification/install/activation must not expose partially verified content.
4. If active file later corrupts, go to known-good previous or baked-in fallback; no crash loop, no automatic acceptance of untrusted content.

**Acceptance:** valid 1/100-page packs, signed fixture imported on emulator, then tampered manifest/signature/wrong key/unknown version/changed image/traversal/duplicate member and ID/ZIP bomb/truncation/oversized file/non-JPEG/corruption/disk-full/interrupted version switch rejected. Run shared positive and at least 25 explicit negative cases in Node and JVM plus Android import and lifecycle tests; report exactly which are tested in each layer. Existing pack remains readable after any rejection. Release config rejects dev/test key and omits debug ingress. Release parent-only transfer is a hardware integration blocker, not solved by debug ADB.

### P3 — Adult-only generation studio (TypeScript)

**Deliverable:** host CLI works with mock provider today, optional paid real generation only on explicit adult request.

- Define provider interfaces `listModels()`, `generate(request)` with structured results (media, actual reported costs if available, model/provider/request ID, error). Mock default returns synthetic fixtures, covers failure/error contracts and never makes network calls. Real OpenRouter adapter: validate eligible image model using the Images API catalog; POST `/api/v1/images`, use documented inline base64 response where supported, handle URL fallback only if safely fetched from vetted provider/CDN origins (HTTPS, bounded size/time, no arbitrary redirects/internal hosts); support actual response variants from current docs. Keep prompt templates and allowlisted model/provider configurable. Verify age/terms for adult use; no child prompts/voice/photo or data. No AI tool execution, supplied URLs or agent workflows in child app.
- Adult selects a finite topic (dinosaurs, woodland animals, colors, invented characters), theme, page count and cost limit. Start with 3 themes × 10 prompts. Generation is a separate manual adult job. Require explicit live flag, key from local environment/Keychain, planned limit and approved model. No secrets on command line, logs or APK. A dry-run lists proposed prompts, estimate and batch size before paid work; don't proceed if cost is unknown or approval absent. Enforce concurrency (initial 2), timeout, maximum attempts and bounded bytes. Treat timeout with unknown billing as uncertain, stop/reconcile instead of blind retry. Ledger tracks requested, completed, uncertain charges, rejected assets and actual returned usage/cost when available; stop at budget reservation, never promise provider will honor a local hard cap unless independently enforced. No automatic API egress in CI/tests.
- Adult review localhost-only session, authenticated/unguessable session token, no public listener, CSRF protection, local private paths, safe escaping, no embedded remote HTML/URLs. Grid previews exact normalized 480 × 640 image; approve/reject each hash individually, mark reason optional. No bulk auto-approve. Change/crop invalidates previous approval. Machine screening optionally raises flags, never replaces adult sign-off. Reject scary or disturbing images, graphic errors, sexual/violent content, implied personal identities, unintended brands and text. Original character designs only. All release assets must be reviewed after transformation. Preview final ordered book including ending. Test mock approvals may be automated in tests but do not confer production approval.
- Normalize with a maintained image library, EXIF orientation handled, resize deterministic center crop 480 × 640, JPEG encode and strip all ancillary metadata. Test format mismatches, large input, decode failures and content hashing. Store source candidates privately and approval manifest separately; only approved normalized bytes published.

Example target CLI (implement and document, not commands that exist yet):

```bash
npm ci
npm test
npm run primer -- generate --theme forest --count 10 --provider mock
npm run primer -- review --collection forest --bind 127.0.0.1
npm run primer -- pack --collection forest --key test --out ../fixtures/packs/forest.primer
npm run primer -- verify --pack ../fixtures/packs/forest.primer
```

**Acceptance:** mock generation → normalize → review → sign → verify → Android import → correctly ordered playback offline. Simulate 401, 429, 500, timeout/uncertain billing, budget exhaustion, malformed output, oversized base64, disallowed host and duplicate generation. Ensure rejected and unreviewed assets are categorically excluded from signed output. A live paid comparison is optional and separately authorized: choose at most two or three *currently eligible* models, 30 fixed adult-written prompts, report p50/p95 latency, actual cost per accepted image, byte size, adult acceptance rate and consistency; record unavailable/null values accurately. Do not run automatically.

### P4 — Dedicated device policy and escape-testing

**Deliverable:** separate emulator-only DPC provisioning and kiosk test suite, independent of lower-level ROM changes.

- Implement Debug/Home and separate candidate release configuration. Declare HOME/DEFAULT launcher category and use DevicePolicyManager.addPersistentPreferredActivity from the device-owner component, allowlist only Primer for lock task (not voluntary screen pinning), configure lock task features conservatively, always check policy state before claiming locked. Add device-owner restrictions to disallow relevant settings/config/install/reset/debug/safe mode where supported; test behavior across targeted API versions. Do not block necessary power-off, emergency or physical safety functionality. Handle lock-screen and direct boot deliberately: device-protected storage can contain only essential approved fallback/config; credential-encrypted content only after available; if inaccessible, safe fallback, never expose a login/setup flow to the child. No general launch intents, browser, keyboard, camera or audio recording. Use minimal exported components, explicit intents, no unexpected permission requests.
- Fresh disposable AOSP emulator only: install debug APK, provision DPC with Android's supported test method (`adb -s <emulator-serial> shell dpm set-device-owner <package>/<receiver>` after prerequisites and account/setup check), then configure and run tests. If API/OEM policy refuses, report blocker instead of injecting root policy hacks. Test default HOME after reboot. Debug provisioning can use ADB on emulator; release candidate must not leave it enabled. Disable ADB only after a verified parent service/recovery approach exists on actual R1. Never invoke owner/permissions provisioning on physical device automatically. 
- App crash handling: prefer persistent HOME + standard lifecycle/ROM support, no always-on watcher or unrestricted privileged service. Non-crashing fallback accepts invalid pack and decode failures; measure crash dialog behavior, repeated-crash handling and recovery. A crash recovery path which opens launcher chooser/settings/ANR dialog is a failed test, not solved by promising a custom ROM. Document ROM-level requirements if DPC alone fails.
- Threat model accidental escape versus deliberate physical tampering; real bootloader unlock remains a hardware security limitation. Enumerate system bar, Home/Back/Recents, volume, notification shade, rotation, overlays, split screen, system dialogs, external intents, USB accessory prompts, keyguard/low battery, app crash and reboot. Run UIAutomator plus synthetic event tests on emulator, assert visible resumed activity/package via debug harness, captures/logs. Add test-only attempted external app launches. Check installed application and exported component/permission list; no INTERNET in child APK, no camera/mic permission, no debug receiver in candidate release. Test multi-touch and fast random input.
- Parent admin stays off device; no secret tap sequence or guessable PIN as sole defense. Debug import path is deliberately limited to disposable emulator. Hardware integration needs an authenticated release service or managed physical parent-only provisioning before child use; no persistent root ADB, open listener or root socket.

**Acceptance:** 20 emulator cold boots, 20 crash/relaunch injections, 1,000 seeded random gestures/keys plus listed explicit escape attempts; report zero accidental exits in *tested* scenarios, screenshot/context on failure. Check app resumes with airplane mode and no account. Release manifest static checks pass. API differences and unsolved firmware-level escape cases become BLOCKED release gates rather than false passes.

### P5 — Performance and battery engineering before the silicon

**Deliverable:** reproducible instrumentation and a tested power budget model. Actual R1 power and latency remain UNKNOWN.

- Make a replay harness: timestamp semantic accepted event, decode start/end, queue, state commit, draw/frame metrics; trace input, draw, cold start and suspend lifecycle using platform Trace sections and Android frame timing/Perfetto or Macrobenchmark where supported. For emulator, report functional behavior and relative traces only; Android docs caution emulator benchmark timing is not representative of real devices. Do not suppress warnings just to claim a pass.
- Host and emulator: replay 200 warm transitions, 30 cold starts, 100 logical fake wake/sleep cycles, rapid tap bursts, cache eviction, process kill and invalid pack. Check percentile math, no extra render/timer work after settle, no UI thread disk/crypto/network, no pending wake locks, alarms or scheduled jobs caused by app. Inspect thread counts, cache bytes and memory trend (provisional no growth after repeated same-book navigation). Capture cold-start and trace reports when supported. Test first frame vs actual display response as distinct measures. Do not equate simulated lifecycle wake with R1 suspend.
- Battery model CLI (pure Python or TS, choose once, no extra dependencies): usable mAh = measured/assumed capacity × usable fraction; day draw = sum of per-mode current × duration hours, with idle time = 24 h minus active, sync and any distinct wake states. Never double-count sync current; if charging-only, exclude unplugged sync. Input validation: hours nonnegative and sum <=24, finite numeric currents nonnegative, usable fraction >0 and <=1. Return endurance days; flag zero daily draw as undefined/infinite model result, never divide by zero. Write CSV/JSON and tested sensitivity grid. Separate inference from actual device current data. 
- Baseline assumptions: 1,000 mAh nominal; 0.8 usable; 0.25 h/day active at 250 mA; 23.75 h idle; no unplugged sync. Golden cases 28 mA -> 1.10 d; 8 mA -> 3.17 d; 2 mA -> 7.27 d. Idle maximum for 3, 5, 7 days respectively 8.60/4.11/2.18 mA (approx.). Test altered capacity, additional active time and radio sync, invalid inputs. The profile is a bench workload, not child screen-time advice. Model real health separately.
- Prepare scripts for parsing captured read-only `dumpsys battery`, `dumpsys power`, `dumpsys batterystats`, kernel/suspend logs and current/charge counter outputs when available. Use fixture traces and reject unknown units/sign; not all interfaces exposed by ROM. Never infer battery-side current from connected USB charging current; don't start device writes or instrumentation that changes sleep during endurance measurements. Unplug during power test, log after. Actual direct battery instrumentation only with appropriate equipment and expertise; no opening or modifying the child's device.

**Acceptance:** reproducible fixture workloads plus unit-tested parser, percentile and battery math, labeled reports distinguishing hypothetical from measured. Target physical gates (not emulator claims): active tap-to-photon p95 <=100 ms, p99 <=200 ms (200 accepted events); wheel p95 <=100 ms; button wake-to-visible p95 <=750 ms stretch 300 ms (100 actual deep-sleep cycles); boot-to-usable book <=30 s (20 cold boots); crash-to-book <=3 s (test repeat crash limits); three-day mixed profile measured on R1 or explain failure. Actual gate data requires real hardware.

### P6 — Firmware research, safe handoff and first-session preflight

**Deliverable:** vetted candidate/source inventory and non-destructive hardware runbook, without actually flashing.

1. Inventory official Rabbit developer unlock, stock firmware archive and flashing tool; record source URL, retrieved version, commit/tag, SHA-256 locally computed and any available publisher checksums, licenses, account/developer mode dependencies and tested transport platforms. Do not assume all stock version files recover every device or that online activation will remain available. Record exact evidence and unresolved conditions; do not fabricate hashes or release names. Store downloads privately only if authorized and verify provenance. 
2. Compare Haretic (device-specific kernel/vendor) and one supported vendor-kernel GSI/AOSP path. Review security of each: root shell/network services, debug flags, SELinux, vendor binaries, known issues, dependencies, compatibility prerequisites, maintenance. Reject unauthenticated root shell designs. Collect versioned source/manifest references for later Linux build; no kernel or bootloader modifications now. CarrotOS is precedent, not a trusted release baseline.
3. Inventory likely interfaces (touch, wheel, side key, display, speaker, power, battery gauge). Create mapping table with observed blank fields; preserve hardware-specific code behind adapters. Prepare emulator fakes with explicit simulated names. Write verified stock recovery checklist and preflight dry-run, but no script that autonomously flashes. 
4. Implement safe `make hardware-plan` to print proposed read-only commands and what data they would collect. Physical session has separate authority. `tooling/device` must fail closed without explicit physical mode and selected serial; read-only allowlist, no broad regex matching, subprocess args not shell interpolation. Default every ADB mutating action to require a uniquely identified emulator using the dedicated guard; confirm emulator identity from `adb devices -l` plus `adb -s SERIAL emu avd name` and/or trusted emulator metadata; abort ambiguous/multiple target rather than selecting first. `fastboot` mutating commands prohibited altogether until physical session. Test parser/guard with mocked device lists, multiple devices, offline/unauthorized and non-emulator serials. No actual USB enumeration needed preconnection.
5. Prepare R1 handoff: one-device development, owner keeps stock recovery artifact, record IMEI/serial privately (redact logs), USB cable that supports data, charge >60% recommended preflash buffer, stable Mac power, no hub if unreliable, ensure physical access. Verify actual hardware version and recovery entry path without writes. Confirm backup/recovery limitations and warranty loss. Owner must approve any unlock/erase/flash/DPC provision after reviewing exact device, partitions, commands, effects and rollback. No physical change on implicit permission to develop host software.

**Acceptance:** source manifest includes pinned upstream version(s) or explicit unknowns; no unsupported claims of restorable bootloader; dry-run shows read-only device inventory plan; mocked target safety tests pass. Hardware plans and test matrix are readable by another engineer and no writes to physical device occur.

## 4. Integration sequencing after connection (NOT part of preconnection authorization)

Gate A — Read-only: inspect real device serial alias, stock firmware/build/kernel, battery health/gauge, developer activation, data availability, read-only USB diagnostics. Establish observed stock behavior, get correct recovery artifacts and check official unlock prerequisites; do not unlock yet. Confirm that stock recovery transport works without destructive operation if supported; type/size of partitions and backup possibilities depend on device. If access missing, document and ask owner.

Gate B — Owner approved recovery and alternate firmware: review stock restore path and risks; approve one operation at a time. Developer mode voids warranty; unlock may wipe data. Prefer documented official path when eligible. Do not overwrite preloader, bootloader, PMIC or unique calibration/identity/security partitions, or lock bootloader, unless a separate explicitly authorized and researched exceptional task exists. Do not assume exact fastboot/GSI steps before verifying stock revision and image compatibility. Stop on unexpected partition map, low battery, USB disconnect, missing hashes or unknown recovery status. Test recovery and first ROM under supervision. With one R1 retain known bootable config/restore artifacts and never proceed into low-level experimentation as routine work.

Gate C — Native app on actual ROM: apply known debug app, install signed test fixture pack, collect screen geometry/density and actual InputDevice/getevent mappings when authorized; verify semantics under touch/wheel, button and wake. Compare Haretic vs vendor-kernel only if recovery stable and owner approves another flash. 
Gate D — Power: measure stock before replacing if possible. Measure screen-off baseline with Wi-Fi/cellular state controlled, 12+ h idle and repeated 24–72 h mixed profile per viable build; record battery age, percent/charge counters and uncertainty. Use same app, brightness, ambient conditions and scripted actions. Prefer lower measured current with reliable resume, charging and safe lockdown. Avoid active host USB during resting measurement.
Gate E — Release lockdown and content transfer: verify parent-only authenticated maintenance/pack delivery, signed owner key custody, release APK and ROM signatures, enforce no test keys/debug paths or network on app; no persistent root/debug services; security patch review and restore rehearsal. Run physical escape matrix (20 boot cycles, 100 wake/sleep, 1,000 gestures/buttons, charging/USB prompts, safe power-off), battery and latency gates. Preserve hardware safety. No claim of verified boot/physical tamper resistance absent key/relock proof; don't relock the R1 as part of this gate.
Gate F — Parent acceptance: verify every child-visible asset is explicitly approved, use a physically suitable intact device with supervision, no heat/swelling/loose parts; demonstrate parent maintenance and removal of escaped OS paths. Only owner decides child's use after all mandatory tests pass. 

## 5. Confidence and evidence gates

| Capability | Build/test now | Confidence before real hardware | What remains |
|---|---|---|---|
| Native offline picture app | Yes, host + AVD | High | Actual display and memory/latency |
| Finite tap/wheel navigation | Yes, semantic fakes and input tests | High | Actual wheel detents, OS key routing |
| Parent generation mock and review | Yes | High | Paid live provider test and adult review |
| Signed pack verification/rollback | Yes, cross-language and AVD | High | Parent-only physical transfer/production keys |
| Permanent HOME + lock task | Yes, disposable AOSP AVD | High for Android mechanism, medium on R1 | Device owner eligibility, actual ROM escape surfaces |
| Boot/fault recovery | Yes, emulator tests | Medium for custom R1 ROM | Physical boot, system crash dialogs |
| No network from child APK | Yes, static manifest/test | High for APK | ROM-level services, radio behavior |
| No idle render/worker loops | Yes at app layer | High for app | Kernel/radio/background OS activity |
| Tap-to-photon <100 ms p95 | Trace infrastructure only | High design potential, not demonstrated | Physical display latency |
| Physical button wake <750 ms p95 | Fake lifecycle and AVD power only | Medium | True suspend and button wake source |
| 3-day mixed-use endurance | Model and parser only | Medium | Battery age, measured current and actual runtime |
| 5-day endurance | Model only | Low | Deep suspend <=~4.1 mA under profile |
| Owner-key verified boot, safe relock | Research only | Experimental | R1 bootloader support, recovery; out of scope |
| Full Linux/own kernel | Research only | Low for near-term | Drivers, PMIC, vendor support; defer |

Classification: **PASS_HOST** tests run locally; **PASS_EMULATOR** tests run on named AVD; **PASS_REAL_R1** matched measurements on exact physical build; **PARTIAL**, **BLOCKED**, **NOT_RUN** are not passes. If a step cannot be executed (SDK missing, no emulator acceleration, network blocked, API key absent), record it and continue independent work. Do not make completion contingent on obtaining access to an attached R1 now.

### Requirements traceability and definition of preconnection done

| ID | Test or artifact | Pass condition |
|---|---|---|
| H01 | Toolchain doctor and clean build | reproducible version-pinned build, no R1 or API key |
| H02 | Native book state unit tests | 1,000 seeded events, no state violation |
| H03 | Pack shared vectors | cross-language positive and >=25 distinct negatives, no unsigned page |
| H04 | Import crash/failure simulation | interruption maintains previous valid pack |
| H05 | Parent generation/review | mock end-to-end, no unapproved media; provider error/budget tests |
| H06 | Battery model and trace parser | golden calculations plus validation and percentile tests |
| H07 | Device command guard | mock serial/identity cases never mutate physical devices |
| H08 | Candidate release static inspection | no network permission, test signing trust, debug ingress or unneeded sensors |
| E01 | Demo on 480×640 AVD | signed fixture book plays offline; screenshots for start/page/end/fallback |
| E02 | AVD lifecycle | 20 boot and 20 crash/relaunch cases; failures captured |
| E03 | AVD kiosk | tested escape matrix, 1,000 randomized input events; zero escapes in documented scenarios |
| E04 | AVD perf exercise | 200 warm input traces and 30 starts; relative timings only; no uncontrolled app work |
| E05 | AVD importer | valid pack accepted; malicious and corrupt fixtures rejected; fallback displayed |
| R01 | Verified hardware inventory and recovery | NOT_RUN until connection; no physical mutation |
| R02 | Actual latency/power | NOT_RUN; compare real same-workload baselines |
| R03 | Release security and parent transfer | NOT_RUN; physical test and production key custody |
| R04 | Physical suitability and content approval | NOT_RUN until careful adult evaluation |

A preconnection release **candidate** may be built and tagged `v0.1.0-prehardware` only after H01–H08 and E01–E05 pass; if any emulator gate is blocked, tag only a host-development checkpoint and state outstanding work. No electronic child-facing release until R01–R04 are fulfilled. Set actual package/application ID after checking repository; avoid claims of release signing when only debug APK generated.

## 6. Ordered implementation milestones and estimated effort

These are rough engineering work estimates, not commitments or measured Codex runtime. Codex may iterate on multiple files and tests automatically but failures, SDK downloads, emulator acceleration and external approvals can extend elapsed time. Execute in order where dependencies require; independent units may be developed while SDK setup is blocked.

| Milestone | Depends | Estimate (focused work) | Demo |
|---|---|---|---|
| M0 P0 scaffold + doctor | none | 0.5–1 day | repo, tests, pinned toolchain |
| M1 P1 book engine | P0 | 0.5–1.5 days | native virtual picture book |
| M2 P2 signed packs | P0 + core contract | 1–2 days | tamper tests and atomic import |
| M3 P3 parent tooling | P2 contract | 1–2 days | mock generate/review/sign/import |
| M4 P4 kiosk and robustness | P1/P2 | 1–2 days | AVD locked HOME, reboot/escape tests |
| M5 P5 bench and P6 preparation | P0, app for traces | 0.5–1.5 days | traces/model, safe runbook |
| M6 integration quality and handoff | M0–M5 | 0.5–1 day | tagged checkpoint, docs, evidence |

Total planning range ~5–11 focused engineering days, not a request to leave an agent unattended for that time. A usable minimal native demo may be reached much sooner than full validation. Prioritize a vertical slice and fail-closed workflow: M0 then M1 with fixture pack, then signature/import and parent CLI, then debug kiosk. Avoid overinvesting in production firmware until we learn the actual R1 baseline. P5 battery mathematics/fixtures and P6 reading-only research can start immediately; AVD traces depend on app.

## 7. Development command contract

Codex should implement these named commands rather than inventing a different manual workflow each run. Initially no command exists, apart from standard package tools. Ensure `make help` accurately describes prerequisites and flags. Every mutation of a virtual device must pass the emulator guard. Commands must never auto-select attached physical devices.

```bash
make doctor             # toolchain checks; no changes
make bootstrap          # explicit user-approved dependency setup, no firmware
make fixtures           # deterministic synthetic pack art, dev keys only
make test-host          # JVM + Node + host script tests
make lint              # Android lint, TypeScript typecheck, repo checks
make build              # APK debug + release candidate static checks as possible
make emulator           # create/start dedicated AVD; discover compatible image
make demo               # emulator-only install/launch and import approved test pack
make test-emulator      # explicit selected AVD serial required
make test-kiosk         # disposable fresh AVD only; resets only with explicit consent
make bench-emulator     # relative trace collection, never real latency claim
make battery-model      # assumptions and sensitivity grid; no physical I/O
make hardware-plan      # PRINT planned read-only commands; no USB writes
make evidence           # summarize actual results, counts, commit, artifact paths
```

For standard Android Gradle tasks, the repo wrapper may call `./gradlew :core:test :content:test :app:testDebugUnitTest :app:assembleDebug :app:lintDebug` from android/, adjusting task names to actual selected AGP/module layout. Instrumentation via targeted ADB or Gradle connected tasks only after verifying the *only* visible target is the intended emulator, otherwise abort. The parent tools test command uses `npm ci` then `npm test` with mock as mandatory default. Use a finite test timeout and cleanup emulator-only processes; never run an unbounded benchmark.

Record APK paths, signing status, SHA-256, pack digest and app version in evidence. Example evidence record:
```json
{
  "testId": "E01",
  "commit": "actual-commit",
  "timestampUtc": "actual-time",
  "kind": "EMULATOR",
  "avd": "primer-r1-api33",
  "command": "make demo",
  "status": "NOT_RUN",
  "artifactPaths": [],
  "notes": "Populate with actual result; template is not a test pass."
}
```
Use a full status table in docs/STATUS.md (including failed and skipped tests), not just a final summary of successes. Raw logs and trace files may be large, so gitignore private output and track safe representative evidence/results. Keep personally identifying device fields out of Git.

## 8. One-device risk controls / non-goals

- Only one physical R1 may be available. Every action before connection stays host/emulator only. No implicit permission from a successful host test to flash, enable developer mode, provision device owner, erase, root, apply privileged commands, relock, install or modify real-device settings.
- Physical writes require a new explicit approval with command, target, reason, expected data loss, known recovery path, current image/hash and stop conditions. Never batch guessed flash commands. Read-only diagnostics first. If stock restore or account-mediated unlock is unavailable, pause and research, not silently pivot to an exploit.
- No stock firmware redistribution; only use authorized official/community artifacts with license/provenance verification and appropriate owner permission. Do not ship unreviewed community binaries or open root shells. 
- No unnecessary backend deployment, persistent server on R1, general agent framework, voice STT/TTS, educational personalization, OTA updater or app store in V0.1. Add deterministic stories, matching, colors and counting only after a stable book and measured power baseline. Later applications should use the same native input, content and power components; version schema deliberately, do not add generic scripting execution.
- No toy safety certification claimed; owner must verify physical suitability, supervision, charging and battery condition prior to child use. Do not alter battery, PMIC, charging, thermal limits, bootloader or hardware safety cutoff as part of optimization. Optimize sleep by reducing wakeups/radio/app work, not defeating protections.
- Production readiness requires owner content review, key custody, update and restore strategy, restricted application and firmware policy. Signing does not imply locked boot verification. If "completely locked down" conflicts with safe parent recovery, stop to agree a safe maintenance mechanism.

## 9. Paste into Codex as the first work order

> You are the primary embedded/mobile engineering agent for PrimerOS. I own one Rabbit R1 and it is not connected yet. Read this implementation plan and the repo AGENTS.md. Work in a new local Git repository you can modify. Implement and test P0–P6 in the specified dependency order, starting with the smallest native offline vertical slice. Use your full development capabilities on host code and disposable emulators, with normal sandbox protections and approval checkpoints. Do not wait for the R1 or an OpenRouter key. Default to deterministic synthetic art and the mock image provider. Create an actual native Kotlin app and signed pack CLI, not a web-only mockup. Build, run and fix tests; independently verify the deliverables where tools permit. Each milestone ends with a Git checkpoint, exact commands/results and remaining blockers in docs/STATUS.md. Never claim unexecuted tests passed. Preserve user-facing safety and minimize power-consuming features. Do not make any physical device changes or paid AI calls, deploy services, push to a remote repository, download large firmware/AOSP trees or install system-wide dependencies without appropriate approval. All ADB mutations must be explicitly guarded to a named disposable emulator; no fastboot writes. If hardware or emulator access is unavailable, complete host tests and prepare the hardware runbook, recording blocked tasks. Stop only at the prehardware acceptance gate, or at an approval/blocker that requires the owner; do not stop with a proposal if you can implement the next safe task. Return the runnable APK/demo instructions, test matrix and recovery-first R1 session checklist. On my later hardware connection, start only with approved read-only diagnostics.

For Codex on Mac, create folder, put this plan in docs/IMPLEMENTATION_PLAN.md and the companion rules in root AGENTS.md. Start local Codex in repo root using your chosen UI/CLI and the work order above. Use workspace write and on-request approval by default. If approval for Android SDK access is required, approve only necessary paths/actions. Keep the owner-controlled OpenRouter key outside Git; the first milestone requires none.

## 10. Verified supporting references

Use these to validate actual tool versions and interfaces at implementation time, not as permission to take destructive actions.

- Android [virtual device management](https://developer.android.com/studio/run/managing-avds) and [avdmanager](https://developer.android.com/tools/avdmanager); prefer AOSP image without Play Services for emulator policy tests.
- Android [Gradle plugin release notes and compatibility](https://developer.android.com/build/releases/gradle-plugin); choose matching AGP/Gradle/JDK.
- Android [dedicated device lock task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode), [dedicated device cookbook including persistent HOME](https://developer.android.com/work/dpc/dedicated-devices/cookbook), [DevicePolicyManager](https://developer.android.com/reference/android/app/admin/DevicePolicyManager).
- Android [Macrobenchmark metrics](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-metrics) and [CI benchmark guidance](https://developer.android.com/topic/performance/benchmarking/benchmarking-in-ci); emulator performance results cannot certify physical latency.
- OpenRouter [Image Generation API](https://openrouter.ai/docs/guides/overview/multimodal/image-generation), [terms/eligibility](https://openrouter.ai/terms/).
- Codex [sandboxing](https://learn.chatgpt.com/docs/sandboxing) and [approvals/security](https://learn.chatgpt.com/docs/agent-approvals-security).
- Rabbit [official developer mode and unlock instructions](https://hole.rabbit.tech/support/article/unlock-bootloader-rabbit-r1), [official restore/flash tool](https://rabbit-hmi-oss.github.io/flashing/), [firmware archive](https://github.com/rabbit-hmi-oss/firmware), [vendor kernel](https://github.com/rabbit-hmi-oss/android_kernel_rabbit_mt6765).
- Candidate [Haretic device tree](https://github.com/haretic/android_device_rabbit_r1), [Haretic installer](https://github.com/haretic/installer), [UBports R1](https://devices.ubuntu-touch.io/device/r1/). These references come from earlier feasibility research; verify exact current source revision and applicable binaries before real use.
- AOSP [build requirements](https://source.android.com/docs/setup/start/requirements), [verified boot device state](https://source.android.com/docs/security/features/verifiedboot/device-state).

**Status at handoff:** implementation plan only. No app, firmware, AVD, paid image generation, tests or hardware measurements have been produced or executed by preparing this document. Proposed architecture, acceptance metrics, resource caps and effort estimates are planning decisions subject to implementation evidence and user review. The original feasibility report remains the background research.
