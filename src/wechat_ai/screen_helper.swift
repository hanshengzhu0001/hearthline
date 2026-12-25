// Talks to the WeChat process only: events are posted to its pid, so the real mouse never moves.
// Coordinates are points relative to WeChat's main window.
//   state                          id w h onscreen frontBundle idleSeconds locked
//   cap PNG                        capture the window (stale if WeChat is not painting!)
//   ocr PNG W  X Y W H ...         text per region: region<TAB>x<TAB>y<TAB>text, top to bottom
//   click X Y | scroll X Y LINES | key CODE [cmd] | type (stdin) | front BUNDLE
//   paste PNG                      paste a picture into the focused box, then restore the clipboard
//   differs PNG1 PNG2 W  X Y W H   how many pixels of this region changed
//   windows                        id w h of each visible WeChat window except the main one
//   wcap ID PNG | wclick ID X Y    capture / click one of those
//   audio | audio INPUT OUTPUT     print / set the Mac's default sound devices (by UID)
//   commit PNG W  X Y W H ... [N]  press Enter only if these regions still look like PNG
import AppKit
import CoreAudio
import Vision

let bundle = "com.tencent.xinWeChat"
let a = CommandLine.arguments
func die(_ s: String) -> Never { FileHandle.standardError.write(Data((s + "\n").utf8)); exit(1) }
func num(_ i: Int) -> Double { a.count > i ? Double(a[i]) ?? 0 : 0 }

let sl = dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_NOW)
func sym<T>(_ n: String, _ t: T.Type) -> T {
    guard let p = dlsym(sl, n) ?? dlsym(UnsafeMutableRawPointer(bitPattern: -2), n) else { die("missing \(n)") }
    return unsafeBitCast(p, to: t)
}

guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: bundle).first else { die("WeChat is not running") }
let pid = app.processIdentifier

func window() -> (id: UInt32, frame: CGRect, onscreen: Bool) {
    let all = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]] ?? []
    let mine = all.compactMap { d -> (UInt32, CGRect, Bool)? in
        guard d["kCGWindowOwnerPID"] as? Int32 == pid, d["kCGWindowLayer"] as? Int == 0,
              let id = d["kCGWindowNumber"] as? UInt32, let b = d["kCGWindowBounds"] as? NSDictionary,
              let r = CGRect(dictionaryRepresentation: b), r.width > 700, r.height > 500 else { return nil }
        return (id, r, d["kCGWindowIsOnscreen"] as? Bool ?? false)
    }
    guard let w = mine.max(by: { $0.1.width * $0.1.height < $1.1.width * $1.1.height }) else { die("no main window") }
    return w
}

func others(_ hidden: Bool = false) -> [(id: UInt32, frame: CGRect, onscreen: Bool)] {
    let main = window().id
    let all = CGWindowListCopyWindowInfo(hidden ? .optionAll : .optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]] ?? []
    return all.compactMap { d in
        guard d["kCGWindowOwnerPID"] as? Int32 == pid, let id = d["kCGWindowNumber"] as? UInt32, id != main,
              let b = d["kCGWindowBounds"] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b),
              r.width >= 150, r.height >= 60 else { return nil }
        return (id, r, true)
    }
}

