import Foundation

private enum TestFailure: Error {
    case failed(String)
}

private func expect(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() {
        throw TestFailure.failed(message)
    }
}

@main
struct AwilineModelTests {
    static func main() throws {
        let executable = URL(fileURLWithPath: "/tmp/Demo Games/Awiline Smoke.exe")
        let game = try GameEntry(executableURL: executable)

        try expect(game.name == "Awiline Smoke", "game name should omit the .exe extension")
        try expect(game.executablePath == executable.path, "game should retain the absolute executable path")

        do {
            _ = try GameEntry(executableURL: URL(fileURLWithPath: "/tmp/not-a-game.txt"))
            throw TestFailure.failed("non-EXE files must be rejected")
        } catch GameEntryError.notWindowsExecutable {
            // Expected.
        }

        let suiteName = "dev.awiline.tests.\(UUID().uuidString)"
        guard let defaults = UserDefaults(suiteName: suiteName) else {
            throw TestFailure.failed("could not create isolated UserDefaults suite")
        }
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let store = GameStore(defaults: defaults)
        try store.save(game)
        try expect(store.load() == game, "saved game should round-trip through UserDefaults")

        let arguments = LaunchConfiguration.arguments(for: game)
        try expect(
            arguments == [
                "launch",
                "--bottle",
                "game-\(game.id.uuidString.lowercased())",
                "--cwd",
                "/tmp/Demo Games",
                "/tmp/Demo Games/Awiline Smoke.exe",
            ],
            "launch arguments must preserve spaces without shell interpolation"
        )

        let other = try GameEntry(executableURL: URL(fileURLWithPath: "/tmp/Other/Awiline Smoke.exe"))
        try expect(LaunchConfiguration.bottleID(for: game) != LaunchConfiguration.bottleID(for: other),
                   "same-name executables must get different bottles")
        try expect(LaunchConfiguration.bottleID(for: GameStore(defaults: defaults).load()!) == LaunchConfiguration.bottleID(for: game),
                   "saved UUID must preserve bottle identity after restart")
        defaults.set(Data(#"{"name":"Legacy","executablePath":"/tmp/Legacy.exe"}"#.utf8), forKey: "selectedGame")
        let legacy = store.load()
        try expect(legacy != nil, "legacy records without a UUID must migrate")
        try expect(GameStore(defaults: defaults).load()?.id == legacy?.id, "migration must persist its UUID once")

        let selected = try GameEntry(executableURL: URL(fileURLWithPath:
            "/tmp/Awiline/.awiline-dev/state/bottles/trackmania-official/prefix/drive_c/Program Files (x86)/TmNationsForever/TmForever.exe"))
        try expect(LaunchConfiguration.arguments(for: selected).first == "launch",
                   "every GUI card must use the product launch coordinator")

        try expect(LaunchStatus.productEvent(#"{"event":"diagnosing"}"#) == .diagnosing,
                   "Doctor phase should appear in the existing status badge")
        try expect(LaunchStatus.productEvent(#"{"event":"finished","status":"repaired_progressed"}"#) == .repairedProgressed,
                   "progress must not be presented as verified success")
        try expect(LaunchStatus.productEvent(#"{"event":"finished","status":"compatibility_problem"}"#) == .compatibilityProblem,
                   "compatibility and infrastructure failures must differ")
        try expect(LaunchStatus.productEvent("raw Wine error") == nil, "raw errors must not become UI status")

        try expect(LaunchStatus.productEvent(#"{"event":"steam_starting"}"#) == .steamStarting,
                   "Steam startup should be visible")
        try expect(LaunchStatus.productEvent(#"{"event":"finished","status":"steam_sign_in_required"}"#) == .steamSignInRequired,
                   "sign-in must remain in the official Steam UI")
        try expect(LaunchStatus.productEvent(#"{"event":"steam_setup_required"}"#) == .steamSetupRequired,
                   "missing runtime capabilities must surface safely")
        try expect(LaunchStatus.steamSignIn.isBusy && !LaunchStatus.steamSetupRequired.isBusy,
                   "pending sign-in waits; missing setup can be retried")

        var events = BoundedEventBuffer()
        let oversized = Data(repeating: 65, count: 2_000_000)
        try expect(events.append(oversized).isEmpty, "unterminated output must not emit a phase")
        try expect(events.pendingBytes <= 65_536, "unterminated output must have a fixed memory bound")
        try expect(events.append(Data("\n{\"event\":\"finished\",\"status\":\"compatibility_problem\"}\n".utf8)) == [.compatibilityProblem],
                   "a valid phase after oversized output must still be delivered")
        let capture = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try Data(repeating: 66, count: 2_000_000).write(to: capture)
        defer { try? FileManager.default.removeItem(at: capture) }
        let capturedTail = try BoundedOutputCapture.tail(capture)
        try expect(capturedTail.utf8.count <= 65_536,
                   "completed process output must be read with a fixed memory bound")
        print("AwilineModelTests: PASS")
    }
}
