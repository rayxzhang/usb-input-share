import AppKit
import CryptoKit
import Darwin

let keyURL = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent(".usb-input-share-key")
guard let keyString = try? String(contentsOf: keyURL, encoding: .ascii),
      let keyData = Data(base64Encoded: keyString.trimmingCharacters(in: .whitespacesAndNewlines)),
      keyData.count == 32 else {
    fputs("A 32-byte pairing key is required.\n", stderr)
    exit(2)
}

guard CGPreflightPostEventAccess() || CGRequestPostEventAccess() else {
    fputs("Allow USB Input Share in System Settings > Privacy & Security > Accessibility.\n", stderr)
    exit(3)
}

let key = SymmetricKey(data: keyData)
let socketFD = socket(AF_INET6, SOCK_DGRAM, IPPROTO_UDP)
guard socketFD >= 0 else { perror("socket"); exit(4) }
defer { close(socketFD) }

var address = sockaddr_in6()
address.sin6_len = UInt8(MemoryLayout<sockaddr_in6>.size)
address.sin6_family = sa_family_t(AF_INET6)
address.sin6_port = UInt16(45555).bigEndian
address.sin6_addr = in6addr_any

let bindResult = withUnsafePointer(to: &address) {
    $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
        Darwin.bind(socketFD, $0, socklen_t(MemoryLayout<sockaddr_in6>.size))
    }
}
guard bindResult == 0 else { perror("bind"); exit(4) }

var timeout = timeval(tv_sec: 0, tv_usec: 250_000)
setsockopt(socketFD, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))

let display = CGDisplayBounds(CGMainDisplayID())
let source = CGEventSource(stateID: .hidSystemState)
var heldKeys = Set<CGKeyCode>()
var heldButtons = Set<Int>()
var lastSequence: UInt64 = 0
var lastPacket = Date.distantPast
var cache = [UInt64: Date]()

func keyboard(_ code: CGKeyCode, _ down: Bool) {
    let event = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: down)
    var flags = CGEventFlags()
    if !heldKeys.isDisjoint(with: [56, 60]) { flags.insert(.maskShift) }
    if !heldKeys.isDisjoint(with: [59, 62]) { flags.insert(.maskControl) }
    if !heldKeys.isDisjoint(with: [58, 61]) { flags.insert(.maskAlternate) }
    if !heldKeys.isDisjoint(with: [54, 55]) { flags.insert(.maskCommand) }
    event?.flags = flags
    event?.post(tap: .cghidEventTap)
}

func location() -> CGPoint {
    CGEvent(source: nil)?.location ?? CGPoint(x: display.midX, y: display.midY)
}

func mouseButton(_ index: Int, _ down: Bool) {
    let button: CGMouseButton = index == 0 ? .left : index == 1 ? .right : .center
    let type: CGEventType = index == 0 ? (down ? .leftMouseDown : .leftMouseUp)
        : index == 1 ? (down ? .rightMouseDown : .rightMouseUp)
        : (down ? .otherMouseDown : .otherMouseUp)
    CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: location(), mouseButton: button)?
        .post(tap: .cghidEventTap)
}

func releaseInput() {
    for code in Array(heldKeys) { heldKeys.remove(code); keyboard(code, false) }
    for button in Array(heldButtons) { heldButtons.remove(button); mouseButton(button, false) }
}

var buffer = [UInt8](repeating: 0, count: 256)
print("USB Input Share listening")
fflush(stdout)
while true {
    let count = recv(socketFD, &buffer, buffer.count, 0)
    let now = Date()
    if now.timeIntervalSince(lastPacket) > 1 { releaseInput() }
    guard count > 32 else { continue }
    let body = Data(buffer[0..<(count - 32)])
    let tag = Data(buffer[(count - 32)..<count])
    guard HMAC<SHA256>.isValidAuthenticationCode(tag, authenticating: body, using: key),
          let line = String(data: body, encoding: .ascii) else { continue }
    let parts = line.split(separator: " ")
    guard parts.count == 5, let timestamp = Double(parts[0]), timestamp.isFinite,
          abs(now.timeIntervalSince1970 - timestamp) <= 5,
          let sequence = UInt64(parts[1]), cache[sequence] == nil,
          let a = Int32(parts[3]), let b = Int32(parts[4]) else { continue }
    cache[sequence] = now
    if cache.count >= 1024 { cache = cache.filter { now.timeIntervalSince($0.value) < 6 } }
    if now.timeIntervalSince(lastPacket) <= 1 && sequence <= lastSequence { continue }
    lastPacket = now
    lastSequence = sequence
    switch parts[2] {
    case "k" where (0...127).contains(a) && (b == 0 || b == 1):
        let code = CGKeyCode(a)
        if b == 1 { heldKeys.insert(code) } else { heldKeys.remove(code) }
        keyboard(code, b == 1)
    case "b" where (0...2).contains(a) && (b == 0 || b == 1):
        if b == 1 { heldButtons.insert(Int(a)) } else { heldButtons.remove(Int(a)) }
        mouseButton(Int(a), b == 1)
    case "m":
        let old = location()
        let point = CGPoint(x: min(display.maxX - 1, max(display.minX, old.x + CGFloat(a))),
                            y: min(display.maxY - 1, max(display.minY, old.y + CGFloat(b))))
        let button: CGMouseButton = heldButtons.contains(0) ? .left : heldButtons.contains(1) ? .right : .center
        let type: CGEventType = heldButtons.contains(0) ? .leftMouseDragged
            : heldButtons.contains(1) ? .rightMouseDragged : heldButtons.contains(2) ? .otherMouseDragged : .mouseMoved
        CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: point, mouseButton: button)?
            .post(tap: .cghidEventTap)
    case "s":
        CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 2, wheel1: b, wheel2: a, wheel3: 0)?
            .post(tap: .cghidEventTap)
    case "r": releaseInput()
    default: break
    }
}
