import AppKit
import SwiftUI
import UniformTypeIdentifiers

@MainActor
final class LibraryViewModel: ObservableObject {
    @Published private(set) var games: [GameEntry]
    @Published private(set) var snapshot: LibrarySnapshot?
    @Published private(set) var statuses: [UUID: LaunchStatus] = [:]
    @Published private(set) var launchPhases: [LaunchStatus] = []
    @Published private(set) var activeGameID: UUID?
    @Published private(set) var isRefreshing = false
    @Published private(set) var operation: String?
    @Published var selectedID: UUID?
    @Published var showsLaunch = false
    @Published var presentedError: String?
    @Published private(set) var catalogError: String?
    @Published private(set) var lastDiagnostic = ""

    private let store: GameStore
    private let cli: AwilineCLI
    private let inventoryCLI = AwilineCLI()
    private let controlCLI = AwilineCLI()

    init(store: GameStore = GameStore(), cli: AwilineCLI = AwilineCLI()) {
        self.store = store
        self.cli = cli
        games = store.loadLibrary()
        selectedID = store.load()?.id ?? games.first?.id
        refresh()
    }

    var isBusy: Bool { activeGameID != nil || operation != nil }
    var activeGame: GameEntry? { games.first { $0.id == activeGameID } }
    var selectedGame: GameEntry? { games.first { $0.id == selectedID } }
    var recentGames: [GameEntry] {
        games.filter { $0.lastPlayed != nil }.sorted { ($0.lastPlayed ?? "") > ($1.lastPlayed ?? "") }
    }
    var repositoryURL: URL? { inventoryCLI.repositoryRoot }

    func status(for game: GameEntry) -> LaunchStatus { statuses[game.id] ?? game.historicalStatus ?? .ready }
    func canLaunch(_ game: GameEntry) -> Bool { game.isAvailable && !isBusy }
    func select(_ game: GameEntry) { selectedID = game.id; try? store.save(game) }

    func refresh() {
        guard !isRefreshing else { return }
        isRefreshing = true
        inventoryCLI.service("snapshot") { [weak self] result in
            guard let self else { return }
            self.isRefreshing = false
            do {
                let response = try result.get()
                guard response.exitCode == 0 else {
                    throw AwilineCLIError.processLaunchFailed("Не удалось прочитать библиотеку.")
                }
                let snapshot = try JSONDecoder().decode(LibrarySnapshot.self, from: Data(response.standardOutput.utf8))
                self.snapshot = snapshot
                self.games = GameLibrary.merging(saved: self.games, discovered: snapshot.games)
                try self.store.saveLibrary(self.games)
                if self.selectedID == nil { self.selectedID = self.games.first?.id }
                self.catalogError = nil
            } catch {
                self.catalogError = "Не удалось обновить библиотеку: \(error.localizedDescription)"
            }
        }
    }

    func chooseGame() {
        guard !isBusy else { return }
        let panel = NSOpenPanel()
        panel.title = "Добавить Windows-игру"
        panel.message = "Выберите EXE в отдельной папке приложения. Для нового файла выполняется одна ограниченная проверка без автоисправлений. Wine не изолирует приложение от файлов и сети Mac."
        panel.prompt = "Добавить"
        panel.allowedContentTypes = [UTType(filenameExtension: "exe")!]
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.begin { [weak self] response in
            guard response == .OK, let url = panel.url else { return }
            Task { @MainActor in self?.addGame(url) }
        }
    }

    private func addGame(_ url: URL) {
        guard !isBusy else { return }
        do {
            let game = try GameEntry(executableURL: url)
            if let existing = games.first(where: { $0.identityKey == game.identityKey }) {
                select(existing); return
            }
            operation = "Добавление игры…"
            controlCLI.register(game: game) { [weak self] result in
                guard let self else { return }
                self.operation = nil
                do {
                    let response = try result.get()
                    guard response.exitCode == 0 else {
                        throw AwilineCLIError.processLaunchFailed("Не удалось определить окружение игры.")
                    }
                    self.games.append(game)
                    try self.store.saveLibrary(self.games)
                    self.select(game)
                    self.refresh()
                } catch { self.presentedError = error.localizedDescription }
            }
        } catch { presentedError = "Выберите Windows-приложение с расширением .exe." }
    }

