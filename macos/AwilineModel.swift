import Foundation

enum GameEntryError: Error { case notWindowsExecutable }

struct GameEntry: Codable, Equatable, Identifiable {
    var id: UUID
    var name: String
    var executablePath: String
    var bottleID: String?
    var launchKind: String?
    var launchID: UUID?
    var launchPath: String?
    var coverPath: String?
    var lastPlayed: String?
    var available: Bool?
    var environmentName: String?
    var diagnosticPath: String?
    var appID: Int?
    var lastOutcome: String?

    init(executableURL: URL, id: UUID = UUID()) throws {
        guard executableURL.pathExtension.caseInsensitiveCompare("exe") == .orderedSame else {
            throw GameEntryError.notWindowsExecutable
        }
        self.id = id
        self.name = executableURL.deletingPathExtension().lastPathComponent
        self.executablePath = executableURL.standardizedFileURL.path
    }

    var executableURL: URL { URL(fileURLWithPath: executablePath) }
    var isAvailable: Bool { available != false && FileManager.default.isReadableFile(atPath: executablePath) }
    var unavailableMessage: String {
        FileManager.default.isReadableFile(atPath: executablePath) ? "Маршрут запуска недоступен" : "Исходный файл не найден"
    }
    var historicalStatus: LaunchStatus? {
        switch lastOutcome {
        case "verified_launch": return .verifiedLaunch
        case "launch_unverified": return .launchUnverified
        case "needs_user": return .needsUser
        case "launched": return .launched
        case "compatibility_problem": return .compatibilityProblem
        case "internal_failure": return .error
        case "steam_setup_required": return .steamSetupRequired
        case "steam_sign_in_required": return .steamSignInRequired
        case "repaired_progressed", "awaiting_visual_confirmation": return .repairedProgressed
        default: return nil
        }
    }
    var identityKey: String { executableURL.resolvingSymlinksInPath().standardizedFileURL.path }

    private enum CodingKeys: String, CodingKey {
        case id, name, executablePath, bottleID, launchKind, launchID, launchPath, coverPath, lastPlayed,
             available, environmentName, diagnosticPath, appID, lastOutcome
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        id = try values.decodeIfPresent(UUID.self, forKey: .id) ?? UUID()
        name = try values.decode(String.self, forKey: .name)
        executablePath = try values.decode(String.self, forKey: .executablePath)
        bottleID = try values.decodeIfPresent(String.self, forKey: .bottleID)
        launchKind = try values.decodeIfPresent(String.self, forKey: .launchKind)
        launchID = try values.decodeIfPresent(UUID.self, forKey: .launchID)
        launchPath = try values.decodeIfPresent(String.self, forKey: .launchPath)
        coverPath = try values.decodeIfPresent(String.self, forKey: .coverPath)
        lastPlayed = try values.decodeIfPresent(String.self, forKey: .lastPlayed)
        available = try values.decodeIfPresent(Bool.self, forKey: .available)
        environmentName = try values.decodeIfPresent(String.self, forKey: .environmentName)
        diagnosticPath = try values.decodeIfPresent(String.self, forKey: .diagnosticPath)
        appID = try values.decodeIfPresent(Int.self, forKey: .appID)
        lastOutcome = try values.decodeIfPresent(String.self, forKey: .lastOutcome)
    }
}

enum GameLibrary {
    static func merging(saved: [GameEntry], discovered: [GameEntry]) -> [GameEntry] {
        let discoveredKeys = Set(discovered.map(\.identityKey))
        var result = saved.map { entry -> GameEntry in
            var entry = entry
            if entry.launchKind != nil && !discoveredKeys.contains(entry.identityKey) { entry.available = false }
            return entry
        }
        for var entry in discovered {
            if let index = result.firstIndex(where: { $0.identityKey == entry.identityKey }) {
                // Keep the saved UI identity and the most recent GUI launch timestamp.
                if entry.launchKind == "local" { entry.launchID = entry.id }
                entry.id = result[index].id
                if let previous = result[index].lastPlayed, previous > (entry.lastPlayed ?? "") {
                    entry.lastPlayed = previous
                    entry.lastOutcome = result[index].lastOutcome
                }
                result[index] = entry
            } else {
                result.append(entry)
            }
        }
        return result
    }
}

final class GameStore {
    private static let key = "selectedGame"
    private let defaults: UserDefaults
    init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    func load() -> GameEntry? {
        guard let data = defaults.data(forKey: Self.key),
              let game = try? JSONDecoder().decode(GameEntry.self, from: data) else { return nil }
        guard (try? save(game)) != nil else { return nil }
        return game
    }
    func save(_ game: GameEntry) throws { defaults.set(try JSONEncoder().encode(game), forKey: Self.key) }
    func loadLibrary() -> [GameEntry] {
        if let data = defaults.data(forKey: "libraryGames"),
           let games = try? JSONDecoder().decode([GameEntry].self, from: data) { return games }
        let games = load().map { [$0] } ?? []
        try? saveLibrary(games)
        return games
    }
    func saveLibrary(_ games: [GameEntry]) throws {
        defaults.set(try JSONEncoder().encode(games), forKey: "libraryGames")
    }
}

