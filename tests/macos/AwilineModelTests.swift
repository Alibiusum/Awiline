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

        let second = try GameEntry(executableURL: URL(fileURLWithPath: "/tmp/Second.exe"))
        try store.saveLibrary([game, second])
        try expect(store.loadLibrary().count == 2, "library must retain multiple games after restart")
        defaults.removeObject(forKey: "libraryGames")
        try expect(store.loadLibrary() == [game], "single-game preferences must migrate without losing identity")
        let recoveredJSON = #"{"id":"11111111-1111-1111-1111-111111111111","name":"TrackMania","executablePath":"/tmp/TmForever.exe","bottleID":"trackmania-official","launchKind":"product","available":true}"#
        let recovered = try JSONDecoder().decode(GameEntry.self, from: Data(recoveredJSON.utf8))
        try expect(LaunchConfiguration.bottleID(for: recovered) == "trackmania-official", "recovery must reuse the existing external bottle")
        let merged = GameLibrary.merging(saved: [game], discovered: [game, second])
        try expect(merged.count == 2 && merged.first?.id == game.id, "discovery must deduplicate and preserve saved identities")
        var copyA = game
        var copyB = second
        copyA.appID = 123
        copyB.appID = 123
        try expect(GameLibrary.merging(saved: [copyA], discovered: [copyB]).count == 2,
                   "separate executable paths must retain their own routes even with the same AppID")
        var vanished = game
        vanished.bottleID = "known-bottle"
        vanished.launchKind = "product"
        vanished.available = true
        try expect(GameLibrary.merging(saved: [vanished], discovered: []).first?.available == false,
                   "disappeared recovery evidence must disable a stale launch route")
        var local = game
        local.id = UUID()
        local.launchKind = "local"
        let localMerge = GameLibrary.merging(saved: [game], discovered: [local])
        try expect(localMerge.first?.id == game.id && localMerge.first?.launchID == local.id,
                   "local launch identity must survive merging with a legacy UI identity")

        let snapshot = try JSONDecoder().decode(LibrarySnapshot.self, from: Data(#"{"repositoryRoot":"/tmp/Awiline","games":[],"environments":[],"steam":{"installed":false,"running":false,"prefixPath":"/tmp/prefix","components":{}},"warnings":[]}"#.utf8))
        try expect(snapshot.games.isEmpty && !snapshot.steam.installed, "snapshot must decode honest empty state")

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
        try expect(LaunchStatus.productEvent(#"{"event":"finished","status":"launch_unverified"}"#)?.rawValue == "Launch unverified",
                   "a completed baseline without oracle must remain unverified")
        try expect(LaunchStatus.completed(exitCode: 0, previous: .launchUnverified) == .launchUnverified,
                   "exit zero must not overwrite the final uncertainty event")
        try expect(LaunchStatus.productEvent(#"{"event":"finished","status":"verified_launch"}"#)?.rawValue == "Verified launch",
                   "a current exact oracle should have a separate scoped verified result")
        try expect(LaunchStatus.completed(exitCode: 0, previous: .verifiedLaunch) == .verifiedLaunch,
                   "exit zero must preserve the scoped verified result")
        try expect(LaunchStatus.completed(exitCode: 23, previous: .launching) == .needsUser,
                   "input refusal needs user action, not an internal error")
        let unverifiedResult = CLIProcessResult(exitCode: 0,
            standardOutput: #"{"event":"finished","status":"launch_unverified","next_step":"Read report","report":"/tmp/record.json"}"#,
            standardError: "")
        try expect(unverifiedResult.productMessage == "Read report", "next step should reach the UI")
        try expect(unverifiedResult.productReport == "/tmp/record.json", "the actual report path should reach the UI")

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
        let completeCapture = try BoundedOutputCapture.complete(capture)
        try expect(completeCapture.utf8.count == 2_000_000,
                   "snapshot protocol responses must remain complete beyond the diagnostic tail limit")
        do {
            _ = try BoundedOutputCapture.complete(capture, limit: 100)
            throw TestFailure.failed("oversized protocol response must be rejected explicitly")
        } catch AwilineCLIError.responseTooLarge { }

        try expect(CLIProcessResult(exitCode: 130, standardOutput: "", standardError: "ordinary Wine warnings").diagnosticOutput.isEmpty,
                   "a user cancellation must not present ordinary Wine warnings as a failure")
        try expect(CLIProcessResult(exitCode: 0, standardOutput: "", standardError: "ordinary Wine warnings").diagnosticOutput.isEmpty,
                   "a successful session must not present routine warnings as a failure")
        try expect(CLIProcessResult(exitCode: 20, standardOutput: "", standardError: "real failure details").diagnosticOutput == "real failure details",
                   "failed launches must retain their diagnostic details")

        let fakeCLI = FileManager.default.temporaryDirectory.appendingPathComponent("awiline-fake-\(UUID().uuidString)")
        try Data("#!/bin/sh\nsleep 5\n".utf8).write(to: fakeCLI)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: fakeCLI.path)
        defer { try? FileManager.default.removeItem(at: fakeCLI) }
        let runner = AwilineCLI(executableURL: fakeCLI)
        var cancelled = false
        runner.launch(game: game, onStarted: {}, onProgress: { _ in }) { result in
            if case .success(let response) = result { cancelled = response.exitCode == 130 }
        }
        runner.cancel()
        let deadline = Date().addingTimeInterval(3)
        while !cancelled && Date() < deadline { RunLoop.current.run(until: Date().addingTimeInterval(0.02)) }
        try expect(cancelled, "immediate cancellation must survive the queue-before-process race")
        print("AwilineModelTests: PASS")
    }
}
