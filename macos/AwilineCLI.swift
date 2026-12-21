import Foundation

enum AppDeploymentError: LocalizedError {
    case invalidBundle
    case invalidDataRoot

    var errorDescription: String? {
        switch self {
        case .invalidBundle: return "Комплект Awiline повреждён или неполон. Установите приложение заново."
        case .invalidDataRoot: return "Папка данных Awiline должна находиться вне приложения и иметь абсолютный путь."
        }
    }
}

struct AppDeployment {
    let isStandalone: Bool
    let helperURL: URL
    let pythonURL: URL
    let repositoryRoot: URL
    let codeRoot: URL
    let contentsURL: URL?

    var reportRoot: URL {
        repositoryRoot.appendingPathComponent(isStandalone ? "product/runs" : ".awiline-dev/product/runs")
    }

    func serviceArguments(action: String, gameID: UUID?) -> [String] {
        var arguments = (isStandalone ? ["-I", "-B"] : ["-B"]) + [
            codeRoot.appendingPathComponent("scripts/awiline-library.py").path,
            "--repository-root", repositoryRoot.path, action]
        if let gameID { arguments += ["--game-id", gameID.uuidString.lowercased()] }
        return arguments
    }

    private static func contains(_ root: URL, _ child: URL) -> Bool {
        let base = root.resolvingSymlinksInPath().standardizedFileURL.path
        let path = child.resolvingSymlinksInPath().standardizedFileURL.path
        return path == base || path.hasPrefix(base + "/")
    }

    static func standalone(contentsURL: URL, dataRoot: URL) throws -> AppDeployment {
        let fm = FileManager.default
        let contents = contentsURL.standardizedFileURL
        guard dataRoot.path.hasPrefix("/"), !contains(contents.deletingLastPathComponent(), dataRoot) else {
            throw AppDeploymentError.invalidDataRoot
        }
        func validate(_ relative: String, executable: Bool = false, within: String? = nil) throws -> URL {
            let url = contents.appendingPathComponent(relative)
            let boundary = within.map { contents.appendingPathComponent($0) } ?? contents
            guard contains(contents, url), contains(boundary, url),
                  let attributes = try? fm.attributesOfItem(atPath: url.resolvingSymlinksInPath().path),
                  attributes[.type] as? FileAttributeType == .typeRegular,
                  fm.isReadableFile(atPath: url.path),
                  !executable || fm.isExecutableFile(atPath: url.path) else { throw AppDeploymentError.invalidBundle }
            return url
        }
        let marker = try validate("Resources/standalone-layout")
        let handle = try FileHandle(forReadingFrom: marker)
        defer { try? handle.close() }
        guard try handle.read(upToCount: 23) == Data("awiline-standalone-v1\n".utf8) else {
            throw AppDeploymentError.invalidBundle
        }
        let helper = try validate("Helpers/awiline", executable: true, within: "Helpers")
        let python = try validate("Frameworks/Python/bin/python3", executable: true, within: "Frameworks/Python")
        _ = try validate("Frameworks/Wine/wine", executable: true, within: "Frameworks/Wine")
        _ = try validate("Frameworks/Wine/server/wineserver", executable: true, within: "Frameworks/Wine")
        for script in ["awiline-library.py", "awiline-launch.py", "awiline-doctor.py"] {
            _ = try validate("Resources/app/scripts/" + script, within: "Resources/app")
        }
        let appCode = contents.appendingPathComponent("Resources/app")
        guard let files = fm.enumerator(at: appCode, includingPropertiesForKeys: [.isDirectoryKey],
                                        options: [], errorHandler: { _, _ in false }) else {
            throw AppDeploymentError.invalidBundle
        }
        for case let url as URL in files {
            guard contains(appCode, url), contains(contents, url) else { throw AppDeploymentError.invalidBundle }
            if url.pathExtension == "py" {
                let relative = String(url.resolvingSymlinksInPath().path.dropFirst(appCode.resolvingSymlinksInPath().path.count + 1))
                _ = try validate("Resources/app/" + relative, within: "Resources/app")
            }
        }
        _ = try validate("Resources/runtime-manifest.json", within: "Resources")
        return AppDeployment(isStandalone: true, helperURL: helper, pythonURL: python,
                             repositoryRoot: dataRoot.standardizedFileURL,
                             codeRoot: contents.appendingPathComponent("Resources/app"), contentsURL: contents)
    }

