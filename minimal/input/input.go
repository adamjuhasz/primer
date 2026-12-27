// Package input reduces a serialized, initially idle virtual evdev stream.
package input

type Event struct {
	Type, Code uint16
	Value      int32
	Millis     int64
}

const (
	syn      = 0
	key      = 1
	rel      = 2
	abs      = 3
	dropped  = 3
	up       = 103
	down     = 108
	left     = 105
	right    = 106
	power    = 116
	click    = 272
	touch    = 330
	wheel    = 8
	slot     = 47
	mtX      = 53
	mtY      = 54
	tracking = 57
)

type Reader struct {
	count, page            int
	asleep, lost           bool
	shutdown, holdingPower bool
	powerStart, powerLast  int64
	held                   [1024]uint64
	keys                   int
	slot                   int32
	contacts               uint64
	gesture                bool
	canceled               bool
	start                  int64
	axes                   [6]axis
	lastMove               int64
	moved                  bool
}

type axis struct {
	seen           bool
	origin, offset int64
}

func New(pageCount int) *Reader {
	if pageCount < 0 {
		pageCount = 0
	}
	return &Reader{count: pageCount}
}

func (r *Reader) Page() int    { return r.page }
func (r *Reader) Asleep() bool { return r.asleep }

// ShutdownRequested stays true once a clean long press has been released.
func (r *Reader) ShutdownRequested() bool { return r.shutdown }

func (r *Reader) down(code uint16) bool {
	return r.held[code/64]&(1<<(code%64)) != 0
}

func (r *Reader) move(direction int, t int64) bool {
	if r.asleep || direction == 0 || direction < 0 && r.page == 0 || direction > 0 && r.page == r.count {
		return false
	}
	if r.moved && (t < r.lastMove || uint64(t)-uint64(r.lastMove) < 100) {
		return false
	}
	r.lastMove, r.moved = t, true
	if direction > 0 {
		r.page++
	} else {
		r.page--
	}
	return true
}

func (r *Reader) begin(t int64) {
	r.gesture = true
	r.start = t
	r.canceled = r.asleep
}

func (r *Reader) finish(t int64) bool {
	if !r.gesture || r.contacts != 0 || r.down(touch) || r.down(click) {
		return false
	}
	r.gesture = false
	r.axes = [6]axis{}
	return !r.canceled && t >= r.start && uint64(t)-uint64(r.start) <= 500 && r.move(1, t)
}

func (r *Reader) contact(e Event) bool {
	if e.Value < -1 {
		r.lost = true
		return false
	}
	bit := uint64(1) << r.slot
	if e.Value == -1 {
		if r.contacts&bit == 0 {
			r.canceled = true
		}
		r.contacts &^= bit
		return r.finish(e.Millis)
	}
	if !r.gesture {
		r.begin(e.Millis)
	}
	if r.contacts != 0 || r.down(click) || r.keys > 1 || (r.keys == 1 && !r.down(touch)) {
		r.canceled = true
	}
	r.contacts |= bit
	return false
}

func (r *Reader) motion(e Event) {
	if !r.gesture && e.Type != abs {
		return
	}
	var index uint16
	switch {
	case e.Type == rel && e.Code <= 1:
		index = e.Code
	case e.Type == abs && e.Code <= 1:
		index = e.Code + 2
	case e.Type == abs && (e.Code == mtX || e.Code == mtY):
		index = e.Code - mtX + 4
	default:
		return
	}
	a := &r.axes[index]
	value := int64(e.Value)
	if e.Type == rel {
		a.offset += value
	} else {
		if !r.gesture {
			a.seen = false
		}
		if !a.seen {
			a.origin, a.seen = value, true
		}
		a.offset = value - a.origin
	}
	if a.offset > 12 || a.offset < -12 {
		r.canceled = true
	}
}

// Handle reports visible changes only. A dropped stream requires a fresh
// reader and a verified idle source before accepting any further input.
func (r *Reader) Handle(e Event) bool {
	if r.lost || r.shutdown {
		return false
	}
	if r.holdingPower {
		r.checkPowerHold(e)
	}
	switch e.Type {
	case syn:
		if !r.gesture {
			r.axes = [6]axis{}
		}
		if e.Code == dropped {
			r.lost = true
		}
		if e.Code == 2 {
			r.canceled = true
		}
	case abs:
		switch e.Code {
		case slot:
			r.slot = e.Value
			if r.slot < 0 || r.slot >= 64 {
				r.lost = true
			}
		case tracking:
			return r.contact(e)
		default:
			r.motion(e)
		}
	case rel:
		if e.Code == wheel {
			if r.keys != 0 || r.gesture {
				r.canceled = true
				return false
			}
			return r.move(int(e.Value), e.Millis)
		}
		r.motion(e)
	case key:
		return r.button(e)
	}
	return false
}

// Only ordinary report boundaries may intervene between power down and up.
func (r *Reader) checkPowerHold(e Event) {
	if e.Millis < r.powerLast {
		r.holdingPower = false
		return
	}
	r.powerLast = e.Millis
	if e.Type == syn && e.Code == 0 && e.Value == 0 {
		return
	}
	r.holdingPower = false
	if e.Type == key && e.Code == power && e.Value == 0 && r.keys == 1 && r.down(power) &&
		uint64(e.Millis)-uint64(r.powerStart) >= 2000 {
		r.shutdown = true
	}
}

func (r *Reader) button(e Event) bool {
	code := e.Code
	pressed := r.down(code)
	if e.Value == 0 {
		if !pressed {
			return false
		}
		r.held[code/64] &^= 1 << (code % 64)
		r.keys--
		return r.finish(e.Millis)
	}
	if e.Value != 1 || pressed {
		if e.Value != 2 && r.gesture {
			r.canceled = true
		}
		return false
	}
	r.held[code/64] |= 1 << (code % 64)
	r.keys++
	if code == touch || code == click {
		if !r.gesture {
			r.begin(e.Millis)
		}
		if r.keys > 1 || code == click && r.contacts != 0 {
			r.canceled = true
		}
		return false
	}
	if r.gesture {
		r.canceled = true
	}
	if r.keys > 1 || r.gesture {
		return false
	}
	switch code {
	case power:
		r.holdingPower = true
		r.powerStart, r.powerLast = e.Millis, e.Millis
		r.asleep = !r.asleep
		return true
	case left, up:
		return r.move(-1, e.Millis)
	case right, down:
		return r.move(1, e.Millis)
	}
	return false
}
