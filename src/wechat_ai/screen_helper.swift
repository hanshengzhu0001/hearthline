// click X Y            one left click, in screen points
// ocr IMAGE            print recognised text, top to bottom
import CoreGraphics
import Foundation
import ImageIO
import Vision

let a = CommandLine.arguments
switch a.count > 1 ? a[1] : "" {
case "click":
    let p = CGPoint(x: Double(a[2])!, y: Double(a[3])!)
    for t in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] {
        CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left)!.post(tap: .cghidEventTap)
        usleep(80_000)
    }
case "ocr":
    let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, nil)!
    let r = VNRecognizeTextRequest()
    r.recognitionLevel = .accurate
    r.usesLanguageCorrection = false
    r.recognitionLanguages = ["zh-Hans", "en-US"]
    try VNImageRequestHandler(cgImage: CGImageSourceCreateImageAtIndex(src, 0, nil)!).perform([r])
    for o in (r.results ?? []).sorted(by: { $0.boundingBox.maxY > $1.boundingBox.maxY }) { print(o.topCandidates(1).first?.string ?? "") }
default:
    exit(2)
}
