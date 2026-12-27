// Save the test guest's raw BGRA display output as inspectable PNGs.
package main

import (
	"image"
	"image/png"
	"log"
	"os"
)

func main() {
	for _, name := range []string{"opening", "ending", "fallback"} {
		path := "../.local/evidence/minimal/" + name
		raw, err := os.ReadFile(path + ".bgra")
		if err != nil || len(raw) != 480*640*4 {
			log.Fatal("missing or invalid scanout ", name)
		}
		for i := 0; i < len(raw); i += 4 {
			raw[i], raw[i+2] = raw[i+2], raw[i]
		}
		file, err := os.Create(path + ".png")
		if err != nil {
			log.Fatal(err)
		}
		if err = png.Encode(file, &image.RGBA{Pix: raw, Stride: 480 * 4, Rect: image.Rect(0, 0, 480, 640)}); err != nil {
			log.Fatal(err)
		}
		if err = file.Close(); err != nil {
			log.Fatal(err)
		}
	}
}
