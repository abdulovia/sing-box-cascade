// qrcode.swift — a QR code as PNG through CoreImage (macOS, no dependencies). Run: swift qrcode.swift OUT.png [LINKS_FILE N]
// Without input files the text comes from stdin. With LINKS_FILE the N-th (from 0) line starting with vless:// is taken —
// so that addresses and keys never reach the argv/stdin of Ansible templates.
import Foundation
import CoreImage
import CoreImage.CIFilterBuiltins
import ImageIO

let args = CommandLine.arguments
let outPath = args.count > 1 ? args[1] : "qr.png"
var text = ""
if args.count > 3, let content = try? String(contentsOfFile: args[2], encoding: .utf8) {
    let links = content.split(separator: "\n").map(String.init).filter { $0.hasPrefix("vless://") }
    guard let n = Int(args[3]), n >= 0, n < links.count else { fputs("qrcode: no vless link with index \(args[3])\n", stderr); exit(2) }
    text = links[n]
} else {
    text = String(data: FileHandle.standardInput.readDataToEndOfFile(), encoding: .utf8) ?? ""
}
let filter = CIFilter.qrCodeGenerator()
filter.message = Data(text.utf8)
filter.correctionLevel = "M"
guard let image = filter.outputImage else { fputs("qr: generate failed\n", stderr); exit(2) }
let ci = CIContext(options: nil)
guard let small = ci.createCGImage(image, from: image.extent) else { exit(3) }
let w = small.width, h = small.height
guard let bmp = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { exit(3) }
bmp.draw(small, in: CGRect(x: 0, y: 0, width: w, height: h))
guard let px = bmp.data?.bindMemory(to: UInt8.self, capacity: w * h * 4) else { exit(3) }
let module: CGFloat = 8, margin: CGFloat = 4
let size = Int((CGFloat(w) + 2 * margin) * module)
guard let out = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: size * 4,
                          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { exit(3) }
out.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
out.fill(CGRect(x: 0, y: 0, width: size, height: size))
out.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: 1))
for y in 0..<h {
    for x in 0..<w {
        let idx = (y * w + x) * 4
        if px[idx] < 128 {
            out.fill(CGRect(x: (CGFloat(x) + margin) * module, y: (CGFloat(h - 1 - y) + margin) * module, width: module, height: module))
        }
    }
}
guard let dst = CGImageDestinationCreateWithURL(URL(fileURLWithPath: outPath) as CFURL, "public.png" as CFString, 1, nil) else { exit(4) }
CGImageDestinationAddImage(dst, out.makeImage()!, nil)
exit(CGImageDestinationFinalize(dst) ? 0 : 4)
