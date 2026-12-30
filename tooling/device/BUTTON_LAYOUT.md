# R1 side-button layout

Running PrimerLink V4 on stage 7? Use the [gesture policy tool](GESTURE_POLICY.md). The V3 layout setting is independent and only takes effect on V3 firmware.

Use this host tool with the supervised R1 running configurable PrimerLink V3 firmware and its matching voiceLab reader. Wait for the story to settle and release the side button. Keep the book awake, focused and locked. The tool also requires the firmware policy field `mPrimerSideButtonLayout` to match the stored preset or default before any operation.

From the repository root, set `SERIAL` to the verified unit serial, `TRANSPORT` to its current USB transport ID and `VBMETA` to the independently verified boot metadata digest for the configurable firmware. The transport ID changes between sessions. The tool checks the unit, boot, owner, user, lock, focus and live reader registration before writing.

```sh
python3 -IB tooling/device/button_layout.py --serial "$SERIAL" --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" show
```

Choose one action. The default `hold_to_talk` uses the first hold for speech. The `click_hold_to_talk` preset uses a click followed by a hold. Reset deletes the global setting and restores the default.

```sh
python3 -IB tooling/device/button_layout.py --serial "$SERIAL" --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" set hold_to_talk
python3 -IB tooling/device/button_layout.py --serial "$SERIAL" --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" set click_hold_to_talk
python3 -IB tooling/device/button_layout.py --serial "$SERIAL" --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" reset
```

A regular JSON file up to 256 bytes can supply the preset. Its only field is `layout`, for example `{"layout":"hold_to_talk"}`.

```sh
python3 -IB tooling/device/button_layout.py --serial "$SERIAL" --transport "$TRANSPORT" --vbmeta-sha256 "$VBMETA" set --config layout.json
```

The tool prints the previous layout and how to restore it before writing. It verifies the stored value afterward and checks the firmware observer up to ten times, 200 ms apart. If the write is uncertain, verify the target again and run `show` before deciding whether to restore the previous value. Readback confirms storage and the active policy. Check physical gestures separately.
