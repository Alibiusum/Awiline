import AppKit
import SwiftUI

// Shared semantic palette. Semantic status colors never indicate compatibility.
enum AwilineTheme {
    static let background = Color(hex: 0x090E1B)
    static let sidebar = Color(hex: 0x101827)
    static let surface = Color(hex: 0x151F32)
    static let blue = Color(hex: 0x246BFF)
    static let purple = Color(hex: 0x8057FF)
    static let cyan = Color(hex: 0x57C7FF)
    static let text = Color(hex: 0xF4F6FC)
    static let secondary = Color(hex: 0x9BAAC4)
    static let success = Color(hex: 0x36D6A0)
    static let error = Color(hex: 0xFF667A)
    static let border = Color.white.opacity(0.08)
    static let gradient = LinearGradient(colors: [blue, Color(hex: 0x494BFF)], startPoint: .leading, endPoint: .trailing)
}

extension Color {
    init(hex: UInt32) {
        self.init(red: Double((hex >> 16) & 255) / 255, green: Double((hex >> 8) & 255) / 255, blue: Double(hex & 255) / 255)
    }
}

struct AwilinePanel: ViewModifier {
    func body(content: Content) -> some View {
        content.background(AwilineTheme.surface.opacity(0.65), in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).stroke(AwilineTheme.border, lineWidth: 1))
    }
}
extension View { func awilinePanel() -> some View { modifier(AwilinePanel()) } }

struct AwilineButtonStyle: ButtonStyle {
    var primary = false
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.system(size: 13, weight: .semibold))
            .padding(.horizontal, 17).padding(.vertical, 11)
            .foregroundStyle(enabled ? Color.white : AwilineTheme.secondary.opacity(0.6))
            .background {
                RoundedRectangle(cornerRadius: 10)
                    .fill(primary && enabled ? AnyShapeStyle(AwilineTheme.gradient) : AnyShapeStyle(Color.white.opacity(configuration.isPressed ? 0.12 : 0.06)))
            }
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.white.opacity(primary ? 0.06 : 0.10)))
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

struct BrandIcon: View {
    var size: CGFloat = 42
    var body: some View {
        Group {
            if let url = Bundle.main.url(forResource: "AwilineBrand", withExtension: "png"), let image = NSImage(contentsOf: url) {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFit()
            }
        }
        .frame(width: size, height: size)
        .accessibilityLabel("Awiline")
    }
}

struct GameArtwork: View {
    let game: GameEntry
    var body: some View {
        GeometryReader { geometry in
            ZStack {
                LinearGradient(colors: [AwilineTheme.surface, AwilineTheme.blue.opacity(0.15)], startPoint: .topLeading, endPoint: .bottomTrailing)
                if let path = game.coverPath, let image = NSImage(contentsOfFile: path) {
                    Image(nsImage: image).resizable().aspectRatio(contentMode: .fill)
                        .frame(width: geometry.size.width, height: geometry.size.height).clipped()
                } else {
                    Image(systemName: "gamecontroller").font(.system(size: 34)).foregroundStyle(AwilineTheme.secondary)
                }
            }
        }
        .accessibilityHidden(true)
    }
}

extension LaunchStatus {
    var title: String {
        switch self {
        case .ready: return "Готова к запуску"
        case .steamSetupRequired: return "Steam требует настройки"
        case .steamStarting: return "Запуск Steam…"
        case .steamSignIn, .steamSignInRequired: return "Войдите в окне Steam"
        case .steamReady: return "Steam запущен"
        case .launching: return "Запуск игры…"
        case .running, .repairedRunning: return "Игра запущена"
        case .diagnosing: return "Диагностика…"
        case .repairing: return "Подготовка исправления…"
        case .retrying: return "Повторный запуск…"
        case .launched: return "Сеанс завершён"
        case .launchUnverified: return "Готовность не подтверждена"
        case .verifiedLaunch: return "Проверка профиля пройдена"
        case .needsUser: return "Нужен выбор пользователя"
        case .repairedProgressed: return "Есть прогресс после исправления"
        case .repairedLaunched: return "Повторный сеанс завершён"
        case .compatibilityProblem: return "Проблема совместимости"
        case .error: return "Ошибка запуска"
        }
    }
    var color: Color {
        switch self {
        case .error, .compatibilityProblem: return AwilineTheme.error
        case .running, .repairedRunning, .steamReady: return AwilineTheme.success
        case .ready, .launched, .repairedLaunched, .launchUnverified, .needsUser: return AwilineTheme.secondary
        default: return AwilineTheme.cyan
        }
    }
}

struct StatusLabel: View {
    let title: String
    var color: Color = AwilineTheme.secondary
    var body: some View {
        HStack(spacing: 6) {
            Circle().fill(color).frame(width: 6, height: 6)
            Text(title).font(.system(size: 11, weight: .medium)).lineLimit(1)
        }.foregroundStyle(color)
    }
}
