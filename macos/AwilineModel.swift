import Foundation

enum GameEntryError: Error {
    case notWindowsExecutable
}

struct GameEntry: Codable, Equatable, Identifiable {
    let id: UUID
    let name: String
    let executablePath: String

    init(executableURL: URL, id: UUID = UUID()) throws {
        guard executableURL.pathExtension.caseInsensitiveCompare("exe") == .orderedSame else {
            throw GameEntryError.notWindowsExecutable
        }

        self.id = id
        self.name = executableURL.deletingPathExtension().lastPathComponent
        self.executablePath = executableURL.standardizedFileURL.path
    }

    var executableURL: URL {
        URL(fileURLWithPath: executablePath)
    }
}

final class GameStore {
    private static let key = "selectedGame"
    private let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    func load() -> GameEntry? {
        guard let data = defaults.data(forKey: Self.key) else {
            return nil
        }
        return try? JSONDecoder().decode(GameEntry.self, from: data)
    }

    func save(_ game: GameEntry) throws {
        defaults.set(try JSONEncoder().encode(game), forKey: Self.key)
    }
}

enum LaunchStatus: String {
    case ready = "Ready"
    case launching = "Launching…"
    case running = "Running"
    case error = "Error"
}

enum LaunchConfiguration {
    static let bottleID = "runtime-promotion-smoke"
    static let trackManiaBottleID = "trackmania-official"

    static func bottleID(for game: GameEntry) -> String {
        let officialExecutable = "/.awiline-dev/state/bottles/trackmania-official/prefix/drive_c/Program Files (x86)/TmNationsForever/TmForever.exe"
        return game.executablePath.hasSuffix(officialExecutable) ? trackManiaBottleID : bottleID
    }

    static func arguments(for game: GameEntry) -> [String] {
        [
            "run",
            "--bottle",
            bottleID(for: game),
            "--cwd",
            game.executableURL.deletingLastPathComponent().path,
            game.executablePath,
        ]
    }
}