    static func resolve(bundle: Bundle, executableURL: URL?) throws -> AppDeployment {
        if bundle.object(forInfoDictionaryKey: "AwilineStandalone") as? Bool == true {
            let override = ProcessInfo.processInfo.environment["AWILINE_DATA_ROOT"]
            if let override, !override.hasPrefix("/") { throw AppDeploymentError.invalidDataRoot }
            let data = override.map { URL(fileURLWithPath: $0, isDirectory: true) }
                ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
                    .appendingPathComponent("Awiline", isDirectory: true)
            return try standalone(contentsURL: bundle.bundleURL.appendingPathComponent("Contents"), dataRoot: data)
        }
        let root = (bundle.object(forInfoDictionaryKey: "AwilineRepositoryRoot") as? String)
            .map { URL(fileURLWithPath: $0, isDirectory: true) }
        guard let root = root ?? executableURL?.deletingLastPathComponent() else { throw AwilineCLIError.missingCLI }
        return AppDeployment(isStandalone: false,
                             helperURL: executableURL ?? bundle.url(forResource: "awiline", withExtension: nil)
                                ?? bundle.bundleURL.appendingPathComponent("Contents/Resources/awiline"),
                             pythonURL: URL(fileURLWithPath: "/usr/bin/python3"), repositoryRoot: root,
                             codeRoot: root, contentsURL: nil)
    }
}

struct CLIProcessResult {
    let exitCode: Int32
    let standardOutput: String
    let standardError: String

    var diagnosticOutput: String { [0, 130].contains(exitCode) ? "" : standardError }

    private var productResult: [String: Any]? {
        guard let last = standardOutput.split(separator: "\n").last,
              let data = String(last).data(using: .utf8),
              let result = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              result["event"] as? String == "finished" else { return nil }
        return result
    }

    var productMessage: String? {
        guard let result = productResult else { return nil }
        let messages = [result["message"] as? String, result["reason"] as? String, result["next_step"] as? String].compactMap { $0 }
        return messages.isEmpty ? nil : messages.joined(separator: "\n")
    }

    var productReport: String? { productResult?["report"] as? String }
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

