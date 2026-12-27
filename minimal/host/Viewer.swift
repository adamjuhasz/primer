import AppKit

@MainActor
final class Viewer: NSObject, NSWindowDelegate {
    private let window: NSWindow
    private let screen: ScreenView
    private let onClose: () -> Void

    init(send: @escaping (UInt16, UInt16, Int32) -> Void, close: @escaping () -> Void) {
        let rect = NSRect(x: 0, y: 0, width: 480, height: 640)
        window = NSWindow(contentRect: rect, styleMask: [.titled, .closable],
                          backing: .buffered, defer: false)
        screen = ScreenView(frame: rect, send: send)
        onClose = close
        super.init()
        window.isReleasedWhenClosed = false
        window.title = "PrimerOS"
        window.delegate = self
        window.contentView = screen
        window.center()
    }

    #if SMOKE
    var testWindow: NSWindow { window }
    #endif

    func show() {
        window.makeFirstResponder(screen)
        window.makeKeyAndOrderFront(nil)
    }

    func draw(_ frame: Data) {
        screen.displayFrame(frame)
    }

    func windowDidResignKey(_ notification: Notification) {
        screen.cancelTouch()
        screen.releasePower()
    }

    func windowWillClose(_ notification: Notification) {
        screen.cancelTouch()
        screen.releasePower()
        onClose()
    }
}

private final class ScreenView: NSView {
    private let send: (UInt16, UInt16, Int32) -> Void
    private var image: CGImage?
    private var touching = false
    private var powerHeld = false
    private var scrollRemainder: CGFloat = 0

    init(frame: NSRect, send: @escaping (UInt16, UInt16, Int32) -> Void) {
        self.send = send
        super.init(frame: frame)
    }

    required init?(coder: NSCoder) { nil }

    override var acceptsFirstResponder: Bool { true }
    override var isOpaque: Bool { true }

    func displayFrame(_ frame: Data) {
        guard frame.count == 480 * 640 * 4,
              let provider = CGDataProvider(data: frame as CFData),
              let next = CGImage(
                width: 480, height: 640, bitsPerComponent: 8, bitsPerPixel: 32,
                bytesPerRow: 480 * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                bitmapInfo: [.byteOrder32Little, CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipFirst.rawValue)],
                provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
              ) else { return }
        image = next
        needsDisplay = true
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let image, let context = NSGraphicsContext.current?.cgContext else {
            NSColor.black.setFill()
            dirtyRect.fill()
            return
        }
        context.interpolationQuality = .none
        context.draw(image, in: bounds)
    }

    private func report(_ type: UInt16, _ code: UInt16, _ value: Int32) {
        send(type, code, value)
        send(0, 0, 0)
    }

    override func mouseDown(with event: NSEvent) {
        cancelTouch()
        let point = convert(event.locationInWindow, from: nil)
        guard bounds.contains(point) else { return }
        touching = true
        send(3, 0, Int32(point.x))
        send(3, 1, 639 - Int32(point.y))
        report(1, 330, 1)
    }

    override func mouseDragged(with event: NSEvent) {
        cancelTouch()
    }

    override func mouseUp(with event: NSEvent) {
        guard touching else { return }
        guard bounds.contains(convert(event.locationInWindow, from: nil)) else {
            cancelTouch()
            return
        }
        touching = false
        report(1, 330, 0)
    }

    func cancelTouch() {
        guard touching else { return }
        touching = false
        send(0, 2, 0) // Virtual input reader cancels the pending tap.
        report(1, 330, 0)
    }

    override func scrollWheel(with event: NSEvent) {
        guard event.momentumPhase.isEmpty else { return }
        if event.phase.contains(.began) { scrollRemainder = 0 }
        let delta = event.scrollingDeltaY
        scrollRemainder += event.hasPreciseScrollingDeltas ? delta / 24 : delta
        guard abs(scrollRemainder) >= 1 else { return }
        scrollRemainder = 0
        cancelTouch()
        report(2, 8, delta < 0 ? 1 : -1)
    }

    override func keyDown(with event: NSEvent) {
        guard !event.isARepeat,
              event.modifierFlags.intersection([.shift, .control, .option, .command]).isEmpty
        else { return }
        let code: UInt16
        switch event.keyCode {
        case 123: code = 105
        case 124: code = 106
        case 125: code = 108
        case 126: code = 103
        case 49:
            guard !powerHeld else { return }
            cancelTouch()
            powerHeld = true
            report(1, 116, 1)
            return
        default: return
        }
        cancelTouch()
        report(1, code, 1)
        report(1, code, 0)
    }

    override func keyUp(with event: NSEvent) {
        if event.keyCode == 49 { releasePower() }
    }

    func releasePower() {
        guard powerHeld else { return }
        powerHeld = false
        report(1, 116, 0)
    }
}
