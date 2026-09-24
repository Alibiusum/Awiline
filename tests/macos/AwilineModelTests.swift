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
                "run",
                "--bottle",
                "runtime-promotion-smoke",
                "--cwd",
                "/tmp/Demo Games",
                "/tmp/Demo Games/Awiline Smoke.exe",
            ],
            "launch arguments must preserve spaces without shell interpolation"
        )

        print("AwilineModelTests: PASS")
    }
}
