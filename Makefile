SHELL := /bin/bash
.PHONY: help doctor bootstrap fixtures fetch-haretic build-haretic test-haretic build-stock-lab build-os test-os demo-os test-host check-docs lint build emulator stop demo provision-kiosk test-stress test-home test-home-escape test-matrix test-emulator test-kiosk test-boots test-crashes bench-emulator bench-tear battery-model hardware-plan evidence
help:
	@echo 'Apple Silicon, JDK17, Node 24.11.1, Python 3.11+. make bootstrap APPROVE_SETUP=yes after SDK license approval.'
	@echo 'doctor | fixtures (regenerates TEST signatures) | test-host | check-docs | lint | build | battery-model | hardware-plan | evidence'
	@echo 'test-reader (offline native graphics, playback, replay, generation and PrimerLink)'
	@echo 'test-story-eval (offline story, narration, comparison and budget tests)'
	@echo 'fetch-haretic (small source inputs) | build-haretic (host components) | test-haretic (offline, no device)'
	@echo 'check-upstream (public Git refs) | compare-haretic MANIFEST=resolved.xml | compose-haretic ANDROID_TREE=... [PATCH_DIR=...]'
	@echo 'build-stock-lab (test-only stockLab, stockFault and connectedLab with eight-page story generation)'
	@echo 'build-voice-lab (opt-in supervised ARM64 speech APK, requires bash tooling/speech-model.sh first)'
	@echo 'build-os | test-os | demo-os (virtual Linux ARM64, Apple Silicon, Go 1.26, Swift, pinned local Docker Desktop kernel)'
	@echo 'emulator [HEADLESS=yes] | demo [PACK=...] | provision-kiosk | test-stress | test-home (API36 emulator-5596 or API37 emulator-5598 or emulator-5602 stockLab, first run PROVISION=yes) | test-home-escape | test-matrix | test-emulator | test-kiosk | test-boots | test-crashes | bench-emulator | bench-tear | stop'
	@echo 'All Android emulator actions require SERIAL=emulator-5570 (33), emulator-5574 (36), emulator-5578 (34 kiosk), emulator-5582 (34 faults), emulator-5584 or emulator-5586 (34 validation), emulator-5596 (36 HOME lab), emulator-5598 (37 AOSP control), emulator-5602 (37 stockLab watchdog control). One disposable AVD only.'
	@echo 'provision-kiosk requires PROVISION=yes for device owner setup. No reset command.'
doctor bootstrap fixtures fetch-haretic build-haretic test-haretic build-stock-lab build-os test-os demo-os test-host check-docs lint build emulator stop demo provision-kiosk test-stress test-home test-home-escape test-matrix test-emulator test-kiosk test-boots test-crashes bench-emulator bench-tear battery-model hardware-plan evidence:
	@bash tooling/task.sh $@

.PHONY: check-upstream compare-haretic compose-haretic test-story-eval build-voice-lab
build-voice-lab:
	@source tooling/env.sh && test -s .local/speech/vosk-model-small-en-us-0.15.zip || { echo "Run bash tooling/speech-model.sh first"; exit 1; }
	@source tooling/env.sh && android/gradlew -p android :app:assembleVoiceLab :app:assembleConnectedLab :app:lintVoiceLab :app:testConnectedLabUnitTest :app:testVoiceLabUnitTest :speech:lintRelease :speech:testReleaseUnitTest :core:test :illustrations:testReleaseUnitTest
	@source tooling/env.sh && python3 tooling/inspect_stock.py --voice
	@source tooling/env.sh && python3 -B -m unittest haretic.increments.services.test_services haretic.tests.test_button_increment haretic.tests.test_watchdog_increment haretic.tests.test_voice_increment haretic.tests.test_raw_button haretic.tests.test_hold_to_talk haretic.tests.test_gesture_policy haretic.increments.dex.test_raw haretic.increments.dex.test_hold haretic.increments.dex.test_gestures

.PHONY: test-reader
test-reader:
	@source tooling/env.sh && android/gradlew -p tooling/reader_host --offline test
	@source tooling/env.sh && android/gradlew -p android --offline :app:testConnectedLabUnitTest :app:testConnectedOsUnitTest
	@source tooling/env.sh && python3 -B -m unittest haretic.tests.test_raw_button haretic.tests.test_hold_to_talk haretic.tests.test_gesture_policy haretic.tests.test_watchdog_increment
	@python3 -B -m unittest discover -s tooling/emulator -p test_connected_exit.py

test-story-eval:
	@python3 -B -m unittest discover -s tooling/story_eval

check-upstream:
	@python3 haretic/check_upstream.py
compare-haretic:
	@python3 haretic/manifest_lock.py "$${MANIFEST:?Set MANIFEST to a repo manifest -r export}"
compose-haretic:
	@python3 haretic/compose.py "$${ANDROID_TREE:?Set ANDROID_TREE to a source checkout}" $${PATCH_DIR:+--output "$$PATCH_DIR"}
