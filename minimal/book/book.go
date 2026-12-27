// Package book accepts synthetic Primer v1 fixtures signed by the public TEST key.
package book

import (
	"bytes"
	"crypto/ecdsa"
	"crypto/sha256"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"hash/crc32"
	"image/jpeg"
	"regexp"
	"strings"
)

var invalid = errors.New("invalid TEST book")

const testKey = `-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE4JIwSxq7IbakkmY5GTa/cZivlarD
uX6Wr169BNlclMzqL53mycdHaXy7OLRyp58IbPqBKdY3LqH8auuhhKxjzw==
-----END PUBLIC KEY-----
`

type Book struct{ pages [][]byte }

func (b *Book) Len() int { return len(b.pages) }

// Compare against the only permitted ZIP32 layout, including all reserved fields.
func entries(data []byte) ([][]byte, error) {
	if len(data) > 60<<20 {
		return nil, invalid
	}
	var files [][]byte
	var directory []byte
	offset := 0
	for len(files) < 102 && len(data)-offset >= 30 {
		record := data[offset:]
		if binary.LittleEndian.Uint32(record) != 0x04034b50 {
			break
		}
		name := fmt.Sprintf("pages/page-%03d.jpg", len(files)-1)
		limit := 512 << 10
		switch len(files) {
		case 0:
			name = "manifest.json"
			limit = 256 << 10
		case 1:
			name = "manifest.sig"
			limit = 72
		}
		size := int(binary.LittleEndian.Uint32(record[18:]))
		if size < 1 || size > limit || size > len(record)-30-len(name) {
			return nil, invalid
		}
		end := 30 + len(name) + size
		body := record[30+len(name) : end]
		header := binary.LittleEndian.AppendUint16(nil, 20)
		header = append(header, 0, 0, 0, 0, 0, 0, 0x21, 0)
		header = binary.LittleEndian.AppendUint32(header, crc32.ChecksumIEEE(body))
		header = binary.LittleEndian.AppendUint32(header, uint32(size))
		header = binary.LittleEndian.AppendUint32(header, uint32(size))
		header = binary.LittleEndian.AppendUint16(header, uint16(len(name)))
		header = append(header, 0, 0)
		if !bytes.Equal(record[4:30], header) || string(record[30:30+len(name)]) != name {
			return nil, invalid
		}
		directory = append(directory, 0x50, 0x4b, 1, 2, 20, 0)
		directory = append(directory, header...)
		directory = append(directory, make([]byte, 10)...)
		directory = binary.LittleEndian.AppendUint32(directory, uint32(offset))
		directory = append(directory, name...)
		files = append(files, body)
		offset += end
	}
	if len(files) < 3 {
		return nil, invalid
	}
	tail := data[offset:]
	if len(tail) != len(directory)+22 || !bytes.Equal(tail[:len(directory)], directory) {
		return nil, invalid
	}
	end := tail[len(directory):]
	count := uint16(len(files))
	if !bytes.Equal(end[:8], []byte{80, 75, 5, 6, 0, 0, 0, 0}) || binary.LittleEndian.Uint16(end[8:]) != count || binary.LittleEndian.Uint16(end[10:]) != count || binary.LittleEndian.Uint32(end[12:]) != uint32(len(directory)) || binary.LittleEndian.Uint32(end[16:]) != uint32(offset) || binary.LittleEndian.Uint16(end[20:]) != 0 {
		return nil, invalid
	}
	return files, nil
}

var uuid = regexp.MustCompile(`^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$`)
var title = regexp.MustCompile(`^[ -~]{1,80}$`)

func Open(data, publicPEM []byte) (*Book, error) {
	if len(publicPEM) > 256 {
		return nil, invalid
	}
	publicPEM = bytes.TrimSpace(publicPEM)
	if !bytes.HasPrefix(publicPEM, []byte("-----BEGIN PUBLIC KEY-----")) {
		return nil, invalid
	}
	block, rest := pem.Decode(publicPEM)
	pinned, _ := pem.Decode([]byte(testKey))
	if block == nil || block.Type != "PUBLIC KEY" || len(block.Headers) != 0 || len(bytes.TrimSpace(rest)) != 0 || !bytes.Equal(block.Bytes, pinned.Bytes) {
		return nil, invalid
	}
	files, err := entries(data)
	if err != nil {
		return nil, err
	}
	key, err := x509.ParsePKIXPublicKey(block.Bytes)
	if err != nil {
		return nil, invalid
	}
	digest := sha256.Sum256(files[0])
	publicKey, ok := key.(*ecdsa.PublicKey)
	if !ok || !ecdsa.VerifyASN1(publicKey, digest[:], files[1]) {
		return nil, invalid
	}
	var manifest struct {
		PackID   string
		Revision int32
		Title    string
	}
	if json.Unmarshal(files[0], &manifest) != nil || !uuid.MatchString(manifest.PackID) || manifest.Revision < 1 || !title.MatchString(manifest.Title) || strings.TrimSpace(manifest.Title) != manifest.Title {
		return nil, invalid
	}
	// Reconstruct the sole permitted wire representation to catch duplicate keys,
	// noncanonical escapes and any signed field inconsistent with the archive.
	var expected strings.Builder
	fmt.Fprintf(&expected, `{"schemaVersion":1,"packId":"%s","revision":%d,"keyId":"test-v1","title":%q,"pages":[`, manifest.PackID, manifest.Revision, manifest.Title)
	for i, page := range files[2:] {
		if i > 0 {
			expected.WriteByte(',')
		}
		fmt.Fprintf(&expected, `{"id":"page-%03d","path":"pages/page-%03d.jpg","sha256":"%x","bytes":%d,"width":480,"height":640,"mime":"image/jpeg"}`, i+1, i+1, sha256.Sum256(page), len(page))
	}
	expected.WriteString("]}")
	if expected.String() != string(files[0]) {
		return nil, invalid
	}
	book := &Book{}
	for _, page := range files[2:] {
		if !validJPEG(page) {
			return nil, invalid
		}
		if _, err := jpeg.Decode(bytes.NewReader(page)); err != nil {
			return nil, invalid
		}
		book.pages = append(book.pages, bytes.Clone(page))
	}
	return book, nil
}

func (b *Book) Frame(index int) ([]byte, error) {
	if index < 0 || index > b.Len() {
		return nil, invalid
	}
	frame := make([]byte, 480*640*4)
	if index == b.Len() {
		// A quiet crescent on a dusk sky.
		for y := 0; y < 640; y++ {
			for x := 0; x < 480; x++ {
				dx, dy := x-240, y-300
				pixel := frame[(y*480+x)*4:]
				pixel[0], pixel[1], pixel[2], pixel[3] = 90, 55, 39, 255
				if dx*dx+dy*dy < 10000 && (dx-38)*(dx-38)+(dy+24)*(dy+24) > 8100 {
					pixel[0], pixel[1], pixel[2] = 176, 227, 255
				}
			}
		}
		return frame, nil
	}
	img, err := jpeg.Decode(bytes.NewReader(b.pages[index]))
	if err != nil {
		return nil, err
	}
	for y := 0; y < 640; y++ {
		for x := 0; x < 480; x++ {
			r, g, b, _ := img.At(x, y).RGBA()
			pixel := frame[(y*480+x)*4:]
			pixel[0], pixel[1], pixel[2], pixel[3] = byte(b>>8), byte(g>>8), byte(r>>8), 255
		}
	}
	return frame, nil
}
