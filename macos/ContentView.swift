import AppKit
import SwiftUI

private enum Destination: String, CaseIterable, Identifiable {
    case home = "Главная", games = "Игры", steam = "Steam", environments = "Окружения", settings = "Настройки"
    var id: Self { self }
    var symbol: String {
        switch self {
        case .home: return "house"
        case .games: return "gamecontroller"
        case .steam: return "shippingbox"
        case .environments: return "square.stack.3d.up"
        case .settings: return "gearshape"
        }
    }
}

struct ContentView: View {
    @ObservedObject var viewModel: LibraryViewModel
    @State private var destination: Destination = .home
    @State private var detailID: UUID?
    @State private var search = ""
    @AppStorage("compactCards") private var compactCards = false
    @AppStorage("reduceAppMotion") private var reduceAppMotion = false
    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion

    var body: some View {
        HStack(spacing: 0) {
            sidebar
            Rectangle().fill(AwilineTheme.border).frame(width: 1)
            VStack(spacing: 0) {
                if let operation = viewModel.operation {
                    HStack(spacing: 10) { ProgressView().controlSize(.small); Text(operation).font(.system(size: 12)); Spacer() }
                        .padding(12).background(AwilineTheme.surface)
                }
                if let error = viewModel.catalogError {
                    HStack { Image(systemName: "exclamationmark.circle"); Text(error).font(.caption); Spacer(); Button("Повторить", action: viewModel.refresh) }
                        .padding(12).foregroundStyle(AwilineTheme.cyan)
                }
                ScrollView {
                    VStack(alignment: .leading, spacing: 25) {
                        if let id = detailID, let game = viewModel.games.first(where: { $0.id == id }) {
                            GameDetailView(viewModel: viewModel, game: game) { detailID = nil }
                        } else {
                            switch destination {
                            case .home: home
                            case .games: library
                            case .steam: steam
                            case .environments: EnvironmentsView(viewModel: viewModel)
                            case .settings: settings
                            }
                        }
                    }.padding(26).padding(.top, 12).frame(maxWidth: 1250, alignment: .leading)
                        .frame(maxWidth: .infinity)
                }
            }.frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .foregroundStyle(AwilineTheme.text)
        .background(AwilineTheme.background)
        .frame(minWidth: 880, minHeight: 580)
        .tint(AwilineTheme.blue)
        .animation(systemReduceMotion || reduceAppMotion ? nil : .easeInOut(duration: 0.16), value: destination)
        .alert("Awiline", isPresented: Binding(get: { viewModel.presentedError != nil }, set: { if !$0 { viewModel.presentedError = nil } })) {
            Button("Понятно", role: .cancel) { viewModel.presentedError = nil }
        } message: { Text(viewModel.presentedError ?? "") }
        .sheet(isPresented: $viewModel.showsLaunch) { LaunchView(viewModel: viewModel) }
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 26) {
            HStack(spacing: 8) {
                BrandIcon(size: 43)
                Text("Awiline").font(.system(size: 20, weight: .semibold))
                Text("BETA").font(.system(size: 8, weight: .bold)).tracking(0.5)
                    .padding(.horizontal, 5).padding(.vertical, 3).background(Color.white.opacity(0.07), in: Capsule())
                    .foregroundStyle(AwilineTheme.secondary)
            }.padding(.leading, 4).padding(.top, 31)

            VStack(spacing: 7) {
                ForEach(Destination.allCases) { item in
                    Button {
                        destination = item; detailID = nil
                    } label: {
                        HStack(spacing: 12) {
                            Image(systemName: item.symbol).font(.system(size: 16)).frame(width: 20)
                            Text(item.rawValue).font(.system(size: 13, weight: destination == item ? .semibold : .regular))
                            Spacer()
                        }.padding(.horizontal, 13).padding(.vertical, 12).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(destination == item ? .white : AwilineTheme.secondary)
                    .background {
                        if destination == item { RoundedRectangle(cornerRadius: 9).fill(AwilineTheme.blue.opacity(0.35)).overlay(RoundedRectangle(cornerRadius: 9).stroke(AwilineTheme.blue.opacity(0.3))) }
                    }
                    .accessibilityIdentifier("nav-\(item.id)")
                }
            }
            Spacer()
            if viewModel.activeGameID != nil {
                Button { viewModel.showsLaunch = true } label: {
                    HStack(spacing: 8) {
                        ProgressView().controlSize(.small)
                        Text("Текущий запуск").font(.system(size: 12))
                    }.padding(12).frame(maxWidth: .infinity).awilinePanel()
                }.buttonStyle(.plain)
            }
            VStack(alignment: .leading, spacing: 5) {
                HStack(spacing: 8) {
                    Circle().fill(viewModel.snapshot?.steam.installed == true ? AwilineTheme.cyan : AwilineTheme.secondary).frame(width: 8, height: 8)
                    Text("Среда Windows").font(.system(size: 12, weight: .medium))
                }
                Text(viewModel.snapshot.map { "\($0.environments.count) окружений" } ?? "Чтение данных…")
                    .font(.system(size: 11)).foregroundStyle(AwilineTheme.secondary).padding(.leading, 16)
            }.padding(13).frame(maxWidth: .infinity, alignment: .leading).awilinePanel()
        }.padding(.horizontal, 14).padding(.bottom, 18).frame(width: 198)
            .background(LinearGradient(colors: [AwilineTheme.sidebar, AwilineTheme.background], startPoint: .topLeading, endPoint: .bottomTrailing))
    }

    private var home: some View {
        VStack(alignment: .leading, spacing: 25) {
            hero
            if let setup = viewModel.snapshot?.setup, setup.mode == "standalone" { standaloneSetup(setup) }
            HStack {
                Text("Недавние игры").font(.system(size: 20, weight: .semibold))
                Spacer()
                Button { destination = .games } label: { HStack(spacing: 4) { Text("Все игры"); Image(systemName: "chevron.right").font(.system(size: 10, weight: .semibold)) } }
                    .buttonStyle(.plain).foregroundStyle(AwilineTheme.cyan).font(.system(size: 12))
            }
            if viewModel.recentGames.isEmpty {
                emptyState("Пока нет недавних запусков", subtitle: "Добавленные и восстановленные игры находятся в библиотеке.")
            } else { gameGrid(Array(viewModel.recentGames.prefix(5))) }
            HStack(spacing: 10) {
                Image(systemName: "externaldrive.badge.checkmark").foregroundStyle(AwilineTheme.cyan)
                Text("Ваши игры и окружения сохранены").font(.system(size: 12, weight: .medium))
                Spacer()
                Text("Wine · DXVK · MoltenVK").font(.system(size: 11)).foregroundStyle(AwilineTheme.secondary)
            }.padding(15).awilinePanel()
        }
    }

    private func standaloneSetup(_ setup: SetupSnapshot) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 12) {
                Image(systemName: "gamecontroller.fill").font(.title2).foregroundStyle(AwilineTheme.cyan)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Find The Needle Demo").font(.system(size: 18, weight: .semibold))
                    Text(setup.statusMessage).font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary)
                }
                Spacer()
            }
            Text("Проверенный профиль: Mac M2 · 16 ГБ · macOS 26.6.2 · сборка игры 26260645. Другие сборки требуют отдельной проверки.")
                .font(.caption).foregroundStyle(AwilineTheme.secondary).fixedSize(horizontal: false, vertical: true)
            if setup.game?.installed == true {
                Text(setup.game?.verifiedBuild == true ? "Установлена проверенная сборка профиля" : "Установленная сборка ещё не проверена")
                    .font(.caption).foregroundStyle(AwilineTheme.cyan)
            }
            if let message = viewModel.setupMessage {
                Text(message).font(.system(size: 12)).foregroundStyle(AwilineTheme.secondary).textSelection(.enabled)
            }
            HStack {
                Button(action: viewModel.performSetupAction) {
                    Label(setup.status == "rosetta_required" ? "Установить Rosetta" : setup.actionTitle,
                          systemImage: setup.primaryAction == "launch-verified-game" ? "play.fill" : "arrow.down.circle")
                }.buttonStyle(AwilineButtonStyle(primary: true))
                    .disabled(viewModel.isBusy || viewModel.isRefreshing || (setup.primaryAction == nil && setup.status != "rosetta_required"))
                    .accessibilityIdentifier("standalonePrimaryAction")
                Button(action: viewModel.refresh) { Label("Обновить", systemImage: "arrow.clockwise") }
                    .buttonStyle(AwilineButtonStyle()).disabled(viewModel.isBusy || viewModel.isRefreshing)
                if viewModel.isBusy {
                    Button("Остановить", action: viewModel.cancel).buttonStyle(AwilineButtonStyle())
                }
            }
        }.padding(22).frame(maxWidth: .infinity, alignment: .leading).awilinePanel()
    }

    private var hero: some View {
        GeometryReader { geometry in
            ZStack(alignment: .leading) {
                if let url = Bundle.main.url(forResource: "AwilineHero", withExtension: "png"), let image = NSImage(contentsOf: url) {
                    HStack { Spacer(minLength: 0); Image(nsImage: image).resizable().scaledToFill().frame(width: geometry.size.width * 0.78, height: 310).clipped() }
                }
                LinearGradient(stops: [.init(color: AwilineTheme.background, location: 0), .init(color: AwilineTheme.background.opacity(0.96), location: 0.23), .init(color: AwilineTheme.background.opacity(0), location: 0.76)], startPoint: .leading, endPoint: .trailing)
                VStack(alignment: .leading, spacing: 17) {
                    Text("Windows-игры\nна вашем Mac")
                        .font(.system(size: geometry.size.width < 750 ? 33 : 40, weight: .bold)).tracking(-1)
                        .fixedSize(horizontal: false, vertical: true)
                    Text("Устанавливайте и запускайте Windows-игры без сложной настройки")
                        .font(.system(size: 14)).foregroundStyle(AwilineTheme.secondary).lineSpacing(4).frame(maxWidth: 340, alignment: .leading)
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 10) { primaryActions }
                        VStack(alignment: .leading, spacing: 8) { primaryActions }
                    }.padding(.top, 3)
                }.padding(.leading, 3).frame(width: min(420, geometry.size.width * 0.63), alignment: .leading)
            }.frame(maxWidth: .infinity, maxHeight: .infinity).clipped()
        }.frame(height: 310)
            .overlay(alignment: .bottom) { Rectangle().fill(AwilineTheme.border).frame(height: 1) }
    }

    @ViewBuilder private var primaryActions: some View {
        Button(action: viewModel.chooseGame) { Label("Установить игру", systemImage: "arrow.down.to.line") }
            .buttonStyle(AwilineButtonStyle(primary: true)).disabled(viewModel.isBusy).accessibilityIdentifier("addGameButton")
        Button { destination = .steam; viewModel.steamAction(start: true) } label: { Label("Открыть Steam", systemImage: "shippingbox.fill") }
            .buttonStyle(AwilineButtonStyle()).disabled(viewModel.isBusy || viewModel.snapshot?.steam.installed != true)
    }

    private var library: some View {
        VStack(alignment: .leading, spacing: 22) {
            HStack {
                pageTitle("Игры", subtitle: "Ваша библиотека Windows-игр")
                Spacer()
                Button(action: viewModel.refresh) { Image(systemName: "arrow.clockwise") }.buttonStyle(AwilineButtonStyle()).disabled(viewModel.isRefreshing).help("Обновить библиотеку")
                Button(action: viewModel.chooseGame) { Label("Добавить игру", systemImage: "plus") }.buttonStyle(AwilineButtonStyle(primary: true)).disabled(viewModel.isBusy)
            }
            HStack {
                Image(systemName: "magnifyingglass").foregroundStyle(AwilineTheme.secondary)
                TextField("Найти игру", text: $search).textFieldStyle(.plain).font(.system(size: 13))
                Text("\(viewModel.games.count) игр").font(.system(size: 12)).foregroundStyle(AwilineTheme.secondary)
            }.padding(12).awilinePanel()
            let filtered = viewModel.games.filter { search.isEmpty || $0.name.localizedCaseInsensitiveContains(search) }
            if filtered.isEmpty { emptyState("Игры не найдены", subtitle: "Добавьте установленную игру или измените запрос.") }
            else { gameGrid(filtered) }
        }
    }

    private func gameGrid(_ games: [GameEntry]) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: compactCards ? 165 : 190, maximum: 290), spacing: 14)], alignment: .leading, spacing: 16) {
            ForEach(games) { game in
                GameCard(viewModel: viewModel, game: game) { viewModel.select(game); detailID = game.id; destination = .games }
            }
        }
    }

    private var steam: some View {
        VStack(alignment: .leading, spacing: 24) {
            pageTitle("Steam", subtitle: "Windows-версия Steam в среде Awiline")
            HStack(alignment: .top, spacing: 22) {
                Image(systemName: "shippingbox.fill").font(.system(size: 42)).foregroundStyle(AwilineTheme.cyan)
                    .frame(width: 84, height: 84).background(AwilineTheme.blue.opacity(0.12), in: RoundedRectangle(cornerRadius: 20))
                VStack(alignment: .leading, spacing: 12) {
                    Text("Windows Steam").font(.system(size: 23, weight: .semibold))
                    StatusLabel(title: viewModel.snapshot?.steam.running == true ? "Запущен" : (viewModel.snapshot?.steam.installed == true ? "Установлен · не запущен" : "Не обнаружен"), color: viewModel.snapshot?.steam.running == true ? AwilineTheme.success : AwilineTheme.secondary)
                    Text("Вход в аккаунт и установка игр выполняются в официальном окне Steam.")
                        .font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary).fixedSize(horizontal: false, vertical: true)
                    HStack {
                        Button { viewModel.steamAction(start: true) } label: { Label(viewModel.snapshot?.steam.running == true ? "Открыть Steam" : "Запустить Steam", systemImage: "arrow.up.forward.app") }
                            .buttonStyle(AwilineButtonStyle(primary: true)).disabled(viewModel.isBusy || viewModel.snapshot?.steam.installed != true)
                        Button { viewModel.steamAction(start: false) } label: { Text("Завершить") }
                            .buttonStyle(AwilineButtonStyle()).disabled(viewModel.isBusy || viewModel.snapshot?.steam.running != true)
                    }
                }
                Spacer(minLength: 0)
            }.padding(24).frame(maxWidth: .infinity, alignment: .leading).awilinePanel()
            if let state = viewModel.snapshot?.steam {
                VStack(alignment: .leading, spacing: 16) {
                    Text("Управляемая среда").font(.headline)
                    infoRow("Клиент Steam", value: state.version ?? "Версия не определена")
                    infoRow("Папка среды", value: state.prefixPath)
                    ForEach((state.components ?? [:]).keys.sorted(), id: \.self) { key in infoRow(key, value: state.components?[key] ?? "") }
                    Button { viewModel.reveal(state.prefixPath) } label: { Label("Показать среду в Finder", systemImage: "folder") }.buttonStyle(AwilineButtonStyle())
                }.padding(22).awilinePanel()
            }
        }
    }

    private var settings: some View {
        VStack(alignment: .leading, spacing: 24) {
            pageTitle("Настройки", subtitle: "Интерфейс, графика и диагностика Awiline")
            VStack(alignment: .leading, spacing: 18) {
                Label("Интерфейс", systemImage: "paintbrush").font(.headline)
                Toggle("Компактные карточки игр", isOn: $compactCards)
                Toggle("Сократить анимации интерфейса", isOn: $reduceAppMotion)
            }.toggleStyle(.switch).font(.system(size: 13)).padding(22).awilinePanel()
            VStack(alignment: .leading, spacing: 15) {
                Label("Графика и окружения", systemImage: "display").font(.headline)
                Text("Параметры Wine, DXVK и MoltenVK определяются сохранённым окружением каждой игры. Карточка игры показывает используемую среду; доступные версии компонентов указаны в разделе «Окружения».")
                    .font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary).lineSpacing(4)
                Button { destination = .environments } label: { Label("Открыть окружения", systemImage: "square.stack.3d.up") }.buttonStyle(AwilineButtonStyle())
            }.padding(22).awilinePanel()
            VStack(alignment: .leading, spacing: 16) {
                Label("Диагностика", systemImage: "waveform.path.ecg").font(.headline)
                Text("Отчёты запуска и результаты диагностики сохраняются локально.").font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary)
                HStack {
                    Button { if let root = viewModel.reportURL { viewModel.reveal(root.path) } } label: { Label("Отчёты запусков", systemImage: "folder") }.buttonStyle(AwilineButtonStyle())
                    Button(action: viewModel.refresh) { Label("Обновить сведения", systemImage: "arrow.clockwise") }.buttonStyle(AwilineButtonStyle()).disabled(viewModel.isRefreshing)
                }
                if let warnings = viewModel.snapshot?.warnings, !warnings.isEmpty {
                    ForEach(warnings, id: \.self) { Text($0).font(.caption).foregroundStyle(AwilineTheme.cyan) }
                }
            }.padding(22).awilinePanel()
            HStack { BrandIcon(size: 35); Text("Awiline").font(.headline); Spacer(); Text("Экспериментальная версия · macOS / Apple Silicon").font(.caption).foregroundStyle(AwilineTheme.secondary) }
        }
    }

    private func pageTitle(_ title: String, subtitle: String) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(title).font(.system(size: 29, weight: .bold)).tracking(-0.5)
            Text(subtitle).font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary)
        }
    }
    private func emptyState(_ title: String, subtitle: String) -> some View {
        VStack(spacing: 12) {
            Image(systemName: "gamecontroller").font(.system(size: 30)).foregroundStyle(AwilineTheme.secondary)
            Text(title).font(.headline)
            Text(subtitle).font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary).multilineTextAlignment(.center)
        }.padding(36).frame(maxWidth: .infinity).awilinePanel()
    }
    private func infoRow(_ title: String, value: String) -> some View {
        HStack(alignment: .top) {
            Text(title).foregroundStyle(AwilineTheme.secondary).frame(width: 130, alignment: .leading)
            Text(value).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
        }.font(.system(size: 12))
    }
}