    func launch(_ game: GameEntry) {
        guard canLaunch(game) else { return }
        select(game)
        activeGameID = game.id
        statuses[game.id] = .launching
        lastDiagnostic = ""
        launchPhases = []
        showsLaunch = true
        cli.launch(game: game, onStarted: {}, onProgress: { [weak self] status in
            guard let self else { return }
            self.statuses[game.id] = status
            if self.launchPhases.last != status { self.launchPhases.append(status) }
        }) { [weak self] result in
            guard let self else { return }
            self.activeGameID = nil
            var finalStatus = self.statuses[game.id] ?? game.historicalStatus ?? .ready
            switch result {
            case .success(let response):
                self.lastDiagnostic = response.productMessage ?? response.diagnosticOutput
                finalStatus = .completed(exitCode: response.exitCode, previous: finalStatus)
                if let index = self.games.firstIndex(where: { $0.id == game.id }), let report = response.productReport {
                    self.games[index].diagnosticPath = report
                }
                if response.exitCode != 0 && response.exitCode != 130 && response.productMessage == nil {
                    self.lastDiagnostic = response.standardError.isEmpty ? "Подробности находятся в отчётах Awiline." : response.standardError
                }
            case .failure(let error):
                finalStatus = .error
                self.lastDiagnostic = error.localizedDescription
            }
            self.statuses[game.id] = finalStatus
            if let index = self.games.firstIndex(where: { $0.id == game.id }) {
                switch finalStatus {
                case .verifiedLaunch: self.games[index].lastOutcome = "verified_launch"
                case .launchUnverified: self.games[index].lastOutcome = "launch_unverified"
                case .needsUser: self.games[index].lastOutcome = "needs_user"
                case .launched, .repairedLaunched: self.games[index].lastOutcome = "launched"
                case .compatibilityProblem: self.games[index].lastOutcome = "compatibility_problem"
                case .error: self.games[index].lastOutcome = "internal_failure"
                case .repairedProgressed: self.games[index].lastOutcome = "repaired_progressed"
                case .steamSetupRequired: self.games[index].lastOutcome = "steam_setup_required"
                case .steamSignInRequired: self.games[index].lastOutcome = "steam_sign_in_required"
                default: self.games[index].lastOutcome = "cancelled"
                }
                try? self.store.saveLibrary(self.games)
            }
            self.refresh()
        }
        if let index = games.firstIndex(where: { $0.id == game.id }) {
            games[index].lastPlayed = ISO8601DateFormatter().string(from: Date())
            try? store.saveLibrary(games)
        }
    }

    func cancel() { cli.cancel() }

    func steamAction(start: Bool) {
        guard !isBusy else { return }
        operation = start ? "Запуск Windows Steam…" : "Завершение Windows Steam…"
        controlCLI.service(start ? "steam-start" : "steam-stop") { [weak self] result in
            guard let self else { return }
            self.operation = nil
            switch result {
            case .success(let response) where response.exitCode == 0: break
            case .success(let response):
                self.presentedError = start
                    ? "Steam не завершил запуск. Если открылось окно входа, войдите в аккаунт. \(response.standardError)"
                    : "Не удалось завершить Steam. Сначала закройте игры. \(response.standardError)"
            case .failure(let error): self.presentedError = error.localizedDescription
            }
            self.refresh()
        }
    }

    func createEnvironment(_ name: String) {
        guard !isBusy else { return }
        let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard name.range(of: "^[a-z0-9][a-z0-9-]{0,62}$", options: .regularExpression) != nil else {
            presentedError = "Используйте строчные латинские буквы, цифры и дефисы (до 63 символов)."; return
        }
        operation = "Создание окружения…"
        controlCLI.command(["bottle", "create", name]) { [weak self] result in
            guard let self else { return }
            self.operation = nil
            switch result {
            case .success(let response) where response.exitCode == 0: break
            case .success(let response): self.presentedError = "Не удалось создать окружение. \(response.standardError)"
            case .failure(let error): self.presentedError = error.localizedDescription
            }
            self.refresh()
        }
    }

    func reveal(_ path: String) {
        let url = URL(fileURLWithPath: path)
        guard FileManager.default.fileExists(atPath: url.path) else {
            presentedError = "Папка больше не найдена."; return
        }
        NSWorkspace.shared.open(url)
    }
}
