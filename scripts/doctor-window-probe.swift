import Foundation
import CoreGraphics

// Precompiled, PID-scoped equivalent of the development-only Swift probe.
guard CommandLine.arguments.count == 2, let pid = Int32(CommandLine.arguments[1]), pid > 0 else {
    fputs("usage: doctor-window-probe PID\n", stderr)
    exit(2)
}
let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
let mine = all.filter { ($0[kCGWindowOwnerPID as String] as? Int32) == pid }
let names = mine.compactMap { $0[kCGWindowName as String] as? String }
let visible = mine.contains { item in
    let bounds = item[kCGWindowBounds as String] as? [String: Any] ?? [:]
    return (bounds["Width"] as? Int ?? 0) > 100 && (bounds["Height"] as? Int ?? 0) > 100
}
let data = try JSONSerialization.data(withJSONObject: ["observed": !mine.isEmpty, "visible": visible, "titles": names], options: [.sortedKeys])
print(String(decoding: data, as: UTF8.self))
