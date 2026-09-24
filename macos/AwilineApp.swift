import SwiftUI

@main
struct AwilineApp: App {
    @StateObject private var viewModel = LibraryViewModel()

    var body: some Scene {
        WindowGroup("Awiline") {
            ContentView(viewModel: viewModel)
                .preferredColorScheme(.dark)
        }
        .defaultSize(width: 860, height: 560)
        .windowResizability(.contentMinSize)
    }
}
