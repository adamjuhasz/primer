// Command golden prints the demo book's BGRA frame hashes from the minimal directory.
package main

import (
	"crypto/sha256"
	"encoding/pem"
	"fmt"
	"log"
	"os"

	"primer.local/minimal/book"
)

func main() {
	data, err := os.ReadFile("../fixtures/packs/demo.primer")
	if err != nil {
		log.Fatal(err)
	}
	der, err := os.ReadFile("../contracts/TEST.der")
	if err != nil {
		log.Fatal(err)
	}
	key := pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der})
	demo, err := book.Open(data, key)
	if err != nil {
		log.Fatal(err)
	}
	for index := 0; index <= demo.Len(); index++ {
		frame, err := demo.Frame(index)
		if err != nil {
			log.Fatal(err)
		}
		if _, err := fmt.Printf("%d %x\n", index, sha256.Sum256(frame)); err != nil {
			log.Fatal(err)
		}
	}
}
