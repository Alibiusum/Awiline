import SwiftUI

struct GameDetailView: View {
    @ObservedObject var viewModel: LibraryViewModel
    let game: GameEntry
    let goBack: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 24) {
            Button(action: goBack) { Label("Назад к играм", systemImage: "arrow.left") }
                .buttonStyle(.plain).font(.system(size: 12)).foregroundStyle(AwilineTheme.secondary)
            GameArtwork(game: game).frame(height: 230).clipped().clipShape(RoundedRectangle(cornerRadius: 17))
                .overlay(alignment: .bottom) { LinearGradient(colors: [.clear, AwilineTheme.background.opacity(0.65)], startPoint: .top, endPoint: .bottom) }
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 11) {
                    Text(game.name).font(.system(size: 31, weight: .bold)).tracking(-0.5)
                    StatusLabel(title: game.isAvailable ? viewModel.status(for: game).title : game.unavailableMessage, color: game.isAvailable ? viewModel.status(for: game).color : AwilineTheme.error)
                }
                Spacer()
                if game.isAvailable {
                    Button { viewModel.launch(game) } label: { Label("Играть", systemImage: "play.fill") }
                        .buttonStyle(AwilineButtonStyle(primary: true)).disabled(!viewModel.canLaunch(game)).accessibilityIdentifier("launchButton")
                } else {
                    Button(action: viewModel.chooseGame) { Label("Добавить другую копию", systemImage: "folder") }
                        .buttonStyle(AwilineButtonStyle()).disabled(viewModel.isBusy)
                }
            }
            if !game.isAvailable {
                Label("Игра сохранена в библиотеке, но её файл или прежний маршрут запуска сейчас недоступен. Можно добавить другую установленную копию.", systemImage: "exclamationmark.circle")
                    .font(.system(size: 13)).foregroundStyle(AwilineTheme.error).padding(17).awilinePanel()
            }
            VStack(alignment: .leading, spacing: 17) {
                Text("Окружение и запуск").font(.headline)
                detailRow("Окружение", game.environmentName ?? game.bottleID ?? LaunchConfiguration.bottleID(for: game))
                detailRow("Файл игры", game.executablePath)
                if let appID = game.appID { detailRow("Steam App ID", String(appID)) }
                if let outcome = game.lastOutcome { detailRow("Последний результат", outcomeDescription(outcome)) }
                if let played = game.lastPlayed { detailRow("Последний запуск", formattedDate(played)) }
                Text("Запись о запуске не является оценкой совместимости. Результаты диагностики доступны в отчётах.")
                    .font(.system(size: 12)).foregroundStyle(AwilineTheme.secondary).lineSpacing(3)
                HStack {
                    if let report = game.diagnosticPath {
                        Button { viewModel.reveal(report) } label: { Label("Диагностика", systemImage: "doc.text.magnifyingglass") }.buttonStyle(AwilineButtonStyle())
                    }
                    if game.isAvailable {
                        Button { viewModel.reveal(game.executableURL.deletingLastPathComponent().path) } label: { Label("Папка игры", systemImage: "folder") }.buttonStyle(AwilineButtonStyle())
                    }
                }
            }.padding(22).awilinePanel()
        }
    }
    private func detailRow(_ title: String, _ value: String) -> some View {
        HStack(alignment: .top, spacing: 16) {
            Text(title).foregroundStyle(AwilineTheme.secondary).frame(width: 133, alignment: .leading)
            Text(value).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
        }.font(.system(size: 12))
    }
    private func outcomeDescription(_ outcome: String) -> String {
        switch outcome {
        case "verified_launch": return "Функциональная проверка профиля пройдена · см. область проверки в отчёте"
        case "launch_unverified": return "Проверка завершена · готовность не подтверждена"
        case "needs_user": return "Требуется действие пользователя"
        case "launched": return "Сеанс завершён"
        case "compatibility_problem": return "Зафиксирована ошибка"
        case "repaired_progressed", "awaiting_visual_confirmation": return "Есть прогресс · нужна проверка в игре"
        case "cancelled": return "Запуск отменён"
        default: return "См. отчёт диагностики"
        }
    }
    private func formattedDate(_ value: String) -> String {
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        guard let date = parser.date(from: value) ?? ISO8601DateFormatter().date(from: value) else { return value }
        return date.formatted(date: .abbreviated, time: .shortened)
    }
}

struct LaunchView: View {
    @ObservedObject var viewModel: LibraryViewModel
    var body: some View {
        let game = viewModel.activeGame ?? viewModel.selectedGame
        VStack(alignment: .leading, spacing: 22) {
            HStack {
                Text("Запуск игры").font(.system(size: 16, weight: .semibold))
                Spacer()
                if viewModel.activeGameID == nil { Button { viewModel.showsLaunch = false } label: { Image(systemName: "xmark") }.buttonStyle(.plain).help("Закрыть") }
            }
            if let game {
                HStack(spacing: 18) {
                    GameArtwork(game: game).frame(width: 126, height: 78).clipShape(RoundedRectangle(cornerRadius: 10))
                    VStack(alignment: .leading, spacing: 8) {
                        Text(game.name).font(.system(size: 18, weight: .semibold))
                        StatusLabel(title: viewModel.status(for: game).title, color: viewModel.status(for: game).color)
                    }
                    Spacer()
                }
                Divider().overlay(AwilineTheme.border)
                if viewModel.launchPhases.isEmpty {
                    Text("Ожидание событий запуска…").font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary)
                }
                ForEach(Array(viewModel.launchPhases.enumerated()), id: \.offset) { index, phase in
                    HStack(spacing: 10) {
                        Image(systemName: "circle.fill").font(.system(size: 7)).foregroundStyle(phase.color)
                        Text(phase.title).font(.system(size: 13))
                        Spacer()
                        if index == viewModel.launchPhases.count - 1 && viewModel.activeGameID != nil { ProgressView().controlSize(.small) }
                    }
                }
                if viewModel.activeGameID != nil {
                    ProgressView().progressViewStyle(.linear)
                    Text("Продолжительность зависит от игры и состояния окружения.")
                        .font(.system(size: 11)).foregroundStyle(AwilineTheme.secondary)
                }
                if !viewModel.lastDiagnostic.isEmpty {
                    ScrollView { Text(viewModel.lastDiagnostic).font(.system(size: 11, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }.frame(maxHeight: 100).padding(12).awilinePanel()
                }
            }
            HStack {
                if let path = game?.diagnosticPath {
                    Button { viewModel.reveal(path) } label: { Label("Отчёты", systemImage: "folder") }.buttonStyle(AwilineButtonStyle())
                }
                Spacer()
                if viewModel.activeGameID != nil {
                    Button("Остановить запуск", action: viewModel.cancel).buttonStyle(AwilineButtonStyle()).accessibilityIdentifier("cancelLaunchButton")
                } else {
                    Button("Закрыть") { viewModel.showsLaunch = false }.buttonStyle(AwilineButtonStyle(primary: true))
                }
            }
        }.padding(26).frame(width: 560).background(AwilineTheme.background).foregroundStyle(AwilineTheme.text)
            .interactiveDismissDisabled(viewModel.activeGameID != nil)
    }
}
