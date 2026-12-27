#if SMOKE
import AppKit

@MainActor
final class Smoke {
    private let window: NSWindow
    private let failure: () -> Void
    private var step = 0
    private var pending = 1
    private var first: Data?
    private(set) var complete = false

    init(window: NSWindow, failure: @escaping () -> Void) {
        self.window = window
        self.failure = failure
        #if SMOKE_TIMEOUT
        let seconds = 0.01
        #else
        let seconds = 30.0
        #endif
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) {
            self.fail("Timeout")
        }
    }

    private func fail(_ reason: String) {
        FileHandle.standardError.write(Data("FAIL step \(step) \(reason)\n".utf8))
        failure()
    }

    private func painted(_ frame: Data) -> Bool {
        let view = window.contentView!
        window.displayIfNeeded()
        guard let context = CGContext(data: nil, width: 480, height: 640,
                                      bitsPerComponent: 8, bytesPerRow: 480 * 4,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGBitmapInfo.byteOrder32Little.rawValue |
                                          CGImageAlphaInfo.premultipliedFirst.rawValue),
              let pixels = context.data else { return false }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
        view.draw(view.bounds)
        NSGraphicsContext.restoreGraphicsState()
        return frame.withUnsafeBytes { memcmp(pixels, $0.baseAddress!, frame.count) == 0 }
    }

    func receive(_ header: Data, _ frame: Data?) {
        let pages: [UInt8] = [0, 1, 1, 0, 0, 0]
        guard step < pages.count, pending > 0 else { return fail("Unexpected response") }
        // Each input gets one reply. Count backwards from the last reply
        // to identify the event that should produce a new frame.
        let changed = [1, 2, 0, 2, 4, 4][step]
        let afterChange = pending <= changed
        let page = afterChange ? pages[step] : pages[step - 1]
        let sleeping = step == 4 && afterChange || step == 5 && !afterChange
        guard header[4] == page, header[5] == 0, header[6] == (sleeping ? 1 : 0),
              header[7] == 0, (frame != nil) == (pending == changed) else {
            return fail("Unexpected page, flags or frame")
        }
        if let frame {
            guard painted(frame) else { return fail("Painted colors or orientation") }
            switch step {
            case 0: first = frame
            case 1: guard frame != first else { return fail("Tap repeated first page") }
            case 4:
                guard frame.enumerated().allSatisfy({ $0.element == ($0.offset % 4 == 3 ? 255 : 0) })
                else { return fail("Sleep is not black") }
            default: guard frame == first else { return fail("First page changed") }
            }
        }
        pending -= 1
        guard pending == 0 else { return }
        step += 1
        if step == pages.count {
            complete = true
            window.close()
        } else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self.interact() }
        }
    }

    private func interact() {
        let view = window.contentView!
        let point = NSPoint(x: 120, y: 320)
        func mouse(_ type: NSEvent.EventType, _ x: CGFloat) -> NSEvent {
            NSEvent.mouseEvent(with: type, location: NSPoint(x: x, y: point.y),
                               modifierFlags: [], timestamp: 0, windowNumber: window.windowNumber,
                               context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
        }
        switch step {
        case 1, 2:
            pending = step == 1 ? 6 : 7
            view.mouseDown(with: mouse(.leftMouseDown, point.x))
            if step == 2 { view.mouseDragged(with: mouse(.leftMouseDragged, 180)) }
            view.mouseUp(with: mouse(.leftMouseUp, step == 1 ? point.x : 180))
        case 3:
            pending = 2
            guard let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 1,
                                      wheel1: 1, wheel2: 0, wheel3: 0),
                  let event = NSEvent(cgEvent: wheel) else { return fail("Wheel event") }
            view.scrollWheel(with: event)
        default:
            pending = 4
            for type in [NSEvent.EventType.keyDown, .keyUp] {
                guard let event = NSEvent.keyEvent(with: type, location: point, modifierFlags: [],
                                                   timestamp: 0, windowNumber: window.windowNumber,
                                                   context: nil, characters: " ", charactersIgnoringModifiers: " ",
                                                   isARepeat: false, keyCode: 49) else { return fail("Space event") }
                if type == .keyDown { view.keyDown(with: event) }
                else { view.keyUp(with: event) }
            }
        }
    }
}
#endif
