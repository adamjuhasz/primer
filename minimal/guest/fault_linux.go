//go:build fault

package main

import (
	"primer.local/minimal/input"
	"syscall"
	"time"
)

// Test-only synthetic clock and process fault injection. Never in the demo ISO.
func timestamp(_ time.Time, millis int64) int64 { return millis }
func inject(s *system, e input.Event) bool {
	if e.Type != 0xfffe || s.w == nil {
		return false
	}
	switch e.Code {
	case 1:
		s.w.cmd.Process.Kill()
	case 2:
		s.w.cmd.Process.Signal(syscall.SIGSTOP)
	default:
		return false
	}
	return true
}
