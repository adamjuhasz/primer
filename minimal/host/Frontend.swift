import AppKit
import Darwin

private enum ProtocolError: Error {
    case truncated, invalidHeader, invalidSize
}

private func readExactly(_ file: FileHandle, count: Int) throws -> Data? {
    var data = Data()
    data.reserveCapacity(count)
    while data.count < count {
        guard let chunk = try file.read(upToCount: count - data.count), !chunk.isEmpty else {
            if data.isEmpty { return nil }
            throw ProtocolError.truncated
        }
        data.append(chunk)
    }
    return data
}

@main
@MainActor
final class Frontend: NSObject, NSApplicationDelegate {
    private let child = Process()
    private let input = Pipe()
    private let output = Pipe()
    private var viewer: Viewer?
    private var showing = false

    #if SMOKE
    private var smoke: Smoke?
    #endif

    static func main() {
        let app = NSApplication.shared
        let frontend = Frontend()
        app.setActivationPolicy(.regular)
        app.delegate = frontend
        withExtendedLifetime(frontend) { app.run() }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let bundle = Bundle.main
        if bundle.bundleURL.pathExtension == "app" {
            guard let resources = bundle.resourceURL else { exit(1) }
            child.currentDirectoryURL = resources
            child.executableURL = bundle.bundleURL.appendingPathComponent("Contents/Helpers/vz")
        } else {
            let directory = URL(fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true)
            child.currentDirectoryURL = directory
            child.executableURL = directory.appendingPathComponent(".local/minimal/vz")
        }
        child.standardInput = input
        child.standardOutput = output
        child.standardError = FileHandle.standardError

        // Each record fits PIPE_BUF. A stalled guest fails the session instead
        // of blocking AppKit or queuing an unlimited number of input events.
        let fd = input.fileHandleForWriting.fileDescriptor
        guard fcntl(fd, F_SETFL, O_NONBLOCK) == 0, fcntl(fd, F_SETNOSIGPIPE, 1) == 0 else {
            exit(1)
        }
        do {
            try child.run()
        } catch {
            exit(1)
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 15) {
            if !self.showing { self.finish(1) }
        }
        NSApp.activate(ignoringOtherApps: true)
        viewer = Viewer(send: { [weak self] type, code, value in
            self?.send(type, code, value)
        }, close: { [weak self] in self?.finish(0) })

        #if SMOKE
        smoke = Smoke(window: viewer!.testWindow, failure: { self.finish(1) })
        #endif

        let file = output.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                while let header = try readExactly(file, count: 16) {
                    guard header.prefix(4).elementsEqual("PRM1".utf8) else {
                        throw ProtocolError.invalidHeader
                    }
                    let size = header.withUnsafeBytes {
                        UInt32(littleEndian: $0.loadUnaligned(fromByteOffset: 12, as: UInt32.self))
                    }
                    if size == 0 {
                        #if SMOKE
                        DispatchQueue.main.sync { self.smoke?.receive(header, nil) }
                        #endif
                        continue
                    }
                    guard size == 480 * 640 * 4 else { throw ProtocolError.invalidSize }
                    guard let frame = try readExactly(file, count: Int(size)) else {
                        throw ProtocolError.truncated
                    }
                    // Backpressure keeps at most one pending frame.
                    DispatchQueue.main.sync {
                        self.viewer?.draw(frame)
                        if !self.showing {
                            self.showing = true
                            self.viewer?.show()
                        }
                        #if SMOKE
                        self.smoke?.receive(header, frame)
                        #endif
                    }
                }
                DispatchQueue.main.async { self.finish(0) }
            } catch {
                DispatchQueue.main.async { self.finish(1) }
            }
        }
    }

    private func send(_ type: UInt16, _ code: UInt16, _ value: Int32) {
        var record = Data()
        record.reserveCapacity(16)
        withUnsafeBytes(of: type.littleEndian) { record.append(contentsOf: $0) }
        withUnsafeBytes(of: code.littleEndian) { record.append(contentsOf: $0) }
        withUnsafeBytes(of: value.littleEndian) { record.append(contentsOf: $0) }
        record.append(Data(count: 8))
        let fd = input.fileHandleForWriting.fileDescriptor
        let written = record.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) }
        if written != record.count { finish(1) }
    }

    func applicationWillTerminate(_ notification: Notification) {
        finish(0)
    }

    private func finish(_ status: Int32) -> Never {
        let running = child.isRunning
        if running { child.terminate() }
        child.waitUntilExit()
        #if SMOKE
        guard status == 0, smoke?.complete == true else { exit(1) }
        print("PASS VM viewer closed and child exited")
        #endif
        exit(!running && child.terminationStatus != 0 ? 1 : status)
    }
}
