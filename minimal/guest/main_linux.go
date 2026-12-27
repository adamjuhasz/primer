// Single-purpose Linux guest. The only input is a fixed-width virtual evdev
// stream. No terminal, command parser, disk writes or network service.
package main

import (
	"bytes"
	"encoding/binary"
	"encoding/pem"
	"io"
	"os"
	"os/exec"
	"syscall"
	"time"
	"unsafe"

	"primer.local/minimal/book"
	"primer.local/minimal/input"
)

const pixels = 480 * 640 * 4
const (
	sleeping = 1
	fallback = 2
)

func readBounded(path string, limit int64) []byte {
	f, err := os.Open(path)
	if err != nil {
		return nil
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil
	}
	return data
}

// Unprivileged renderer has only two pipes, no access to the virtual console.
func render() {
	// Refuse to parse any pack unless isolated from device nodes.
	if _, err := os.Stat("/dev"); !os.IsNotExist(err) || os.Getuid() != 65534 || os.Getgid() != 65534 {
		return
	}
	key := pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: readBounded("/key", 256)})
	b, err := book.Open(readBounded("/book", 60<<20), key)
	if err != nil {
		return
	}
	if _, err = os.Stdout.Write([]byte{byte(b.Len())}); err != nil {
		return
	}
	var request [1]byte
	for {
		if _, err = io.ReadFull(os.Stdin, request[:]); err != nil {
			return
		}
		frame, err := b.Frame(int(request[0]))
		if err != nil || len(frame) != pixels {
			return
		}
		if _, err = os.Stdout.Write(frame); err != nil {
			return
		}
	}
}

type worker struct {
	cmd     *exec.Cmd
	request io.WriteCloser
	reply   io.ReadCloser
}

func start() *worker {
	cmd := exec.Command("/init", "render")
	cmd.Env = []string{"GOMEMLIMIT=128MiB", "GOMAXPROCS=2"}
	cmd.Dir = "/"
	cmd.SysProcAttr = &syscall.SysProcAttr{
		Chroot:     "/reader",
		Cloneflags: syscall.CLONE_NEWNET,
		Credential: &syscall.Credential{Uid: 65534, Gid: 65534},
	}
	in, err := cmd.StdinPipe()
	if err != nil {
		return nil
	}
	out, err := cmd.StdoutPipe()
	if err != nil {
		in.Close()
		return nil
	}
	if cmd.Start() != nil {
		in.Close()
		out.Close()
		return nil
	}
	return &worker{cmd, in, out}
}
func (w *worker) stop() {
	if w != nil {
		w.cmd.Process.Kill()
		done := make(chan struct{})
		go func() { w.cmd.Wait(); close(done) }()
		select {
		case <-done:
		case <-time.After(time.Second):
			panic("renderer would not exit")
		}
	}
}

// Bound the entire exchange including signature verification and hung decoders.
// The display retains the previous complete frame until a full replacement.
func (w *worker) exchange(page int, opening bool, expected int) ([]byte, int) {
	done := make(chan bool, 1)
	var frame []byte
	count := expected
	go func() {
		if opening {
			var first [1]byte
			if _, err := io.ReadFull(w.reply, first[:]); err != nil || first[0] < 1 || first[0] > 100 || expected != 0 && int(first[0]) != expected {
				done <- false
				return
			}
			count = int(first[0])
		}
		if _, err := w.request.Write([]byte{byte(page)}); err != nil {
			done <- false
			return
		}
		frame = make([]byte, pixels)
		_, err := io.ReadFull(w.reply, frame)
		done <- err == nil
	}()
	// A warm request only decodes one page. Allow extra time to verify a
	// whole book when opening a new worker.
	timeout := 1500 * time.Millisecond
	if opening {
		timeout = 3 * time.Second
	}
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	select {
	case ok := <-done:
		if ok {
			return frame, count
		}
	case <-timer.C:
	}
	return nil, 0
}

type system struct {
	w          *worker
	generation uint32
	count      int
	failed     bool
	reader     *input.Reader
}

func solid(b, g, r byte) []byte { return bytes.Repeat([]byte{b, g, r, 255}, 480*640) }

func (s *system) draw() []byte {
	if s.reader.Asleep() {
		return solid(0, 0, 0)
	}
	if !s.failed {
		for attempt := 0; attempt < 2; attempt++ {
			opening := s.w == nil
			if opening {
				s.w = start()
				s.generation++
			}
			if s.w == nil {
				continue
			}
			frame, count := s.w.exchange(s.reader.Page(), opening, s.count)
			if frame != nil {
				if s.count == 0 {
					s.count = count
					s.reader = input.New(count)
				}
				return frame
			}
			s.w.stop()
			s.w = nil
		}
		s.failed = true
		s.reader = input.New(0)
	}
	return solid(215, 231, 240)
}

func (s *system) send(port io.Writer, frame []byte) bool {
	var flags uint16
	if s.reader.Asleep() {
		flags |= sleeping
	}
	if s.failed {
		flags |= fallback
	}
	header := binary.LittleEndian.AppendUint16([]byte("PRM1"), uint16(s.reader.Page()))
	header = binary.LittleEndian.AppendUint16(header, flags)
	header = binary.LittleEndian.AppendUint32(header, s.generation)
	header = binary.LittleEndian.AppendUint32(header, uint32(len(frame)))
	done := make(chan bool, 1)
	go func() {
		_, err := port.Write(header)
		if err == nil && len(frame) > 0 {
			_, err = port.Write(frame)
		}
		done <- err == nil
	}()
	select {
	case ok := <-done:
		return ok
	case <-time.After(3 * time.Second):
		return false
	}
}

func events(port io.Reader) <-chan input.Event {
	// Capture input time independently of image decode, watchdog and display I/O.
	stream := make(chan input.Event, 64)
	go func() {
		defer close(stream)
		origin := time.Now()
		for {
			var e input.Event
			if binary.Read(port, binary.LittleEndian, &e) != nil {
				return
			}
			e.Millis = timestamp(origin, e.Millis)
			select {
			case stream <- e:
			default:
				return // Fail closed rather than silently dropping a release.
			}
		}
	}()
	return stream
}

func serve(port *os.File) {
	term := syscall.Termios{Cflag: syscall.CS8 | syscall.CREAD | syscall.CLOCAL | syscall.B115200}
	term.Cc[syscall.VMIN] = 1
	if _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, port.Fd(), syscall.TCSETS, uintptr(unsafe.Pointer(&term))); errno != 0 {
		return
	}
	s := system{reader: input.New(0)}
	defer func() { s.w.stop() }()
	if !s.send(port, s.draw()) {
		return
	}
	for e := range events(port) {
		var frame []byte
		if inject(&s, e) || s.reader.Handle(e) {
			frame = s.draw()
		}
		if s.reader.ShutdownRequested() || !s.send(port, frame) {
			return
		}
	}
}

func main() {
	if os.Getpid() != 1 {
		if len(os.Args) == 2 && os.Args[1] == "render" {
			render()
		}
		return
	}
	defer func() {
		recover()
		syscall.Reboot(syscall.LINUX_REBOOT_CMD_POWER_OFF)
		for {
			syscall.Pause()
		}
	}()
	port, err := os.OpenFile("/dev/hvc0", os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		return
	}
	defer port.Close()
	serve(port)
}
