"""Offline replay of one successful, uninterrupted ten-page reader run.

At t=0 playback of the already available opening and background generation begin.
Media deadlines stay fixed, independent of taps. Assume animations enabled, no
focus loss, instant first frame, decode, publication and player startup. Device
timeouts, failures and retries are outside this projection.
"""
from decimal import Decimal, InvalidOperation
from math import isfinite

# Android reader timings, in seconds. TurnSwirl.firstFrame includes the return
# in MIN_MS. PageView.show omits the return if it would miss cloudDeadline.
MIN_SWIRL = Decimal("2")
RETURN = Decimal("0.560")
CLOUD_LIMIT = Decimal("24.5")
COOLDOWN = Decimal("2")  # BookActivity.advance starts this at the accepted tap.
ZERO = Decimal(0)


def _number(value, field):
    # Preserve decimal deadlines from CSV and avoid binary rounding at 1.440 s.
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"Invalid {field}") from None
    if not result.is_finite() or not isfinite(result) or result < 0:
        raise ValueError(f"Invalid {field}")
    return result


def replay(rows, opening_s=4.048938):
    """Return a JSON-compatible summary plus one timing record per turn.

    The opening duration may be zero. Pages 1..10 require positive clip durations.
    Absolute times (ready_s, tap_s, narration_s, finish_s) use the opening start
    as origin. Each extra_s is the delay beyond that tap's normal two seconds.
    head_start_s advances the entire generation trace relative to the opening
    just enough to avoid every delay, measured against a stall-free read.
    """
    opening = _number(opening_s, "opening_s")
    pages = {}
    models = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected page records")
        if "model" in row:
            models.add(str(row["model"]))
        page = _number(row.get("page"), "page")
        if not 1 <= page <= 10 or page != int(page) or page in pages:
            raise ValueError("Invalid or duplicate page")
        duration = _number(row.get("duration_s"), "duration_s")
        if not duration:
            raise ValueError("Empty narration")
        pages[int(page)] = (_number(row.get("draw_end_s"), "draw_end_s"),
                            _number(row.get("voice_end_s"), "voice_end_s"), duration)
    if len(pages) != 10 or len(models) > 1:
        raise ValueError("Expected ten pages from one model")

    ready = head_start = total = longest = ZERO
    tap = ideal_tap = opening
    turns = []
    waits = 0
    for page in range(1, 11):
        draw, voice, duration = pages[page]
        ready = max(ready, draw, voice)  # Publish only the complete prefix.
        handoff = max(ready, tap + MIN_SWIRL - RETURN)
        narration = handoff + RETURN if handoff + RETURN <= tap + CLOUD_LIMIT else handoff
        finish = narration + duration
        extra = narration - tap - MIN_SWIRL
        waits += int(extra > 0)
        total += extra
        longest = max(longest, extra)
        turns.append(dict(page=page, ready_s=float(ready), tap_s=float(tap),
                          narration_s=float(narration), finish_s=float(finish), extra_s=float(extra)))

        # PageNarration holds taps through playback. COOLDOWN overlaps playback
        # and swirl. Do not add a fresh cooldown after the voice stops.
        tap = max(tap + COOLDOWN, finish)
        head_start = max(head_start, ready - (ideal_tap + MIN_SWIRL - RETURN))
        ideal_tap += max(COOLDOWN, MIN_SWIRL + duration)

    return dict(waits=waits, total_extra_s=float(total), max_extra_s=float(longest),
                finish_s=turns[-1]["finish_s"], head_start_s=float(head_start), turns=turns)
