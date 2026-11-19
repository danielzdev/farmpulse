// Crop a PNG by pixels from the top-left corner:  swift crop.swift in.png out.png x y width height
import AppKit
let a = CommandLine.arguments
let src = NSBitmapImageRep(data: try! Data(contentsOf: URL(fileURLWithPath: a[1])))!
let r = CGRect(x: Int(a[3])!, y: Int(a[4])!, width: Int(a[5])!, height: Int(a[6])!)
let out = NSBitmapImageRep(cgImage: src.cgImage!.cropping(to: r)!)
try! out.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[2]))
