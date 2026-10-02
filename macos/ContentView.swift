import AppKit
import SwiftUI
import UniformTypeIdentifiers

@MainActor
final class LibraryViewModel: ObservableObject {
    @Published private(set) var game: GameEntry?
    @Published private(set) var status: LaunchStatus = .ready
    @Published var presentedError: String?

    private let store: GameStore
    private let cli: AwilineCLI

    init(store: GameStore = GameStore(), cli: AwilineCLI = AwilineCLI()) {
        self.store = store
        self.cli = cli
        self.game = store.load()
    }

    var canLaunch: Bool {
        game != nil && !status.isBusy
    }

    func chooseGame() {
        guard !status.isBusy else { return }
        let panel = NSOpenPanel()
        panel.title = "Add a Windows game"
        panel.message = "Choose a Windows executable to add to your Awiline library."
        panel.prompt = "Add Game"
        panel.allowedContentTypes = [UTType(filenameExtension: "exe")!]
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = false

        guard panel.runModal() == .OK, let selectedURL = panel.url else {
            return
        }

        do {
            let selectedGame = try GameEntry(executableURL: selectedURL)
            try cli.register(game: selectedGame)
            try store.save(selectedGame)
            game = selectedGame
            status = .ready
        } catch {
            status = .error
            presentedError = "That file could not be added. Choose a Windows .exe file."
        }
    }

    func cancel() { cli.cancel() }

    func launch() {
        guard let game else { return }
        guard FileManager.default.isReadableFile(atPath: game.executablePath) else {
            status = .error
            presentedError = "The selected Windows executable can no longer be found."
            return
        }

        status = .launching
        cli.launch(
            game: game,
            onStarted: { [weak self] in
                self?.status = .launching
            },
            onProgress: { [weak self] status in self?.status = status },
            completion: { [weak self] result in
                guard let self else { return }
                switch result {
                case .success(let processResult) where processResult.exitCode == 0:
                    if ![.repairedProgressed, .repairedLaunched].contains(self.status) {
                        self.status = .launched
                    }
                case .success(let processResult):
                    if processResult.exitCode == 20 {
                        self.status = .compatibilityProblem
                        self.presentedError = "Awiline could not find a safe repair for this game's compatibility problem."
                    } else if processResult.exitCode == 22 {
                        self.presentedError = self.status == .steamSignInRequired
                            ? "Sign in in the official Steam window, then click Launch again."
                            : "The managed Steam environment needs setup or could not finish starting. Developer details are available in the launch receipt."
                    } else if processResult.exitCode == 130 {
                        self.status = .ready
                    } else {
                        self.status = .error
                        self.presentedError = "Awiline could not complete the launch. Diagnostic details are available in the developer logs."
                    }
                case .failure(let error):
                    self.status = .error
                    self.presentedError = error.localizedDescription
                }
            }
        )
    }
}

struct ContentView: View {
    @ObservedObject var viewModel: LibraryViewModel

    private let accent = Color(red: 0.96, green: 0.56, blue: 0.18)