    static func complete(_ url: URL, limit: Int = 8 * 1024 * 1024) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        guard try handle.seekToEnd() <= UInt64(limit) else { throw AwilineCLIError.responseTooLarge }
        try handle.seek(toOffset: 0)
        let data = try handle.read(upToCount: limit + 1) ?? Data()
        guard data.count <= limit else { throw AwilineCLIError.responseTooLarge }
        return String(decoding: data, as: UTF8.self)
    }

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
    case responseTooLarge
    case processLaunchFailed(String)

    var errorDescription: String? {
        switch self {
        case .missingCLI:
            return "The Awiline command-line helper is missing from the app."
        case .captureSetupFailed:
            return "Awiline could not prepare its private launch log."
        case .responseTooLarge:
            return "Библиотека превышает безопасный размер ответа (8 МБ)."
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
    private var operationActive = false
    private var cancellationRequested = false

    func cancel() {
        activeLock.lock()
        defer { activeLock.unlock() }
        cancellationRequested = true
        if let process = activeProcess, process.isRunning { process.interrupt() }
    }

    func register(game: GameEntry, completion: @escaping CompletionHandler) {
        run(executable: cliURL, arguments: ["launch", "--bottle", LaunchConfiguration.bottleID(for: game), "--register", game.executablePath], completion: completion)
    }

    func command(_ arguments: [String], completion: @escaping CompletionHandler) {
        run(executable: cliURL, arguments: arguments, completion: completion)
    }

    var repositoryRoot: URL? { try? deployment.get().repositoryRoot }
    var reportRoot: URL? { try? deployment.get().reportRoot }
    var isStandalone: Bool { (try? deployment.get().isStandalone) ?? standaloneRequested }
    var rosettaHelperURL: URL? {
        try? deployment.get().contentsURL?.appendingPathComponent("Helpers/RosettaCheck.app")
    }

    func service(_ action: String, gameID: UUID? = nil,
                 onProgress: @escaping (LaunchStatus) -> Void = { _ in },
                 completion: @escaping CompletionHandler) {
        do {
            let layout = try deployment.get()
            run(executable: layout.pythonURL, arguments: layout.serviceArguments(action: action, gameID: gameID),
                onProgress: onProgress, completeOutput: action == "snapshot", completion: completion)
        } catch { completion(.failure(error)) }
    }

    private let deployment: Result<AppDeployment, Error>
    private let standaloneRequested: Bool
    private var cliURL: URL { (try? deployment.get().helperURL) ?? URL(fileURLWithPath: "/nonexistent/awiline") }

    init(bundle: Bundle = .main, executableURL: URL? = nil) {
        self.standaloneRequested = bundle.object(forInfoDictionaryKey: "AwilineStandalone") as? Bool == true
        self.deployment = Result { try AppDeployment.resolve(bundle: bundle, executableURL: executableURL) }
    }

    func launch(
        game: GameEntry,
        onStarted: @escaping StartedHandler,
        onProgress: @escaping (LaunchStatus) -> Void,
        completion: @escaping CompletionHandler
    ) {
        if game.launchKind == "local" {
            service("launch-local", gameID: game.launchID ?? game.id, onProgress: onProgress, completion: completion)
        } else {
            run(executable: cliURL, arguments: LaunchConfiguration.arguments(for: game),
                onStarted: onStarted, onProgress: onProgress, completion: completion)
        }
    }

    private func run(
        executable: URL,
        arguments: [String],
        onStarted: @escaping StartedHandler = {},
        onProgress: @escaping (LaunchStatus) -> Void = { _ in },
        completeOutput: Bool = false,
        completion: @escaping CompletionHandler
    ) {
        if case .failure(let error) = deployment { completion(.failure(error)); return }
        activeLock.lock()
        guard !operationActive else {
            activeLock.unlock()
            completion(.failure(AwilineCLIError.processLaunchFailed("Операция уже выполняется.")))
            return
        }
        operationActive = true
        cancellationRequested = false
        activeLock.unlock()
        DispatchQueue.global(qos: .userInitiated).async {
            defer {
                self.activeLock.lock()
                self.activeProcess = nil
                self.operationActive = false
                self.activeLock.unlock()
            }
            self.activeLock.lock()
            let cancelledBeforeStart = self.cancellationRequested
            self.activeLock.unlock()
            if cancelledBeforeStart {
                DispatchQueue.main.async { completion(.success(CLIProcessResult(exitCode: 130, standardOutput: "", standardError: ""))) }
                return
            }
            guard FileManager.default.isExecutableFile(atPath: executable.path) else {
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
                process.executableURL = executable
                process.arguments = arguments
                if let layout = try? self.deployment.get(), layout.isStandalone {
                    var environment = ProcessInfo.processInfo.environment
                    environment["AWILINE_DATA_ROOT"] = layout.repositoryRoot.path
                    process.environment = environment
                }
                process.standardOutput = outputPipe
                process.standardError = stderrHandle

                try process.run()
                self.activeLock.lock()
                self.activeProcess = process
                if self.cancellationRequested && process.isRunning { process.interrupt() }
                self.activeLock.unlock()
                defer {
                    self.activeLock.lock()
                    if self.activeProcess === process { self.activeProcess = nil }
                    self.activeLock.unlock()
                }
                DispatchQueue.main.async(execute: onStarted)
                var events = BoundedEventBuffer()
                let isProductLaunch = !completeOutput && (arguments.first == "launch" || executable.lastPathComponent == "python3")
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
                let output = try completeOutput ? BoundedOutputCapture.complete(stdoutURL) : BoundedOutputCapture.tail(stdoutURL)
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
