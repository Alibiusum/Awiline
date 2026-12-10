import Foundation

private enum Failure: Error { case check(String) }
private func check(_ value: @autoclosure () -> Bool, _ message: String) throws {
    if !value() { throw Failure.check(message) }
}

@main struct AwilineStandaloneTests {
    static func main() throws {
        let fm = FileManager.default
        let guidance = CLIProcessResult(exitCode: 0,
            standardOutput: #"{"event":"finished","status":"steam_sign_in_required","message":"Войдите в Steam."}"#,
            standardError: "")
        try check(guidance.productMessage == "Войдите в Steam.", "setup guidance must reach the user")
        let root = fm.temporaryDirectory.appendingPathComponent("Awiline standalone tests \(UUID().uuidString)")
        defer { try? fm.removeItem(at: root) }
        let contents = root.appendingPathComponent("Original App.app/Contents")
        let data = root.appendingPathComponent("User Data")
        for directory in ["Helpers", "Frameworks/Python/bin", "Frameworks/Wine/bin", "Frameworks/Wine/server",
                          "Resources/app/scripts", "Resources/app/launcher", "Resources/app/doctor", "Resources/support"] {
            try fm.createDirectory(at: contents.appendingPathComponent(directory), withIntermediateDirectories: true)
        }
        for file in ["Helpers/awiline", "Frameworks/Python/bin/python3", "Frameworks/Wine/wine",
                     "Frameworks/Wine/server/wineserver", "Resources/app/scripts/awiline-library.py",
                     "Resources/app/scripts/awiline-launch.py", "Resources/app/scripts/awiline-doctor.py",
                     "Resources/runtime-manifest.json"] {
            let url = contents.appendingPathComponent(file)
            try Data("fixture".utf8).write(to: url)
            try fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        }
        let marker = contents.appendingPathComponent("Resources/standalone-layout")
        try Data("awiline-standalone-v1\n".utf8).write(to: marker)
        let layout = try AppDeployment.standalone(contentsURL: contents, dataRoot: data)
        try check(layout.isStandalone, "standalone mode must be explicit")
        try check(layout.helperURL == contents.appendingPathComponent("Helpers/awiline"), "helper must be bundled")
        try check(layout.pythonURL == contents.appendingPathComponent("Frameworks/Python/bin/python3"), "Python must be bundled")
        try check(layout.reportRoot == data.appendingPathComponent("product/runs"), "reports belong to mutable data")
        try check(layout.serviceArguments(action: "snapshot", gameID: nil) == ["-I", "-B",
            contents.appendingPathComponent("Resources/app/scripts/awiline-library.py").path,
            "--repository-root", data.path, "snapshot"], "services must use isolated imports and literal paths")
        let moved = root.appendingPathComponent("Moved App With Spaces.app")
        try fm.moveItem(at: contents.deletingLastPathComponent(), to: moved)
        let movedContents = moved.appendingPathComponent("Contents")
        let movedLayout = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: data)
        try check(movedLayout.pythonURL.path.hasPrefix(moved.path), "relocation must not retain original paths")
        let movedMarker = movedContents.appendingPathComponent("Resources/standalone-layout")
        try Data("bad marker".utf8).write(to: movedMarker)
        do {
            _ = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: data)
            throw Failure.check("invalid marker must not fall back to development")
        } catch AppDeploymentError.invalidBundle { }
        try Data("awiline-standalone-v1\n".utf8).write(to: movedMarker)
        let outside = root.appendingPathComponent("outside-python")
        try Data("fixture".utf8).write(to: outside)
        let python = movedContents.appendingPathComponent("Frameworks/Python/bin/python3")
        try fm.removeItem(at: python)
        try fm.createSymbolicLink(at: python, withDestinationURL: outside)
        do {
            _ = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: data)
            throw Failure.check("Python symlink must not escape its payload")
        } catch AppDeploymentError.invalidBundle { }

        try fm.removeItem(at: python)
        try Data("fixture".utf8).write(to: python)
        try fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: python.path)
        for forbidden in [moved.appendingPathComponent("Mutable Data"), movedContents.appendingPathComponent("Data")] {
            do {
                _ = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: forbidden)
                throw Failure.check("state must be outside the entire app")
            } catch AppDeploymentError.invalidDataRoot { }
        }
        let module = movedContents.appendingPathComponent("Resources/app/launcher/core.py")
        try fm.createSymbolicLink(at: module, withDestinationURL: outside)
        do {
            _ = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: data)
            throw Failure.check("imported Python code must not escape its payload")
        } catch AppDeploymentError.invalidBundle { }
        try fm.removeItem(at: module)
        let pythonRoot = movedContents.appendingPathComponent("Frameworks/Python")
        let outsideRoot = root.appendingPathComponent("External Python")
        try fm.moveItem(at: pythonRoot, to: outsideRoot)
        try fm.createSymbolicLink(at: pythonRoot, withDestinationURL: outsideRoot)
        do {
            _ = try AppDeployment.standalone(contentsURL: movedContents, dataRoot: data)
            throw Failure.check("entire Python payload symlink must not escape the app")
        } catch AppDeploymentError.invalidBundle { }

        let snapshot = try JSONDecoder().decode(LibrarySnapshot.self, from: Data(#"{"repositoryRoot":"/tmp/data","games":[],"environments":[],"steam":{"installed":false,"running":false,"prefixPath":"/tmp/data/steam","components":{}},"warnings":[],"setup":{"mode":"standalone","status":"steam_not_installed","runtime_ready":true,"rosetta_available":true,"game":{"appid":5165210,"name":"Find The Needle Demo","installed":false,"verified_build":false}}}"#.utf8))
        try check(snapshot.setup?.primaryAction == "prepare-steam", "first run must offer preparation")
        let ready = try JSONDecoder().decode(SetupSnapshot.self, from: Data(#"{"mode":"standalone","status":"ready","runtime_ready":true,"rosetta_available":true,"game":{"appid":5165210,"name":"Find The Needle Demo","installed":true,"verified_build":false}}"#.utf8))
        try check(ready.primaryAction == "launch-verified-game", "installed title must expose Play")
        try check(ready.game?.verifiedBuild == false, "installation must not become a verification claim")
        let unknown = try JSONDecoder().decode(SetupSnapshot.self, from: Data(#"{"mode":"standalone","status":"unexpected","runtime_ready":true,"rosetta_available":true}"#.utf8))
        try check(unknown.primaryAction == nil, "unknown setup state must not produce executable actions")
        print("AwilineStandaloneTests: PASS")
    }
}
