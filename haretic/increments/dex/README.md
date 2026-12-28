# HOST comparison of Haretic services

Run from the repository root with the local JDK 17, SDK command-line tools
(baksmali 3.0.3 via apkanalyzer) and SDK build-tools 35.0.0. Use only
trusted, immutable local build outputs. Keep reports private.

```sh
source tooling/env.sh
python3 -m unittest haretic.increments.dex.test_compare -v
python3 haretic/increments/dex/compare.py "$BASELINE/services.jar" \
  --button "$BUTTON/services.jar" --watchdog "$WATCHDOG/services.jar" \
  --framework "$STOCK/framework-res.apk" "$BUILD/framework-res.apk" \
  > .local/increments/comparison.json
```

Omit later stages when unavailable. The fixed first input is the SHA-256
pinned .local/increments/reference-services.jar from the archived release.
Compare each subsequent JAR with its immediate predecessor. Supply the
pinned .local/increments/reference-framework-res.apk from that stock release and the APK corresponding to the
actual compilation inputs. Record provenance separately. If different
builds used different framework APKs, rerun for each pair.

- MATCH (exit 0) requires identical DEX payloads, other JAR entry contents
  and framework ID mappings. ZIP packaging may differ.
- BLOCKED (nonzero) includes missing framework evidence, resource drift,
  baseline class or method differences, changes outside expected class
  families, or missing expected class changes. Invalid inputs and tool errors
  also exit nonzero and may leave no report.
- REVIEW (nonzero) means changed DEX bytes, even for expected changes.
  Review all changed methods, synthetic classes and declarations against
  source. No automatic deployment decision follows from this tool.

Each changes entry holds old and new hashes or null for absence. Class keys
include fields, inheritance, annotations and method declarations. Method keys
with `->` cover the entire disassembled method including literal operands,
references, exception handling and register choices. Symbolic disassembly
omits debug directives and resolves pool indexes. Differences can reflect
compiler choices. To inspect an individual class, run this on both inputs
and diff the resulting text.

```sh
java -Xmx768m '-Dinspect=Lcom/android/server/policy/PhoneWindowManager;' \
  -cp "$ANDROID_HOME/cmdline-tools/latest/lib/apkanalyzer-classpath.jar" \
  haretic/increments/dex/Inventory.java "$JAR" classes.dex classes2.dex classes3.dex
```

The framework comparison checks every AAPT2 resource ID, name and reported
visibility, including private IDs that Java may inline. It does not check
resource values, overlays, generated styleable arrays, framework method
availability, ART profiles, boot classpath, preoptimization or runtime
behavior. Confirm those independently. Self-comparisons test the tool only.