func address(_ s: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
    AudioObjectPropertyAddress(mSelector: s, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
}
let system = AudioObjectID(kAudioObjectSystemObject)
func uid(_ d: AudioObjectID) -> String {
    var at = address(kAudioDevicePropertyDeviceUID), v: Unmanaged<CFString>?, n = UInt32(MemoryLayout<CFString?>.size)
    return AudioObjectGetPropertyData(d, &at, 0, nil, &n, &v) == noErr ? v?.takeRetainedValue() as String? ?? "" : ""
}
func standard(_ s: AudioObjectPropertySelector) -> String {
    var at = address(s), d = AudioObjectID(0), n = UInt32(4)
    AudioObjectGetPropertyData(system, &at, 0, nil, &n, &d)
    return uid(d)
}
func setStandard(_ s: AudioObjectPropertySelector, _ want: String) {
    var at = address(kAudioHardwarePropertyDevices), n = UInt32(0)
    AudioObjectGetPropertyDataSize(system, &at, 0, nil, &n)
    var all = [AudioObjectID](repeating: 0, count: Int(n) / 4)
    AudioObjectGetPropertyData(system, &at, 0, nil, &n, &all)
    guard var d = all.first(where: { uid($0) == want }) else { die("no sound device \(want)") }
    at = address(s)
    if AudioObjectSetPropertyData(system, &at, 0, nil, 4, &d) != noErr { die("cannot set sound device") }
}

func capture(_ id: UInt32) -> CGImage {
    let conn = sym("CGSMainConnectionID", (@convention(c) () -> UInt32).self)()
    let f = sym("CGSHWCaptureWindowList",
                (@convention(c) (UInt32, UnsafeMutablePointer<UInt32>, Int32, UInt32) -> Unmanaged<CFArray>?).self)
    var w = id
    guard let im = (f(conn, &w, 1, (1 << 11) | (1 << 8))?.takeRetainedValue() as? [CGImage])?.first else { die("capture failed") }
    return im
}

func load(_ p: String) -> CGImage {
    guard let s = CGImageSourceCreateWithURL(URL(fileURLWithPath: p) as CFURL, nil),
          let im = CGImageSourceCreateImageAtIndex(s, 0, nil) else { die("cannot read image") }
    return im
}

/// Regions given as arguments from index 4, cut from an image of a window `points` wide.
func regions(_ im: CGImage, _ points: Double) -> [(CGRect, CGImage)] {
    let k = Double(im.width) / points
    return stride(from: 4, to: a.count - 3, by: 4).map { i in
        let r = CGRect(x: num(i), y: num(i + 1), width: num(i + 2), height: num(i + 3))
        guard let c = im.cropping(to: CGRect(x: r.minX * k, y: r.minY * k, width: r.width * k, height: r.height * k))
        else { die("region outside window") }
        return (r, c)
    }
}

func pixels(_ im: CGImage) -> [UInt8] {
    var b = [UInt8](repeating: 0, count: im.width * im.height)
    b.withUnsafeMutableBytes {
        CGContext(data: $0.baseAddress, width: im.width, height: im.height, bitsPerComponent: 8, bytesPerRow: im.width,
                  space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
            .draw(im, in: CGRect(x: 0, y: 0, width: im.width, height: im.height))
    }
    return b
}

func send(_ e: CGEvent) { sym("SLEventPostToPid", (@convention(c) (Int32, CGEvent) -> Void).self)(pid, e) }

func place(_ e: CGEvent, _ w: (id: UInt32, frame: CGRect, onscreen: Bool), _ x: Double, _ y: Double) {
    for (f, v) in [(7, 3), (40, Int64(pid)), (51, Int64(w.id)), (91, Int64(w.id)), (92, Int64(w.id))] {
        e.setIntegerValueField(CGEventField(rawValue: UInt32(f))!, value: v)
    }
    e.flags = []
    sym("CGEventSetWindowLocation", (@convention(c) (CGEvent, CGPoint) -> Void).self)(e, CGPoint(x: x, y: y))
}

let source = CGEventSource(stateID: .hidSystemState)

func key(_ code: UInt16, _ flags: CGEventFlags = []) {
    for down in [true, false] {
        let e = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: down)!
        e.flags = flags
        send(e)
        usleep(15_000)
    }
}

func click(_ w: (id: UInt32, frame: CGRect, onscreen: Bool), _ x: Double, _ y: Double) {
    let g = Int64(Date().timeIntervalSince1970 * 1000) & 0x7fff_ffff
    for (t, phase, pressure) in [(CGEventType.mouseMoved, 2, 0.0), (.leftMouseDown, 3, 1.0), (.leftMouseUp, 3, 0.0)] {
        let e = CGEvent(mouseEventSource: source, mouseType: t,
                        mouseCursorPosition: CGPoint(x: w.frame.minX + x, y: w.frame.minY + y), mouseButton: .left)!
        place(e, w, x, y)
        e.setIntegerValueField(CGEventField(rawValue: 0)!, value: Int64(phase))
        e.setIntegerValueField(.mouseEventClickState, value: t == .mouseMoved ? 0 : 1)
        e.setIntegerValueField(CGEventField(rawValue: 58)!, value: g)
        e.setDoubleValueField(.mouseEventPressure, value: pressure)
        send(e)
        usleep(40_000)
    }
}

switch a.count > 1 ? a[1] : "" {
case "state":
    let w = window()
    let front = NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "-"
    let idle = CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: CGEventType(rawValue: ~0)!)
    let session = CGSessionCopyCurrentDictionary() as? [String: Any]
    let locked = session?["CGSSessionScreenIsLocked"] as? Bool ?? (session == nil)
    print(w.id, Int(w.frame.width), Int(w.frame.height), w.onscreen ? 1 : 0, front, idle, locked ? 1 : 0)
case "cap":
    let im = capture(window().id)
    guard let png = NSBitmapImageRep(cgImage: im).representation(using: .png, properties: [:]) else { die("encode failed") }
    try png.write(to: URL(fileURLWithPath: a[2]))
case "ocr":
    for (n, (r, c)) in regions(load(a[2]), num(3)).enumerated() {
        let q = VNRecognizeTextRequest()
        q.recognitionLevel = .accurate
        q.usesLanguageCorrection = false
        q.recognitionLanguages = ["zh-Hans", "en-US"]
        try VNImageRequestHandler(cgImage: c).perform([q])
        for o in (q.results ?? []).sorted(by: { $0.boundingBox.maxY > $1.boundingBox.maxY }) {
            let b = o.boundingBox
            let t = (o.topCandidates(1).first?.string ?? "").replacingOccurrences(of: "\t", with: " ")
            print("\(n)\t\(Int(r.minX + b.midX * r.width))\t\(Int(r.minY + (1 - b.midY) * r.height))\t\(t)")
        }
    }
case "windows":
    for w in others(a.count > 2) { print(w.id, Int(w.frame.width), Int(w.frame.height)) }
case "wcap":
    guard let w = others(true).first(where: { Double($0.id) == num(2) }) else { die("window is gone") }
    guard let png = NSBitmapImageRep(cgImage: capture(w.id)).representation(using: .png, properties: [:]) else { die("encode failed") }
    try png.write(to: URL(fileURLWithPath: a[3]))
case "audio":
    if a.count == 4 {
        setStandard(kAudioHardwarePropertyDefaultInputDevice, a[2])
        setStandard(kAudioHardwarePropertyDefaultOutputDevice, a[3])
    }
    print(standard(kAudioHardwarePropertyDefaultInputDevice) + "\t" + standard(kAudioHardwarePropertyDefaultOutputDevice))
case "using":  // which microphone and speaker WeChat has open right now
    func ids(_ o: AudioObjectID, _ sel: AudioObjectPropertySelector, _ scope: AudioObjectPropertyScope) -> [UInt32] {
        var at = AudioObjectPropertyAddress(mSelector: sel, mScope: scope, mElement: kAudioObjectPropertyElementMain), n = UInt32(0)
        guard AudioObjectGetPropertyDataSize(o, &at, 0, nil, &n) == noErr, n >= 4 else { return [] }
        var v = [UInt32](repeating: 0, count: Int(n) / 4)
        return AudioObjectGetPropertyData(o, &at, 0, nil, &n, &v) == noErr ? v : []
    }
    let all = kAudioObjectPropertyScopeGlobal
    for p in ids(system, kAudioHardwarePropertyProcessObjectList, all) where ids(p, kAudioProcessPropertyPID, all).first == UInt32(pid) {
        for (name, run, scope) in [("mic", kAudioProcessPropertyIsRunningInput, kAudioObjectPropertyScopeInput),
                                   ("speaker", kAudioProcessPropertyIsRunningOutput, kAudioObjectPropertyScopeOutput)]
            where ids(p, run, all).first == 1 {
            for d in ids(p, kAudioProcessPropertyDevices, scope) { print(name + "\t" + uid(d)) }
        }
    }
case "click":
    click(window(), num(2), num(3))
case "wclick":
    guard let w = others().first(where: { Double($0.id) == num(2) }) else { die("window is gone") }
    click(w, num(3), num(4))
case "scroll":
    let w = window()
    let e = CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 1, wheel1: Int32(num(4)), wheel2: 0, wheel3: 0)!
    e.location = CGPoint(x: w.frame.minX + num(2), y: w.frame.minY + num(3))
    place(e, w, num(2), num(3))
    send(e)
