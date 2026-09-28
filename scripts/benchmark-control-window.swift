// Benchmark infrastructure: a native control, never a held-out application.
import AppKit
import ScreenCaptureKit
import CoreGraphics

func writeJSON(_ data: [String: Any], to path: String? = nil) throws {
    let bytes = try JSONSerialization.data(withJSONObject: data, options: [.sortedKeys])
    if let path = path { try bytes.write(to: URL(fileURLWithPath: path), options: .atomic) }
    else { print(String(data: bytes, encoding: .utf8)!) }
}

final class ControlView: NSView {
    override var isFlipped: Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        let colors = [NSColor(srgbRed:1,green:0,blue:0,alpha:1),
                      NSColor(srgbRed:0,green:1,blue:0,alpha:1),
                      NSColor(srgbRed:0,green:0,blue:1,alpha:1), NSColor.white]
        for index in 0..<4 {
            colors[index].setFill()
            NSRect(x:CGFloat(index % 2)*160, y:CGFloat(index / 2)*120, width:160, height:120).fill()
        }
    }
}

let args = CommandLine.arguments
let application = NSApplication.shared
if args.count == 2 && args[1] == "--status" {
    var available = false
    if #available(macOS 14.0, *) { available = true }
    try writeJSON(["screen_recording":CGPreflightScreenCaptureAccess(), "screen_capture_kit":available])
    exit(0)
}
guard args.count == 3 && args[1] == "--control" else { exit(2) }
application.setActivationPolicy(.accessory)
let window = NSWindow(contentRect:NSRect(x:100,y:100,width:320,height:240),
                      styleMask:.borderless,backing:.buffered,defer:false)
window.colorSpace = .sRGB
window.hasShadow = false
window.isOpaque = true
window.collectionBehavior = [.moveToActiveSpace]
window.level = .floating
window.contentView = ControlView(frame:NSRect(x:0,y:0,width:320,height:240))
window.makeKeyAndOrderFront(nil)
application.activate(ignoringOtherApps:true)
window.displayIfNeeded()
Timer.scheduledTimer(withTimeInterval:0.25,repeats:false) { _ in
    do { try writeJSON(["pid":ProcessInfo.processInfo.processIdentifier,"geometry":[320,240],
                        "content":"sRGB red green blue white quadrants"], to:args[2]) }
    catch { application.terminate(nil) }
}
Timer.scheduledTimer(withTimeInterval:20,repeats:false) { _ in application.terminate(nil) }
application.run()
