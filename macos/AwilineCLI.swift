import Foundation

struct CLIProcessResult {
    let exitCode: Int32
    let standardOutput: String
    let standardError: String
}

struct BoundedEventBuffer {
    private static let limit = 65_536
    private var pending = Data()
    private var discardedLine = false

    var pendingBytes: Int { pending.count }

    mutating func append(_ chunk: Data) -> [LaunchStatus] {
        var statuses: [LaunchStatus] = []
        for byte in chunk {
            if byte == 10 {
                if !discardedLine,
                   let status = LaunchStatus.productEvent(String(decoding: pending, as: UTF8.self)) {
                    statuses.append(status)
                }
                pending.removeAll(keepingCapacity: true)
                discardedLine = false
            } else if !discardedLine {
                if pending.count < Self.limit {
                    pending.append(byte)
                } else {
                    pending.removeAll(keepingCapacity: true)
                    discardedLine = true
                }
            }
        }
        return statuses
    }
}

enum BoundedOutputCapture {
    static let limit = 65_536

    static func tail(_ url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        let length = try handle.seekToEnd()
        try handle.seek(toOffset: length > UInt64(limit) ? length - UInt64(limit) : 0)
        let data = try handle.read(upToCount: limit) ?? Data()
        return String(decoding: data, as: UTF8.self)
    }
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

    private let activeLock = NSLock()
    private var activeProcess: Process?

    func cancel() {
        activeLock.lock()
        defer { activeLock.unlock() }
        if let process = activeProcess, process.isRunning { process.interrupt() }
    }

    func register(game: GameEntry) throws {
        let process = Process()
        let output = Pipe()
        process.executableURL = cliURL
        process.arguments = ["launch", "--bottle", LaunchConfiguration.bottleID(for: game), "--register", game.executablePath]
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        try process.run()
        // Registration emits only bounded, non-secret discovery JSON.
        _ = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            throw AwilineCLIError.processLaunchFailed("Game discovery failed. Check the selected installation.")
        }
    }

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
                self.activeLock.lock()
                self.activeProcess = process
                self.activeLock.unlock()
                defer {
                    self.activeLock.lock()
                    if self.activeProcess === process { self.activeProcess = nil }
                    self.activeLock.unlock()
                }
                DispatchQueue.main.async(execute: onStarted)
                var events = BoundedEventBuffer()
                let isProductLaunch = LaunchConfiguration.arguments(for: game).first == "launch"
                while true {
                    let chunk = outputPipe.fileHandleForReading.availableData
                    if chunk.isEmpty { break }
                    try stdoutHandle.write(contentsOf: chunk)
                    if isProductLaunch {
                        for status in events.append(chunk) {
                            DispatchQueue.main.async { onProgress(status) }
                        }
                    }
                }
                process.waitUntilExit()

                try stdoutHandle.close()
                try stderrHandle.close()
                let output = try BoundedOutputCapture.tail(stdoutURL)
                let errorOutput = try BoundedOutputCapture.tail(stderrURL)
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
