package input

import (
	"math/rand"
	"testing"
)

func TestStreams(t *testing.T) {
	cases := []struct {
		name     string
		sequence []Event
		page     int
		asleep   bool
	}{
		{"click", []Event{{key, click, 1, 0}, {key, click, 0, 20}}, 1, false},
		{"touch", []Event{{abs, 0, 40, 0}, {key, touch, 1, 0}, {abs, 0, 52, 20}, {key, touch, 0, 500}}, 1, false},
		{"swipe", []Event{{abs, 0, 40, 0}, {key, touch, 1, 0}, {abs, 0, 53, 10}, {abs, 0, 40, 20}, {key, touch, 0, 30}}, 0, false},
		{"drag", []Event{{key, click, 1, 0}, {rel, 1, -14, 3}, {key, click, 0, 5}}, 0, false},
		{"hold", []Event{{key, touch, 1, 0}, {key, touch, 0, 501}}, 0, false},
		{"cancel", []Event{{key, touch, 1, 0}, {syn, 2, 0, 1}, {key, touch, 0, 2}}, 0, false},
		{"combined", []Event{{key, touch, 1, 0}, {abs, tracking, 5, 1}, {abs, mtX, 30, 2}, {key, touch, 0, 3}, {abs, tracking, -1, 4}}, 1, false},
		{"multi", []Event{{abs, tracking, 5, 0}, {abs, slot, 1, 1}, {abs, tracking, 9, 2}, {abs, tracking, -1, 3}, {abs, slot, 0, 4}, {abs, tracking, -1, 5}}, 0, false},
		{"repeat", []Event{{key, right, 1, 0}, {key, right, 2, 100}, {key, right, 1, 200}, {key, right, 0, 201}}, 1, false},
		{"shortcut", []Event{{key, 29, 1, 0}, {key, right, 1, 1}, {key, 29, 0, 2}, {key, right, 0, 3}}, 0, false},
		{"finite", []Event{{rel, wheel, -1, 0}, {rel, wheel, 1, 1}, {rel, wheel, 1, 100}, {rel, wheel, 1, 101}, {rel, wheel, 1, 201}, {key, left, 1, 301}}, 1, false},
		{"sleep", []Event{{key, power, 1, 0}, {key, power, 2, 1}, {rel, wheel, 1, 2}}, 0, true},
		{"wake", []Event{{key, power, 1, 0}, {key, power, 0, 1}, {key, power, 1, 2}, {key, power, 0, 3}, {key, right, 1, 4}}, 1, false},
		{"drop", []Event{{key, click, 1, 0}, {syn, dropped, 0, 1}, {syn, 0, 0, 2}, {key, click, 0, 3}, {key, power, 1, 4}}, 0, false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			r := New(2)
			for _, e := range tc.sequence {
				check(t, r, e)
			}
			if r.Page() != tc.page || r.Asleep() != tc.asleep {
				t.Fatalf("page %d asleep %v", r.Page(), r.Asleep())
			}
		})
	}
}

func check(t *testing.T, r *Reader, e Event) {
	t.Helper()
	page, asleep := r.Page(), r.Asleep()
	changed := r.Handle(e)
	if changed != (page != r.Page() || asleep != r.Asleep()) || r.Page() < 0 || r.Page() > r.count || r.Page()-page > 1 || page-r.Page() > 1 || asleep && page != r.Page() {
		t.Fatalf("invalid change for %+v", e)
	}
}

func TestSeeded(t *testing.T) {
	rng := rand.New(rand.NewSource(481))
	codes := []uint16{left, right, up, down, power, click, touch, 29, 56, 65535}
	for _, count := range []int{-1, 0, 1, 100} {
		r := New(count)
		for i := 0; i < 10000; i++ {
			now := int64(i * 25)
			code := codes[rng.Intn(len(codes))]
			switch rng.Intn(4) {
			case 0:
				check(t, r, Event{rel, wheel, int32(rng.Intn(3) - 1), now})
			case 1:
				check(t, r, Event{abs, tracking, 1, now})
				check(t, r, Event{abs, mtX, int32(rng.Intn(480)), now})
				check(t, r, Event{abs, tracking, -1, now + 10})
			default:
				check(t, r, Event{key, code, 1, now})
				check(t, r, Event{key, code, 2, now + 1})
				check(t, r, Event{key, code, 0, now + 2})
			}
		}
	}
}

func TestPowerShutdown(t *testing.T) {
	for _, duration := range []int64{1999, 2000, 2001} {
		r := New(3)
		if !r.Handle(Event{key, power, 1, 10}) || !r.Asleep() || r.ShutdownRequested() {
			t.Fatal("power down must toggle sleep only")
		}
		check(t, r, Event{syn, 0, 0, 1000})
		if r.ShutdownRequested() {
			t.Fatal("shutdown before release")
		}
		check(t, r, Event{key, power, 0, 10 + duration})
		if r.ShutdownRequested() != (duration >= 2000) {
			t.Fatalf("duration %d", duration)
		}
		check(t, r, Event{key, power, 1, 3000})
		check(t, r, Event{syn, dropped, 0, 3001})
		if r.ShutdownRequested() != (duration >= 2000) || r.Asleep() != (duration >= 2000) {
			t.Fatal("shutdown should be terminal")
		}
	}
}

func TestPowerCancellation(t *testing.T) {
	for _, interruption := range []Event{
		{syn, dropped, 0, 100}, {syn, 2, 0, 100}, {syn, 0, 1, 100}, {syn, 0, 0, 9},
		{key, power, 1, 100}, {key, power, 2, 100}, {key, power, -1, 100},
		{key, 29, 1, 100}, {key, click, 1, 100}, {key, touch, 1, 100}, {key, right, 1, 100},
		{abs, tracking, 4, 100}, {abs, slot, 64, 100}, {rel, wheel, 1, 100}, {rel, 0, 1, 100},
	} {
		r := New(3)
		check(t, r, Event{key, power, 1, 10})
		check(t, r, interruption)
		check(t, r, Event{key, power, 0, 2010})
		if r.ShutdownRequested() {
			t.Fatalf("shutdown after %+v", interruption)
		}
	}
	r := New(3)
	for _, e := range []Event{{key, power, 0, 2000}, {key, 29, 1, 2010}, {key, power, 1, 2020}, {key, 29, 0, 2030}, {key, power, 0, 5000}} {
		check(t, r, e)
	}
	if r.ShutdownRequested() || r.Asleep() {
		t.Fatal("orphan release or chord accepted")
	}
	check(t, r, Event{key, power, 1, 5010})
	check(t, r, Event{key, power, 0, 7010})
	if !r.ShutdownRequested() {
		t.Fatal("clean subsequent hold rejected")
	}
}
