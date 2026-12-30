# Configure the R1 side button on PrimerLink V4

Use [gesture_policy.py](gesture_policy.py) on a Mac with the supervised stage 7 R1 and a V4 reader. For stage 6, use the [V3 layout tool](BUTTON_LAYOUT.md). V4 ignores the V3 setting and leaves it intact, including on reset.

Release the side button and wait for the current sequence to finish. Keep the book awake, locked and focused. Verify the unit's serial, its current USB transport ID and the boot metadata digest for the exact firmware using the [hardware handoff](../../docs/HARDWARE_SESSION.md). From the checkout root, supply those values in `SERIAL`, `TRANSPORT` and `VBMETA`. Refresh the transport ID after reconnecting.

```sh
primer_gesture_policy() {
  python3 -IB tooling/device/gesture_policy.py --serial "$SERIAL" \
    --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" "$@"
}
primer_gesture_policy show
```

`show` prints the effective policy as JSON. Save that output to a new private file if you plan to restore the same values later. The tool also reports the prior stored policy before writing. If the setting was absent, use `reset` to restore that state.

## Choose a mapping

Use one command at a time. Each preset changes only the speech and shutdown holds. Other timing and click settings stay in place.

| Command | Speech | Shutdown in the awake locked book |
| --- | --- | --- |
| `primer_gesture_policy set hold_to_talk` | Hold | Click once, then hold |
| `primer_gesture_policy set click_hold_to_talk` | Click once, then hold | Hold |
| `primer_gesture_policy reset` | Hold | Click once, then hold for ten seconds |

`reset` deletes the entire V4 setting and restores every default. When the first press starts asleep or in a known other app, a direct hold can still shut down the system. The `shutdownMs` value applies to that fallback too. A brief wake press and release should precede a reader gesture.

## Change individual fields

Use a regular JSON file of at most 4,096 bytes. Specify one or more fields from the [V4 contract](../../contracts/primerlink-v4.json) once each, using integer values. The tool merges this object with the verified current policy, checks the complete result and writes a single setting. To allow 500 ms between clicks and map a double-click to sleep with the default hold mapping, save this as `gestures.json`.

```json
{"gapMs": 500, "sleepClicks": 2}
```

```sh
primer_gesture_policy set --config gestures.json
primer_gesture_policy show
```

- `speechPress` and `powerPress` must differ. Use 1 for a direct hold, 2 for one click then a hold, or 3 for two clicks then a hold.
- `sleepClicks` requests sleep. `consumeClicks` cancels the reader gesture without requesting sleep. Zero disables a mapping. Enable at most one of these two actions because a system claim ends the sequence. An enabled count must be at least the larger hold number, so a system claim cannot cut off a configured hold. To switch from sleep to consuming double-clicks, set both fields in one file using `{"sleepClicks":0,"consumeClicks":2}`.
- `clickMs` limits the press duration for a click. `gapMs` limits the interval from release to the next press. The default for each is 350 ms. The contract lists all timing limits and defaults. Keep the timing fields at their defaults unless testing a reviewed change.

## Verify the change

The tool checks the single authenticated USB R1, boot, user, device owner, locked foreground reader and its live V4 receiver. It compares the global setting `primer_side_button_policy` with `mPrimerSideButtonPolicy` in Android's window policy dump. Both must agree before a write. An absent row requires the default policy.

After a write the tool checks the device and reader again, checks the stored value and waits for the observer for up to ten reads spaced 200 ms apart. It never retries a write. If confirmation fails, check the target again and run `show` before making any further change. If the stored and effective values disagree, stop and investigate. Readback establishes the active configuration. Physical gestures still need a separate supervised check.
