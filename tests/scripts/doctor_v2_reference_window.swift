// Independent native sRGB calibration window, never a Doctor candidate.
import AppKit
let app = NSApplication.shared
app.setActivationPolicy(.regular)
guard CommandLine.arguments.count == 2,
      let data = try? Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])),
      let raw = NSBitmapImageRep(data:data),
      let tagged = raw.retagging(with:NSColorSpace.sRGB) else { exit(2) }
let image = NSImage(size:NSSize(width:tagged.pixelsWide,height:tagged.pixelsHigh))
image.addRepresentation(tagged)
let window = NSWindow(contentRect:NSRect(x:100,y:100,width:300,height:300),styleMask:.borderless,backing:.buffered,defer:false)
window.colorSpace = .sRGB
window.hasShadow = false
let view = NSImageView(frame:NSRect(x:0,y:0,width:300,height:300))
view.image = image
view.imageScaling = .scaleAxesIndependently
window.contentView = view
window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps:true)
Timer.scheduledTimer(withTimeInterval:12,repeats:false) { _ in app.terminate(nil) }
app.run()
