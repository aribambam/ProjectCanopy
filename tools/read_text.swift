// Reads the text in a photo with Apple's Vision framework, on this Mac (2026-11-22). Used by the dashboard's
// "Scan IC" (canopy.reports.ic_scan): nothing leaves the machine. Prints a JSON list of lines:
// {text, conf, x, y, w, h, ratio}, with x, y the top-left corner as a share of the image (y from the top).
//
//   read_text <image> [up|right|down|left]
//
// Compiled on first use by ic_scan.py into data/bin/read_text.
import Foundation
import ImageIO
import Vision

let args = CommandLine.arguments
guard args.count >= 2,
      let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: args[1]) as CFURL, nil),
      let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
    FileHandle.standardError.write("cannot read image\n".data(using: .utf8)!)
    exit(2)
}
let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any]
let exif = (props?[kCGImagePropertyOrientation] as? UInt32).flatMap { CGImagePropertyOrientation(rawValue: $0) } ?? .up
let turn: [String: CGImagePropertyOrientation] = ["up": exif, "right": .right, "down": .down, "left": .left]
let orientation = turn[args.count > 2 ? args[2] : "up"] ?? exif

let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
do {
    try VNImageRequestHandler(cgImage: img, orientation: orientation, options: [:]).perform([req])
} catch {
    FileHandle.standardError.write("vision failed: \(error)\n".data(using: .utf8)!)
    exit(3)
}
// the image as the reader saw it: a quarter turn swaps width and height
let sideways = [.left, .right, .leftMirrored, .rightMirrored].contains(orientation)
let (iw, ih) = sideways ? (Double(img.height), Double(img.width)) : (Double(img.width), Double(img.height))
var out: [[String: Any]] = []
for r in req.results ?? [] {
    guard let c = r.topCandidates(1).first else { continue }
    let b = r.boundingBox
    // ratio: the line's width over its height in pixels; a line read the right way up is long and flat
    out.append(["text": c.string, "conf": Double(c.confidence), "x": Double(b.minX), "y": Double(1 - b.maxY),
                "w": Double(b.width), "h": Double(b.height), "ratio": Double(b.width) * iw / max(Double(b.height) * ih, 1)])
}
FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: out))
