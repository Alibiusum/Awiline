import Foundation

struct CLIProcessResult {
    let exitCode: Int32
    let standardOutput: String
    let standardError: String
}

enum AwilineCLIError: LocalizedError {
    case missingCLI
    case captureSetupFailed
    case processLaunchFailed(String)

    var errorDescription: String? {
        switch self {
        case .missingCLI:
            return "The Awiline command-line helper is missing from the app."
        case .captureSetupFailed:
            return "Awiline could not prepare its private launch log."
        case .processLaunchFailed(let message):
            return "Awiline could not start the Windows program: \(message)"
        }
    }
}

final class AwilineCLI {
    typealias StartedHandler = () -> Void
    typealias CompletionHandler = (Result<CLIProcessResult, Error>) -> Void

    private let cliURL: URL

    init(bundle: Bundle = .main) {
        self.cliURL = bundle.url(forResource: "awiline", withExtension: nil)
            ?? bundle.bundleURL.appendingPathComponent("Contents/Resources/awiline")
    }

    func launch(
        game: GameEntry,
        onStarted: @escaping StartedHandler,
        onProgress: @escaping (LaunchStatus) -> Void,
        completion: @escaping CompletionHandler
    ) {
        let cliURL = self.cliURL
        DispatchQueue.global(qos: .userInitiated).async {
            guard FileManager.default.isExecutableFile(atPath: cliURL.path) else {
                DispatchQueue.main.async { completion(.failure(AwilineCLIError.missingCLI)) }
                return
            }

            let captureDirectory = FileManager.default.temporaryDirectory
                .appendingPathComponent("awiline-launch-\(UUID().uuidString)", isDirectory: true)
            let stdoutURL = captureDirectory.appendingPathComponent("stdout.log")
            let stderrURL = captureDirectory.appendingPathComponent("stderr.log")

            do {
                try FileManager.default.createDirectory(
                    at: captureDirectory,
                    withIntermediateDirectories: false
                )
            } catch {
                DispatchQueue.main.async { completion(.failure(AwilineCLIError.captureSetupFailed)) }
                return
            }
            defer { try? FileManager.default.removeItem(at: captureDirectory) }

            guard FileManager.default.createFile(atPath: stdoutURL.path, contents: nil),
                  FileManager.default.createFile(atPath: stderrURL.path, contents: nil) else {
                DispatchQueue.main.async { completion(.failure(AwilineCLIError.captureSetupFailed)) }
                return
            }

            do {
                let stdoutHandle = try FileHandle(forWritingTo: stdoutURL)
                let stderrHandle = try FileHandle(forWritingTo: stderrURL)
                defer { try? stdoutHandle.close(); try? stderrHandle.close() }
                let outputPipe = Pipe()
                let process = Process()
                process.executableURL = cliURL
                process.arguments = LaunchConfiguration.arguments(for: game)
                process.standardOutput = outputPipe
                process.standardError = stderrHandle

                try process.run()
                DispatchQueue.main.async(execute: onStarted)
                var pending = Data()
                let isProductLaunch = LaunchConfiguration.arguments(for: game).first == "launch"
                while true {
                    let chunk = outputPipe.fileHandleForReading.availableData
                    if chunk.isEmpty { break }
                    try stdoutHandle.write(contentsOf: chunk)
                    if isProductLaunch {
                        pending.append(chunk)
                        while let newline = pending.firstIndex(of: 10) {
                            let line = String(decoding: pending[..<newline], as: UTF8.self)
                            pending.removeSubrange(...newline)
                            if let status = LaunchStatus.productEvent(line) {
                                DispatchQueue.main.async { onProgress(status) }
                            }
                        }
                    }
                }
                process.waitUntilExit()

                try stdoutHandle.close()
                try stderrHandle.close()
                let output = String(decoding: try Data(contentsOf: stdoutURL), as: UTF8.self)
                let errorOutput = String(decoding: try Data(contentsOf: stderrURL), as: UTF8.self)
                let result = CLIProcessResult(
                    exitCode: process.terminationStatus,
                    standardOutput: output,
                    standardError: errorOutput
                )
                DispatchQueue.main.async { completion(.success(result)) }
            } catch {
                DispatchQueue.main.async {
                    completion(.failure(AwilineCLIError.processLaunchFailed(error.localizedDescription)))
                }
            }
        }
    }
}