struct GameCard: View {
    @ObservedObject var viewModel: LibraryViewModel
    let game: GameEntry
    let showDetail: () -> Void
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button(action: showDetail) {
                VStack(alignment: .leading, spacing: 0) {
                    GameArtwork(game: game).aspectRatio(1.72, contentMode: .fit).clipped()
                    Text(game.name).font(.system(size: 13, weight: .semibold)).lineLimit(1).padding(.horizontal, 12).padding(.top, 13)
                }.contentShape(Rectangle())
            }.buttonStyle(.plain).accessibilityLabel("Подробнее: \(game.name)")
            VStack(alignment: .leading, spacing: 13) {
                StatusLabel(title: game.isAvailable ? ((viewModel.statuses[game.id] ?? game.historicalStatus)?.title ?? "Установлена") : game.unavailableMessage, color: game.isAvailable ? ((viewModel.statuses[game.id] ?? game.historicalStatus)?.color ?? AwilineTheme.secondary) : AwilineTheme.error)
                if game.isAvailable {
                    Button { viewModel.launch(game) } label: { Text("Играть").frame(maxWidth: .infinity) }
                        .buttonStyle(AwilineButtonStyle(primary: true)).disabled(!viewModel.canLaunch(game))
                } else {
                    Button(action: showDetail) { Text("Подробнее").frame(maxWidth: .infinity) }.buttonStyle(AwilineButtonStyle())
                }
            }.padding(12)
        }.background(AwilineTheme.surface.opacity(0.48)).clipShape(RoundedRectangle(cornerRadius: 13))
            .overlay(RoundedRectangle(cornerRadius: 13).stroke(AwilineTheme.border))
    }
}