struct LibrarySnapshot: Decodable {
    let repositoryRoot: String
    let games: [GameEntry]
    let environments: [WindowsEnvironment]
    let steam: SteamState
    let warnings: [String]
    let setup: SetupSnapshot?
}

struct VerifiedGameSetup: Decodable {
    let appid: Int
    let name: String
    let installed: Bool
    let buildID: String?
    let verifiedBuild: Bool
    private enum CodingKeys: String, CodingKey {
        case appid, name, installed
        case buildID = "build_id", verifiedBuild = "verified_build"
    }
}

struct SetupSnapshot: Decodable {
    let mode: String
    let status: String
    let message: String?
    let runtimeReady: Bool
    let rosettaAvailable: Bool
    let game: VerifiedGameSetup?
    private enum CodingKeys: String, CodingKey {
        case mode, status, message, game
        case runtimeReady = "runtime_ready", rosettaAvailable = "rosetta_available"
    }
    var primaryAction: String? {
        guard mode == "standalone", runtimeReady, rosettaAvailable else { return nil }
        switch status {
        case "steam_not_installed": return "prepare-steam"
        case "steam_sign_in_required", "game_not_installed": return "install-verified-game"
        case "ready" where game?.installed == true && game?.appid == 5165210: return "launch-verified-game"
        default: return nil
        }
    }
    var shouldPoll: Bool {
        mode == "standalone" && ["steam_installing", "steam_sign_in_required", "game_installing"].contains(status)
    }
    var actionTitle: String {
        switch primaryAction {
        case "prepare-steam": return "Установить Steam"
        case "install-verified-game": return status == "steam_sign_in_required" ? "Продолжить в Steam" : "Установить демоверсию"
        case "launch-verified-game": return "Играть"
        default: return "Ожидание"
        }
    }
    var statusMessage: String {
        if let message, !message.isEmpty { return message }
        switch status {
        case "runtime_missing": return "Комплект среды неполон. Установите Awiline заново."
        case "rosetta_required": return "Для Windows-игры требуется Rosetta. macOS предложит установку."
        case "steam_not_installed": return "Начните с установки официального Windows Steam."
        case "steam_installing": return "Завершите установку в окне Steam."
        case "steam_sign_in_required": return "Войдите в аккаунт в официальном окне Steam и продолжите."
        case "game_not_installed": return "Установите бесплатную демоверсию через Steam."
        case "game_installing": return "Дождитесь завершения загрузки в Steam."
        case "ready": return "Демоверсия установлена и доступна для запуска."
        case "error": return "Подготовка не завершена. Обновите сведения и повторите попытку."
        default: return "Неизвестное состояние подготовки. Обновите сведения или установите Awiline заново."
        }
    }
}

struct WindowsEnvironment: Decodable, Identifiable {
    let id: String
    let runtime: String
    let state: String
    let prefixPath: String
    let components: [String: String]?
}

struct SteamState: Decodable {
    let installed: Bool
    let running: Bool
    let prefixPath: String
    let components: [String: String]?
    let version: String?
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
    case launchUnverified = "Launch unverified"
    case verifiedLaunch = "Verified launch"
    case needsUser = "User action required"
    case repairedProgressed = "Repaired · progress observed"
    case repairedLaunched = "Repaired and launched"
    case compatibilityProblem = "Compatibility problem"
    case error = "Launch error"

    var isBusy: Bool {
        [.steamStarting, .steamSignIn, .steamReady, .launching, .running, .diagnosing, .repairing, .retrying, .repairedRunning].contains(self)
    }

    static func completed(exitCode: Int32, previous: LaunchStatus) -> LaunchStatus {
        switch exitCode {
        case 0:
            return [.verifiedLaunch, .launchUnverified, .repairedProgressed, .repairedLaunched].contains(previous) ? previous : .launched
        case 130: return .ready
        case 20: return .compatibilityProblem
        case 23: return .needsUser
        case 22:
            return [.steamSetupRequired, .steamSignInRequired].contains(previous) ? previous : .steamSetupRequired
        default: return .error
        }
    }

    static func productEvent(_ line: String) -> LaunchStatus? {
        guard let data = line.data(using: .utf8),
              let event = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let phase = event["event"] as? String else { return nil }
        if phase == "finished" {
            switch event["status"] as? String {
            case "verified_launch": return .verifiedLaunch
            case "launch_unverified": return .launchUnverified
            case "needs_user": return .needsUser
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
        game.bottleID ?? "game-\(game.id.uuidString.lowercased())"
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
