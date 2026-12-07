import SwiftUI

struct EnvironmentsView: View {
    @ObservedObject var viewModel: LibraryViewModel
    @State private var showsCreate = false
    @State private var environmentName = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 24) {
            HStack {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Окружения").font(.system(size: 29, weight: .bold)).tracking(-0.5)
                    Text("Сохранённые Windows-среды ваших игр").font(.system(size: 13)).foregroundStyle(AwilineTheme.secondary)
                }
                Spacer()
                Button { environmentName = ""; showsCreate = true } label: { Label("Создать", systemImage: "plus") }
                    .buttonStyle(AwilineButtonStyle()).disabled(viewModel.isBusy)
            }
            if let environments = viewModel.snapshot?.environments {
                ForEach(environments) { environment in
                    VStack(alignment: .leading, spacing: 16) {
                        HStack(spacing: 13) {
                            Image(systemName: "square.stack.3d.up").font(.system(size: 21)).foregroundStyle(AwilineTheme.cyan)
                                .frame(width: 46, height: 46).background(AwilineTheme.blue.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
                            VStack(alignment: .leading, spacing: 5) {
                                Text(environmentLabel(environment)).font(.system(size: 15, weight: .semibold))
                                StatusLabel(title: environment.state == "ready" ? "Окружение подготовлено" : environment.state,
                                            color: environment.state == "ready" ? AwilineTheme.cyan : AwilineTheme.secondary)
                            }
                            Spacer()
                            Button { viewModel.reveal(environment.prefixPath) } label: { Label("Открыть", systemImage: "folder") }.buttonStyle(AwilineButtonStyle())
                        }
                        Divider().overlay(AwilineTheme.border)
                        HStack(alignment: .top) {
                            VStack(alignment: .leading, spacing: 6) {
                                Text("Wine / Runtime").font(.system(size: 11)).foregroundStyle(AwilineTheme.secondary)
                                Text(environment.runtime).font(.system(size: 12, weight: .medium))
                            }.frame(maxWidth: .infinity, alignment: .leading)
                            ForEach((environment.components ?? [:]).keys.sorted(), id: \.self) { key in
                                VStack(alignment: .leading, spacing: 6) {
                                    Text(key).font(.system(size: 11)).foregroundStyle(AwilineTheme.secondary)
                                    Text(environment.components?[key] ?? "").font(.system(size: 12, weight: .medium))
                                }.frame(maxWidth: .infinity, alignment: .leading)
                            }
                        }
                        Text(environment.id).font(.system(size: 10, design: .monospaced)).foregroundStyle(AwilineTheme.secondary).textSelection(.enabled)
                    }.padding(20).awilinePanel()
                }
                if environments.isEmpty { Text("Сохранённые окружения не найдены.").foregroundStyle(AwilineTheme.secondary) }
            } else { ProgressView("Чтение окружений…") }
        }
        .alert("Новое окружение", isPresented: $showsCreate) {
            TextField("Например, my-game", text: $environmentName)
            Button("Отмена", role: .cancel) {}
            Button("Создать") { viewModel.createEnvironment(environmentName) }
        } message: { Text("Имя: латинские буквы, цифры и дефисы. Будет создана новая изолированная среда с текущим стандартным Wine.") }
    }
    private func environmentLabel(_ environment: WindowsEnvironment) -> String {
        let names = viewModel.games.filter { $0.bottleID == environment.id }.map(\.name)
        return names.isEmpty ? environment.id : names.joined(separator: ", ")
    }
}
