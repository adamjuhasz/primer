package book

import (
	"bytes"
	"encoding/pem"
	"os"
	"path/filepath"
	"testing"
)

func read(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile("../../" + path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func TestVectors(t *testing.T) {
	key := pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: read(t, "contracts/TEST.der")})
	paths, err := filepath.Glob("../../contracts/vectors/*.primer")
	if err != nil || len(paths) < 46 {
		t.Fatal("missing vectors", err)
	}
	for _, path := range paths {
		t.Run(filepath.Base(path), func(t *testing.T) {
			data, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			book, err := Open(data, key)
			if filepath.Base(path) == "positive.primer" {
				if err != nil || book == nil {
					t.Fatal(err)
				}
			} else if err == nil || book != nil {
				t.Fatal("accepted invalid pack")
			}
		})
	}
}

func TestFrames(t *testing.T) {
	for path, count := range map[string]int{"initial": 1, "demo": 100} {
		data := read(t, "fixtures/packs/"+path+".primer")
		book, err := Open(data, []byte(testKey))
		if err != nil || book.Len() != count {
			t.Fatal(path, err)
		}
		if _, err := Open(data, nil); err == nil {
			t.Fatal("missing key")
		}
		clear(data)
		var last []byte
		for i := 0; i <= count; i++ {
			frame, err := book.Frame(i)
			if err != nil || len(frame) != 480*640*4 || bytes.Equal(frame, last) {
				t.Fatal(i, err)
			}
			for j := 3; j < len(frame); j += 4 {
				if frame[j] != 255 {
					t.Fatal("nonopaque", i, j)
				}
			}
			last = frame
		}
		for _, i := range []int{-1, count + 1} {
			if _, err := book.Frame(i); err == nil {
				t.Fatal("invalid index", i)
			}
		}
	}
}
