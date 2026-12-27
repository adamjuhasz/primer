package book

import "bytes"

type huffman struct {
	counts []byte
	values []byte
}

// Verify the complete baseline scan before decoding. A tolerant decoder
// alone can accept extra bytes, missing blocks and invalid padding.
func validJPEG(data []byte) bool {
	header := []byte{255, 216}
	for table := byte(0); table < 2; table++ {
		header = append(header, 255, 219, 0, 67, table)
		if len(data) < len(header)+64 || bytes.Contains(data[len(header):len(header)+64], []byte{0}) {
			return false
		}
		header = append(header, data[len(header):len(header)+64]...)
	}
	header = append(header, 255, 192, 0, 17, 8, 2, 128, 1, 224, 3, 1, 34, 0, 2, 17, 1, 3, 17, 1)
	if !bytes.HasPrefix(data, header) {
		return false
	}
	data = data[len(header):]
	var tables [4]huffman
	for i, id := range []byte{0, 16, 1, 17} {
		if len(data) < 21 || data[0] != 255 || data[1] != 196 || data[4] != id {
			return false
		}
		counts := data[5:21]
		total, available := 0, 1
		for _, count := range counts {
			available = available*2 - int(count)
			if available <= 0 {
				return false
			}
			total += int(count)
		}
		if total < 1 || total > 256 || len(data) < 21+total || int(data[2])*256+int(data[3]) != 19+total {
			return false
		}
		values := data[21 : 21+total]
		var seen [256]bool
		for _, v := range values {
			if seen[v] || id < 16 && v > 11 || id >= 16 && v != 0 && v != 240 && (v%16 == 0 || v%16 > 10) {
				return false
			}
			seen[v] = true
		}
		tables[i] = huffman{counts, values}
		data = data[21+total:]
	}
	start := []byte{255, 218, 0, 12, 3, 1, 0, 2, 17, 3, 17, 0, 63, 0}
	if !bytes.HasPrefix(data, start) {
		return false
	}
	s := scan{data: data[len(start):]}
	for unit := 0; unit < 1200; unit++ {
		for block := 0; block < 6; block++ {
			dc := 0
			if block >= 4 {
				dc = 2
			}
			if !s.block(tables[dc], tables[dc+1]) {
				return false
			}
		}
	}
	for s.remaining > 0 {
		if s.bit() != 1 {
			return false
		}
	}
	return bytes.Equal(s.data, []byte{255, 217})
}

type scan struct {
	data      []byte
	current   byte
	remaining int
}

func (s *scan) bit() int {
	if s.remaining == 0 {
		if len(s.data) == 0 {
			return -1
		}
		s.current = s.data[0]
		s.data = s.data[1:]
		if s.current == 255 {
			if len(s.data) == 0 || s.data[0] != 0 {
				return -1
			}
			s.data = s.data[1:]
		}
		s.remaining = 8
	}
	s.remaining--
	return int(s.current >> s.remaining & 1)
}

func (s *scan) symbol(table huffman) int {
	code, index := 0, 0
	for _, count := range table.counts {
		bit := s.bit()
		if bit < 0 {
			return -1
		}
		code = code*2 + bit
		if code < int(count) {
			return int(table.values[index+code])
		}
		code -= int(count)
		index += int(count)
	}
	return -1
}

func (s *scan) skip(n int) bool {
	for i := 0; i < n; i++ {
		if s.bit() < 0 {
			return false
		}
	}
	return true
}

func (s *scan) block(dc, ac huffman) bool {
	size := s.symbol(dc)
	if size < 0 || !s.skip(size) {
		return false
	}
	coefficient := 1
	for coefficient < 64 {
		symbol := s.symbol(ac)
		if symbol < 0 {
			return false
		}
		if symbol == 0 {
			return true
		}
		coefficient += symbol/16 + 1
		if coefficient > 64 || !s.skip(symbol%16) {
			return false
		}
	}
	return true
}
