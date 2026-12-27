import CryptoKit
import Foundation
import Virtualization

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

final class Delegate: NSObject, VZVirtualMachineDelegate {
    func guestDidStop(_ virtualMachine: VZVirtualMachine) { exit(0) }
    func virtualMachine(_ virtualMachine: VZVirtualMachine, didStopWithError error: Error) {
        fail("Virtual machine stopped: \(error)")
    }
}

let kernel = URL(fileURLWithPath: "/Applications/Docker.app/Contents/Resources/linuxkit/kernel")
let pin = "6747bf2ef8eebe6d5b0c45278b55b8f91524e671597a4553523b8ece6af5d9bb"
guard let data = try? Data(contentsOf: kernel, options: .mappedIfSafe),
      SHA256.hash(data: data).map({ String(format: "%02x", $0) }).joined() == pin else {
    fail("Missing or changed local virtual kernel")
}
let image: String
switch Array(CommandLine.arguments.dropFirst()) {
case []: image = "root"
case ["--fault"]: image = "fault"
case ["--corrupt"]: image = "corrupt"
default: fail("Unknown guest profile")
}
let root = URL(fileURLWithPath: ".local/minimal/\(image).iso")
guard isatty(STDIN_FILENO) == 0, isatty(STDOUT_FILENO) == 0 else {
    fail("Requires pipes for binary I/O")
}
guard (try? root.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true else {
    fail("Missing virtual disk file")
}
// Do not strand a running guest if the display process unexpectedly exits.
let parent = getppid()
guard parent > 1 else { fail("Missing host") }
let monitor = DispatchSource.makeProcessSource(identifier: parent, eventMask: .exit, queue: .main)
monitor.setEventHandler { exit(1) }
monitor.resume()
guard getppid() == parent else { fail("Lost host") }
let loader = VZLinuxBootLoader(kernelURL: kernel)
loader.commandLine = "console=ttynull quiet loglevel=0 root=/dev/vda rootfstype=iso9660 ro init=/reader/init panic=0"
let config = VZVirtualMachineConfiguration()
config.cpuCount = 2
config.memorySize = 512 * 1024 * 1024
config.bootLoader = loader
let port = VZVirtioConsoleDeviceSerialPortConfiguration()
port.attachment = VZFileHandleSerialPortAttachment(fileHandleForReading: .standardInput, fileHandleForWriting: .standardOutput)
config.serialPorts = [port]
config.entropyDevices = [VZVirtioEntropyDeviceConfiguration()]
let disk = try VZDiskImageStorageDeviceAttachment(url: root, readOnly: true)
config.storageDevices = [VZVirtioBlockDeviceConfiguration(attachment: disk)]
try config.validate()
let machine = VZVirtualMachine(configuration: config)
let delegate = Delegate()
machine.delegate = delegate
machine.start { result in
    if case .failure(let error) = result { fail("Start failed: \(error)") }
}
dispatchMain()
