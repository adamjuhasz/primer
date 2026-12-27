//go:build !fault

package main

import (
	"primer.local/minimal/input"
	"time"
)

func timestamp(origin time.Time, _ int64) int64 { return time.Since(origin).Milliseconds() }
func inject(_ *system, _ input.Event) bool      { return false }