case "key":
    key(UInt16(num(2)), a.contains("cmd") ? .maskCommand : [])
case "type":
    let text = String(decoding: FileHandle.standardInput.readDataToEndOfFile(), as: UTF8.self)
    if text.contains(where: \.isNewline) { die("newline refused: it could send early") }
    var chunk: [UInt16] = []
    func flush() {
        for down in [true, false] where !chunk.isEmpty {
            let e = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: down)!
            e.flags = []
            e.keyboardSetUnicodeString(stringLength: chunk.count, unicodeString: chunk)
            send(e)
        }
        chunk = []
        usleep(15_000)
    }
    for ch in text {
        let u = Array(String(ch).utf16)
        if chunk.count + u.count > 16 { flush() }
        chunk += u
    }
    flush()
case "paste":
    let file = URL(fileURLWithPath: a[2])
    guard let data = try? Data(contentsOf: file) else { die("cannot read file") }
    let board = NSPasteboard.general
    let saved = (board.pasteboardItems ?? []).map { old -> NSPasteboardItem in
        let copy = NSPasteboardItem()
        for t in old.types { if let d = old.data(forType: t) { copy.setData(d, forType: t) } }
        return copy
    }
    board.clearContents()
    if file.pathExtension == "png" { board.setData(data, forType: .png) } else { board.writeObjects([file as NSURL]) }
    let mine = board.changeCount
    key(9, .maskCommand)
    usleep(1_200_000)
    if board.changeCount == mine {  // the owner has not copied something else meanwhile
        board.clearContents()
        if !saved.isEmpty { board.writeObjects(saved) }
    }
