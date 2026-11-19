// Render terminal text (stdin) to a PNG that looks like a terminal window.
//   some-command | swift report/tools/term2png.swift out.png "$ the command"
import AppKit
let args = CommandLine.arguments
let out = args[1]; let title = args.count > 2 ? args[2] : ""
var text = ""; while let line = readLine(strippingNewline: false) { text += line }
if !title.isEmpty { text = title + "\n" + text }
let font = NSFont(name: "Menlo", size: 13)!
let lines = text.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
let cw = ("M" as NSString).size(withAttributes: [.font: font]).width
let lh: CGFloat = 17, pad: CGFloat = 16, bar: CGFloat = 26
let cols = min(max(lines.map { $0.count }.max() ?? 40, 40), 150)
let W = CGFloat(cols) * cw + pad * 2, H = CGFloat(lines.count) * lh + pad * 2 + bar
let scale: CGFloat = 2
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(W*scale), pixelsHigh: Int(H*scale), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
rep.size = NSSize(width: W, height: H)
NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
NSColor(calibratedRed: 0.12, green: 0.13, blue: 0.15, alpha: 1).setFill(); NSRect(x: 0, y: 0, width: W, height: H).fill()
NSColor(calibratedRed: 0.22, green: 0.23, blue: 0.26, alpha: 1).setFill(); NSRect(x: 0, y: H - bar, width: W, height: bar).fill()
for (i, c) in [NSColor.systemRed, .systemYellow, .systemGreen].enumerated() { c.setFill(); NSBezierPath(ovalIn: NSRect(x: 12 + CGFloat(i) * 18, y: H - bar + 8, width: 11, height: 11)).fill() }
for (i, l) in lines.enumerated() {
  let color: NSColor = (i == 0 && !title.isEmpty) ? NSColor(calibratedRed: 0.55, green: 0.85, blue: 0.55, alpha: 1) : NSColor(calibratedWhite: 0.9, alpha: 1)
  let s = l.count > 150 ? String(l.prefix(149)) + "…" : l
  (s as NSString).draw(at: NSPoint(x: pad, y: H - bar - pad - CGFloat(i + 1) * lh + 3), withAttributes: [.font: font, .foregroundColor: color])
}
NSGraphicsContext.restoreGraphicsState()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out))