    var body: some View {
        ZStack {
            LinearGradient(
                colors: [
                    Color(red: 0.075, green: 0.082, blue: 0.105),
                    Color(red: 0.11, green: 0.09, blue: 0.08),
                ],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
            .ignoresSafeArea()

            VStack(spacing: 0) {
                header
                Divider().overlay(Color.white.opacity(0.08))

                Group {
                    if let game = viewModel.game {
                        library(game)
                    } else {
                        emptyLibrary
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .frame(minWidth: 760, minHeight: 500)
        .alert(
            "Launch problem",
            isPresented: Binding(
                get: { viewModel.presentedError != nil },
                set: { if !$0 { viewModel.presentedError = nil } }
            )
        ) {
            Button("OK", role: .cancel) { viewModel.presentedError = nil }
        } message: {
            Text(viewModel.presentedError ?? "Unknown error")
        }
    }

    private var header: some View {
        HStack(spacing: 14) {
            ZStack {
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .fill(accent.gradient)
                Image(systemName: "play.fill")
                    .font(.system(size: 17, weight: .bold))
                    .foregroundStyle(Color.black.opacity(0.78))
            }
            .frame(width: 42, height: 42)

            VStack(alignment: .leading, spacing: 2) {
                Text("Awiline")
                    .font(.system(size: 25, weight: .bold, design: .rounded))
                Text("Play Windows games on your Mac")
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.secondary)
            }

            Spacer()

            if viewModel.game != nil {
                Button(action: viewModel.chooseGame) {
                    Label("Add Game", systemImage: "plus")
                }
                .buttonStyle(.bordered)
                .controlSize(.large)
                .accessibilityIdentifier("addGameButton")
            }
        }
        .padding(.horizontal, 30)
        .padding(.vertical, 20)
    }

    private func library(_ game: GameEntry) -> some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(alignment: .firstTextBaseline) {
                Text("Library")
                    .font(.system(size: 22, weight: .semibold, design: .rounded))
                Spacer()
                Text("1 game")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(.secondary)
            }

            HStack(spacing: 22) {
                ZStack {
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .fill(
                            LinearGradient(
                                colors: [accent.opacity(0.92), Color(red: 0.56, green: 0.20, blue: 0.10)],
                                startPoint: .topLeading,
                                endPoint: .bottomTrailing
                            )
                        )
                    Image(systemName: "gamecontroller.fill")
                        .font(.system(size: 42, weight: .medium))
                        .foregroundStyle(Color.white.opacity(0.92))
                }
                .frame(width: 112, height: 112)
                .shadow(color: accent.opacity(0.24), radius: 20, y: 10)

                VStack(alignment: .leading, spacing: 10) {
                    Text(game.name)
                        .font(.system(size: 24, weight: .bold, design: .rounded))
                        .lineLimit(1)

                    Text(game.executablePath)
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                        .textSelection(.enabled)

                    statusBadge
                }

                Spacer(minLength: 20)

                if viewModel.status.isBusy {
                    Button("Cancel", action: viewModel.cancel)
                        .accessibilityIdentifier("cancelLaunchButton")
                }

                Button(action: viewModel.launch) {
                    Label("Launch", systemImage: "play.fill")
                        .frame(minWidth: 92)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .tint(accent)
                .foregroundStyle(Color.black.opacity(0.82))
                .disabled(!viewModel.canLaunch)
                .keyboardShortcut(.defaultAction)
                .accessibilityIdentifier("launchButton")
            }
            .padding(24)
            .background(
                RoundedRectangle(cornerRadius: 24, style: .continuous)
                    .fill(Color.white.opacity(0.055))
                    .overlay {
                        RoundedRectangle(cornerRadius: 24, style: .continuous)
                            .stroke(Color.white.opacity(0.09), lineWidth: 1)
                    }
            )

            Spacer()
        }
        .padding(30)
    }

    private var emptyLibrary: some View {
        VStack(spacing: 18) {
            ZStack {
                Circle()
                    .fill(accent.opacity(0.12))
                Image(systemName: "gamecontroller")
                    .font(.system(size: 42, weight: .medium))
                    .foregroundStyle(accent)
            }
            .frame(width: 96, height: 96)

            VStack(spacing: 7) {
                Text("No games added")
                    .font(.system(size: 25, weight: .bold, design: .rounded))
                Text("Add a Windows executable to start your library.")
                    .font(.system(size: 14))
                    .foregroundStyle(.secondary)
            }

            Button(action: viewModel.chooseGame) {
                Label("Add Game", systemImage: "plus")
                    .frame(minWidth: 110)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .tint(accent)
            .foregroundStyle(Color.black.opacity(0.82))
            .accessibilityIdentifier("addGameButton")
        }
        .padding(.bottom, 30)
    }

    private var statusBadge: some View {
        HStack(spacing: 7) {
            Circle()
                .fill(statusColor)
                .frame(width: 8, height: 8)
            Text(viewModel.status.rawValue)
                .font(.system(size: 12, weight: .semibold))
        }
        .padding(.horizontal, 11)
        .padding(.vertical, 6)
        .background(statusColor.opacity(0.12), in: Capsule())
        .foregroundStyle(statusColor)
        .accessibilityIdentifier("gameStatus")
    }

    private var statusColor: Color {
        switch viewModel.status {
        case .steamReady, .ready, .launched, .repairedProgressed, .repairedLaunched:
            return Color(red: 0.38, green: 0.83, blue: 0.58)
        case .steamSetupRequired, .steamStarting, .steamSignIn, .steamSignInRequired, .launching, .diagnosing, .repairing, .retrying:
            return Color(red: 0.98, green: 0.71, blue: 0.28)
        case .running, .repairedRunning:
            return Color(red: 0.36, green: 0.69, blue: 0.98)
        case .error, .compatibilityProblem:
            return Color(red: 0.98, green: 0.39, blue: 0.38)
        }
    }
}