case "differs":
    let k = Double(load(a[2]).width) / num(4)
    let r = CGRect(x: num(5) * k, y: num(6) * k, width: num(7) * k, height: num(8) * k)
    guard let p = load(a[2]).cropping(to: r), let q = load(a[3]).cropping(to: r) else { die("region outside window") }
    print(zip(pixels(p), pixels(q)).reduce(0) { $0 + (abs(Int($1.0) - Int($1.1)) > 40 ? 1 : 0) })
case "front":
    guard let t = NSRunningApplication.runningApplications(withBundleIdentifier: a[2]).first else { die("not running") }
    let c = NSWorkspace.OpenConfiguration()
    c.activates = true
    let done = DispatchSemaphore(value: 0)
    if let u = t.bundleURL { NSWorkspace.shared.openApplication(at: u, configuration: c) { _, _ in done.signal() } }
    _ = done.wait(timeout: .now() + 3)
case "commit":
    let was = regions(load(a[2]), num(3)).map { pixels($0.1) }
    let now = regions(capture(window().id), num(3)).map { pixels($0.1) }
    // N: pixels that may differ in the last region. The caret beside a picture is as tall as the picture.
    let loose = (a.count - 4) % 4 == 1 ? Int(num(a.count - 1)) : 400
    for (i, (p, q)) in zip(was, now).enumerated() {
        // A blinking caret may differ; a changed name or text may not.
        let d = p.count == q.count ? zip(p, q).reduce(0) { $0 + (abs(Int($1.0) - Int($1.1)) > 40 ? 1 : 0) } : Int.max
        if d > (i == was.count - 1 ? loose : 400) || was.isEmpty { die("changed") }
    }
    key(36)
default:
    exit(2)
}
