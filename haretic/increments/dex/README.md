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

## Triage only

Run the strict comparison first. Compare release builds with the same R8
version, flags, classpath, input order and keep rules. A pristine repeat
build helps distinguish reproducibility issues. Keep the R8 mapping and
configuration from each build if emitted. Avoid changing optimizer rules or
adding guards to hide compiler differences.

```sh
source tooling/env.sh
python3 -m unittest haretic.increments.dex.test_diagnose -v
python3 haretic/increments/dex/diagnose.py "$BEFORE" "$AFTER" \
  --owner 'Lcom/android/server/policy/PhoneWindowManager;' \
  > .local/increments/symbols.json
```

A successful exit only indicates report generation. Start with new external
references. Verify their availability on the stock runtime. These are symbol
pool differences for owners outside the JAR, including metadata, with no
resolution of inherited members, reflection or dynamic loading. Then check
visible_changes for symbols declared public or protected in a public or
protected owner on either side. definitions lists all declaration changes,
including package and private symbols, with decimal DEX access flags and,
for classes, the superclass and interfaces. Check constants and annotations
in the strict comparison.

Repeat --owner for other changed classes. lambda_hints requires an unambiguous
one-to-one match within the same class, synthetic flags, identical prototype
and exact disassembled body ignoring debug directives. Only the declaration
name may differ. Review every caller and any corresponding generated class
or R8 dispatch branch manually. Swapped call sites, captured fields, dispatch
IDs or referenced names may change behavior. Never globally suppress numeric
suffixes or synthetic classes. No hints affect the comparison result.

## Optional voice increment

Use this additional comparison only for the delta from the pinned stage 3
watchdog JAR. Earlier comparison findings remain in force. Supply the actual
framework APK used for the new compilation. Preserve the source and build
provenance and the services marker checks independently.

```sh
source tooling/env.sh
python3 -m unittest haretic.increments.dex.test_voice -v
python3 haretic/increments/dex/voice.py "$VOICE/services.jar" \
  --framework "$VOICE_FRAMEWORK_RES_APK" > .local/increments/voice-delta.json
```

Both REVIEW and BLOCKED exit 1. Invalid inputs or tool errors can leave no
report. Check the JSON status before interpreting a result. The comparator
expects a newly added PhoneWindowManager$PrimerSide with methods, changed
input, focus and sleep hooks, an unchanged trackPrimerPowerHold body,
unchanged framework ID mappings and JAR resources, and no delta outside the
PhoneWindowManager family. Compiler drift, even in synthetic classes, needs
individual review. Inspect the new class with Inventory.java using
`'-Dinspect=Lcom/android/server/policy/PhoneWindowManager$PrimerSide;'`.
Check its callers, helper methods, gesture timings, shutdown callbacks and
new external references separately. A REVIEW report cannot establish runtime
safety or authorize deployment.

## Stage 5 raw button comparison

From the repository root, supply the [fifth build](../services/README.md#optional-fifth-comparison-for-raw-side-presses)
and its actual framework resource APK. The default predecessor is the pinned
voice JAR in `.local/increments/host-run/voice/`. Use `--voice` for another
copy of that exact JAR.

```sh
source tooling/env.sh
python3 -B -m unittest haretic.increments.dex.test_raw haretic.increments.services.test_services haretic.tests.test_raw_button -v
python3 -B haretic/increments/dex/raw.py "$RAW_JAR" --framework "$RAW_FRAMEWORK" > "$RAW_REPORT"
```

Like the voice comparison, the report command exits 1 even for REVIEW. Inspect
the JSON status and every changed method. BLOCKED includes changes outside
PhoneWindowManager and its nested classes, missing relay or shutdown replacement,
changes to the existing focus or sleep hooks, and JAR or framework resource
drift. A missing or incomplete report is a failed comparison. Neither outcome
certifies safety on hardware.

The first stage 5 comparison reported a changed focus hook. R8 moved its callback from `ExternalSyntheticLambda13` to `ExternalSyntheticLambda14` in 1700. In 1750 it moved to `ExternalSyntheticLambda15`. The Java compiler also renumbered `lambda$onDefaultDisplayFocusChangedLw$9` to `$10`, changing the name of the R8 bridge.

When the focus hook changes, the comparison follows the generated Runnable, its bridge and the focus lambda to the wheel handler. It requires a unique call and definition at each step and exact disassembly after substituting only the generated class and method names. The original record hashes remain in `changes`, and `focus_rename` lists both class names. A different instruction, ambiguous method, changed descriptor, different wheel target or changed sleep hook still blocks the comparison. Review the rest of the policy separately.

## Stage 6 configurable button comparison

Compare the [stage 6 build](../voice/STAGE6.md) against the pinned 1750 JAR.
Supply the matching stage 6 framework APK and inspect the report even when
the command exits 1 with REVIEW.

```sh
source tooling/env.sh
python3 -B -m unittest haretic.increments.dex.test_hold haretic.tests.test_hold_to_talk -v
python3 -B haretic/increments/dex/hold.py "$HOLD_JAR" --framework "$HOLD_FRAMEWORK" > "$HOLD_REPORT"
```

Check the V2 to V3 action change, layout observer, system claim and preserved
focus and sleep paths. Review any encoding-only difference against the pinned
build. A BLOCKED or incomplete report stops the comparison.
