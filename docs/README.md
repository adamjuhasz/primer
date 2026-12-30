# Primer documentation

Start with the [project overview and Mac setup](../README.md). The [hardware handoff](HARDWARE_SESSION.md) identifies the installed firmware and APK. [Status](STATUS.md) lists what has been tested and what remains open.

## Read together

- [For children](KIDS.md) · [For parents](PARENTS.md) · [Printable family guide](../output/pdf/primer-family-guide.pdf)
- [Controls, sleep and launcher exit](R1_CONTROLS.md) · [Speaking to the storyteller](PUSH_TO_TALK.md) · [Configure V4 gestures](../tooling/device/GESTURE_POLICY.md) · [Check the V3 layout](../tooling/device/BUTTON_LAYOUT.md)
- [Stories, autoplay, storage and charges](R1_BOOK.md) · [New openings](SEED_STORIES.md)

## Develop and test

- [Implementation and test plan](IMPLEMENTATION_PLAN.md) · [Decisions](DECISIONS.md) · [Trust boundaries](THREAT_MODEL.md) · [Repository instructions](../AGENTS.md)
- [Button events](BUTTON_GESTURES.md) · [Local speech tests](../tooling/speech/README.md) · [Page animation](PAGE_TURN.md) · [Primer Story font](../tooling/lettering/README.md)
- [Reader integration tests and local replay](../tooling/reader_host/README.md) · [OS compatibility](BUTTON_GESTURES.md#compatibility)
- [Offline TEST book format](PACK_FORMAT.md) · [Verification, import and recovery](IMPORT.md)
- [Replay, latency and power](BENCHMARK_PROTOCOL.md) · [Swirl measurements](../bench/power/SWIRL.md) · [Covered-camera measurements](../bench/power/COVERED_LIGHT.md)

## Install and service

- [Supervised reader and Mac Wi-Fi setup](CONNECTED_OS.md) · [Installation checks and known boot failure](INSTALL_VALIDATION.md) · [Recovery limits](RECOVERY.md)
- [Haretic overview](../haretic/README.md) · [Incremental system packages](../haretic/increments/README.md) · [Stage 5 build](../haretic/increments/voice/STAGE5.md) · [Forward return](../haretic/increments/voice/RETURN.md)
- [Compare upstream changes](../haretic/UPSTREAM.md) · [Framework patches](../haretic/framework/README.md) · [Services build](../haretic/increments/services/README.md) · [Compiler cache](../haretic/increments/services/CACHE.md)
- [Power key](../haretic/increments/button/README.md) · [Voice relay](../haretic/increments/voice/README.md) · [Watchdog](../haretic/increments/watchdog/README.md) · [Boot artwork](../haretic/increments/artwork/README.md)
- [DEX comparisons](../haretic/increments/dex/README.md) · [EROFS checks](../haretic/increments/erofs/README.md)
