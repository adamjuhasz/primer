# Primer on the R1

Primer is one native Android app, `org.primer.book`. A child turns pages by tapping or using the wheel. Reading a finished book is offline. No prompts, network activity, credentials or editor controls are needed to read. The supervised build still contains the signed TEST book and requires adult supervision.

## Make a book

An adult opens the editor while the R1 is awake, unlocked and running Primer in device-owner LOCKED mode. This development unit has no screen credential. The access control is a trusted USB debugging session, with no gesture or launcher entry for children. An operator must verify the current physical transport, owner, package and kiosk state first. This is the entire host interaction for an editing session.

```sh
adb -t <verified-transport-id> shell am start -W -a org.primer.book.ILLUSTRATE -n org.primer.book/org.primer.illustrations.AdultActivity
```

All remaining steps happen in Primer on the R1.

1. **Pip and the Pocket Moon** has six fixed scenes. Choose **Draw local draft • free** for offline art. For online art, use **Check storage and price • free** first. That probes Android Keystore with random bytes and requests public catalog data from OpenRouter without a key.
2. For paid generation, enter a dedicated, revocable, low-limit OpenRouter key in **Add OpenRouter key**. Use only the 64 lowercase hexadecimal characters after the displayed prefix. The built-in keypad avoids an external keyboard and clipboard. Never put the secret in shell arguments, a build file, a repository, an asset, a screenshot or chat.
3. Request a quote, read the fixed prompt and approve one paid request if desired. The current implementation accepts only Recraft V4 with one fixed provider, data collection denied and no provider fallback. Price is an estimate. The quote expires after one minute and is checked again before sending. Quotes above USD 0.10 per image are refused. The local ledger limits attempts to 100. Set an actual spending limit at OpenRouter. The ledger is local and can be lost.
4. Inspect the final crop and story for each page. Reject errors, brands or unsafe content. **Approve this page** publishes only the specific preview reviewed. Rejecting a new draft preserves the previously approved version. If a charge is uncertain, check provider activity before clearing the pending record. Never retry blindly.
5. Tap **Return to book**. Only when all six approved, matching, decodable pages exist does this edition replace the test book in the reader. A new edition starts at page one. The reader displays pictures without captions. The adult editor shows the verses. Drafts persist across sessions but are never read as approved pages. The editor closes on pause or after 90 seconds without input. Normal screen sleep can close it sooner.

## Trust and storage

Only the connectedLab build includes the editor and INTERNET. The OS grants that permission to the entire package. The editor has a signature/privileged DUMP gate and checks the explicit action, enrollment, interactive unlocked state and lock task. DUMP is also held by some privileged system apps. This setup assumes a trusted host, supervised device and trusted system software. It does not authenticate the adult after launch. Never hand over an open editing session.

The [Android Keystore](https://developer.android.com/privacy-and-security/keystore) holds the AES-256 key. Primer stores a fresh IV and authenticated AES-GCM ciphertext in private no-backup storage. Hardware backing has not been established. The bearer credential exists in memory during a paid request. Compromised firmware or app code can misuse it. **Forget key** removes the local alias and ciphertext. Also revoke the key at [OpenRouter](https://openrouter.ai/settings/keys). See its [authentication guide](https://openrouter.ai/docs/api_reference/authentication) and [terms for adult use](https://openrouter.ai/terms).

Page storage has six approved and six draft slots, each limited to a 512 KiB JPEG plus digest. Atomic file replacement and digests bind each page to the story and scene. These checks detect corruption and stale review. They do not protect against malicious code running with the app UID. Only fixed scene descriptions are sent. No personal data, camera, microphone, telemetry, free-form prompt, web view, remote image URL or server-side key broker is used.

## Developer checks

Run `make test-host lint build-stock-lab`. The installable supervised artifact is `android/app/build/outputs/apk/connectedLab/app-connectedLab.apk`. It is non-debuggable, signed with a development certificate and TEST_ONLY. Do not deploy the separate fault-injection build for reading. The old desktop review app and export pipeline have been removed. `tooling/fixtures` only constructs synthetic test inputs. See [hardware observations](HARDWARE_SESSION.md) for the network policy that can survive an update from the offline APK.
