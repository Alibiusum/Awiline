// PID-scoped capture: no application title, screen region, or backend identity lookup.
import Foundation
import AppKit
import ScreenCaptureKit
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

@main struct WindowCapture {
    static func main() async {
        _ = NSApplication.shared // Initialize WindowServer services for this command-line process.
        do {
            guard CommandLine.arguments.count == 3, let pid = Int32(CommandLine.arguments[1]) else {
                throw NSError(domain: "capture", code: 1, userInfo: [NSLocalizedDescriptionKey:"usage: capture PID output.png"])
            }
            guard CGPreflightScreenCaptureAccess() else {
                throw NSError(domain: "capture", code: 2, userInfo: [NSLocalizedDescriptionKey:"Screen Recording permission unavailable"])
            }
            let all = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
            let windows = all.windows.filter { $0.owningApplication?.processID == pid && $0.frame.width >= 64 && $0.frame.height >= 64 }
            guard let window = windows.sorted(by: {
                if $0.isOnScreen != $1.isOnScreen { return $0.isOnScreen }
                return $0.frame.width * $0.frame.height > $1.frame.width * $1.frame.height
            }).first else {
                throw NSError(domain:"capture", code:3,userInfo:[NSLocalizedDescriptionKey:"No eligible window for requested PID"])
            }
            guard window.isOnScreen else {
                throw NSError(domain:"capture",code:6,userInfo:[NSLocalizedDescriptionKey:"Window is on another Space or hidden; offscreen Wine surfaces are not a reliable oracle"])
            }
            let filter = SCContentFilter(desktopIndependentWindow: window)
            let config = SCStreamConfiguration()
            config.showsCursor = false
            config.ignoreShadowsSingleWindow = true
            config.captureResolution = .best
            config.width = Int(filter.contentRect.width * CGFloat(filter.pointPixelScale))
            config.height = Int(filter.contentRect.height * CGFloat(filter.pointPixelScale))
            let captured = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
            guard let ctx = CGContext(data:nil,width:captured.width,height:captured.height,bitsPerComponent:8,
                bytesPerRow:captured.width*4,space:srgb,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue),
                  let destination = CGImageDestinationCreateWithURL(URL(fileURLWithPath:CommandLine.arguments[2]) as CFURL, UTType.png.identifier as CFString,1,nil) else {
                throw NSError(domain:"capture",code:4)
            }
            ctx.draw(captured,in:CGRect(x:0,y:0,width:captured.width,height:captured.height))
            CGImageDestinationAddImage(destination,ctx.makeImage()!,nil)
            guard CGImageDestinationFinalize(destination) else { throw NSError(domain:"capture",code:5) }
            let result:[String:Any] = ["capture_available":true,"pid":pid,"window_id":window.windowID,
                "window_count":windows.count,"width":captured.width,"height":captured.height,
                "point_pixel_scale":filter.pointPixelScale,"window_points":[window.frame.width,window.frame.height],
                "on_screen":window.isOnScreen,
                "source_colorspace":captured.colorSpace?.name as String? ?? "unknown",
                "colorspace":"sRGB","method":"ScreenCaptureKit desktopIndependentWindow","shadows":false,"cursor":false]
            let data = try JSONSerialization.data(withJSONObject:result,options:[.sortedKeys])
            print(String(data:data,encoding:.utf8)!)
        } catch {
            let data = try! JSONSerialization.data(withJSONObject:["capture_available":false,"error":String(describing:error)])
            print(String(data:data,encoding:.utf8)!)
            exit(1)
        }
    }
}
