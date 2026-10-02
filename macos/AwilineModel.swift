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

    private enum CodingKeys: String, CodingKey { case id, name, executablePath }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        id = try values.decodeIfPresent(UUID.self, forKey: .id) ?? UUID()
        name = try values.decode(String.self, forKey: .name)
        executablePath = try values.decode(String.self, forKey: .executablePath)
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
        guard let game = try? JSONDecoder().decode(GameEntry.self, from: data) else { return nil }
        // Persist a missing legacy UUID once, before deriving a bottle identity.
        guard (try? save(game)) != nil else { return nil }
        return game
    }

    func save(_ game: GameEntry) throws {
        defaults.set(try JSONEncoder().encode(game), forKey: Self.key)
    }
}

enum LaunchStatus: String {
    case ready = "Ready"
    case steamSetupRequired = "Steam setup required"
    case steamStarting = "Starting Steam…"
    case steamSignIn = "Sign in in the Steam window…"
    case steamSignInRequired = "Sign in to Steam, then retry"
    case steamReady = "Steam ready"
    case launching = "Launching…"
    case running = "Running"
    case diagnosing = "Diagnosing…"
    case repairing = "Repairing…"
    case retrying = "Retrying…"
    case repairedRunning = "Repaired · running"
    case launched = "Launched"
    case repairedProgressed = "Repaired · progress observed"
    case repairedLaunched = "Repaired and launched"
    case compatibilityProblem = "Compatibility problem"
    case error = "Launch error"

    var isBusy: Bool {
        [.steamStarting, .steamSignIn, .steamReady, .launching, .running, .diagnosing, .repairing, .retrying, .repairedRunning].contains(self)
    }

    static func productEvent(_ line: String) -> LaunchStatus? {
        guard let data = line.data(using: .utf8),
              let event = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let phase = event["event"] as? String else { return nil }
        if phase == "finished" {
            switch event["status"] as? String {
            case "launched": return .launched
            case "repaired_progressed": return .repairedProgressed
            case "repaired_launched": return .repairedLaunched
            case "compatibility_problem": return .compatibilityProblem
            case "cancelled": return .ready
            case "steam_setup_required": return .steamSetupRequired
            case "steam_sign_in_required": return .steamSignInRequired
            default: return .error
            }
        }
        switch phase {
        case "steam_setup_required": return .steamSetupRequired
        case "steam_starting": return .steamStarting
        case "steam_sign_in_required": return .steamSignIn
        case "steam_ready": return .steamReady
        case "preparing", "launching": return .launching
        case "running": return .running
        case "diagnosing": return .diagnosing
        case "repairing", "promoting": return .repairing
        case "retrying": return .retrying
        case "repaired_running": return .repairedRunning
        default: return nil
        }
    }
}

enum LaunchConfiguration {
    static func bottleID(for game: GameEntry) -> String {
        "game-\(game.id.uuidString.lowercased())"
    }

    static func arguments(for game: GameEntry) -> [String] {
        [
            "launch",
            "--bottle",
            bottleID(for: game),
            "--cwd",
            game.executableURL.deletingLastPathComponent().path,
            game.executablePath,
        ]
    }
}
