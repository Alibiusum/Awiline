#include "core/paths.h"
#include "runtime/runtime_catalog.h"

#include <filesystem>
#include <fstream>
#include <unistd.h>
#include <string>
#include <vector>

namespace {

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

}  // namespace

void RunPathsTests(std::vector<std::string>& failures)
{
    const std::filesystem::path fake_repository_root{"/tmp/awiline-paths-test"};
    const awiline::core::Paths paths{fake_repository_root};

    Expect(paths.RepositoryRoot() == fake_repository_root, "repository root uses injected value", failures);
    Expect(paths.DevRoot() == fake_repository_root / ".awiline-dev", "development root derives from repository root", failures);
    Expect(paths.BottlesRoot() == fake_repository_root / ".awiline-dev/state/bottles",
           "bottles root derives from repository root", failures);
    Expect(paths.LogsRoot() == fake_repository_root / ".awiline-dev/logs",
           "logs root derives from repository root", failures);
    Expect(paths.WineExecutable() == fake_repository_root / ".awiline-dev/build/wine-11.0-rosetta/wine",
           "production Wine executable derives from repository root", failures);
    Expect(
        paths.LegacyWineExecutable()
            == fake_repository_root / ".awiline-dev/build/wine-11.0-minimal/wine",
        "legacy Wine executable derives from repository root",
        failures);
}

void RunStandalonePathsTests(std::vector<std::string>& failures)
{
    namespace fs = std::filesystem;
    const auto root = fs::temp_directory_path() / ("awiline standalone native " + std::to_string(getpid()));
    fs::remove_all(root);
    const auto contents = root / "Moved App.app/Contents";
    const auto data = root / "User data";
    for (const auto& name : {"Helpers/awiline", "Frameworks/Python/bin/python3", "Frameworks/Wine/wine",
                             "Frameworks/Wine/server/wineserver", "Resources/app/scripts/awiline-doctor.py",
                             "Resources/app/scripts/awiline-launch.py", "Resources/app/scripts/awiline-library.py", "Resources/runtime-manifest.json"}) {
        const auto path = contents / name;
        fs::create_directories(path.parent_path());
        std::ofstream(path) << "fixture";
        fs::permissions(path, fs::perms::owner_all);
    }
    fs::create_directories(contents / "Resources/support");
    fs::create_directories(contents / "Resources/app/launcher");
    fs::create_directories(contents / "Resources/app/doctor");
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects missing layout marker", failures);
    std::ofstream(contents / "Resources/standalone-layout") << "awiline-standalone-v1\n";
    const auto paths = awiline::core::Paths::Standalone(contents, data);
    Expect(paths.ok(), "standalone accepts relocated bundle path with spaces", failures);
    if (paths.ok()) {
        Expect(paths.value().IsStandalone(), "standalone records mode", failures);
        Expect(paths.value().RepositoryRoot() == data && paths.value().DevRoot() == data,
               "standalone writable roots never derive from bundle", failures);
        Expect(paths.value().CodeRoot() == contents / "Resources/app", "standalone code belongs to bundle", failures);
        Expect(paths.value().PythonExecutable() == contents / "Frameworks/Python/bin/python3", "standalone Python belongs to bundle", failures);
        Expect(paths.value().WineExecutable() == contents / "Frameworks/Wine/wine", "standalone Wine belongs to bundle", failures);
        Expect(awiline::core::Paths::FromExecutable(contents / "Helpers/awiline", data).ok(), "helper resolves its bundle", failures);
        const auto catalog = awiline::runtime::RuntimeCatalog::Development(paths.value());
        Expect(catalog.Find(awiline::runtime::RuntimeCatalog::DefaultRuntimeId()).ok(), "standalone has default runtime", failures);
        Expect(!catalog.Find(awiline::bottle::RuntimeId::Parse("wine-11.0-freetype").value()).ok(), "standalone does not invent development runtime", failures);
    }
    Expect(!awiline::core::Paths::Standalone(contents, "relative data").ok(), "standalone rejects relative writable root", failures);
    fs::permissions(contents / "Frameworks/Python/bin/python3", fs::perms::owner_read | fs::perms::owner_write);
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects nonexecutable embedded Python", failures);
    fs::permissions(contents / "Frameworks/Python/bin/python3", fs::perms::owner_all);
    Expect(!awiline::core::Paths::Standalone(contents, "/var/empty/awiline-unowned-data").ok(), "standalone rejects creation beneath foreign-owned parent", failures);
    std::ofstream(contents / "Resources/standalone-layout") << std::string(1024 * 1024, 'x');
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects oversized marker", failures);

    std::ofstream(contents / "Resources/standalone-layout") << "awiline-standalone-v1\nextra";
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone requires exact marker bytes", failures);
    std::ofstream(contents / "Resources/standalone-layout") << "awiline-standalone-v1\n";
    Expect(!awiline::core::Paths::Standalone(contents, contents / "state").ok(), "standalone rejects writable state in bundle", failures);
    Expect(!awiline::core::Paths::Standalone(contents, contents.parent_path()).ok(), "standalone rejects application itself as writable root", failures);
    Expect(!awiline::core::Paths::Standalone(contents, contents.parent_path() / "state").ok(), "standalone rejects writable state beside Contents", failures);
    fs::remove(contents / "Resources/app/scripts/awiline-doctor.py");
    fs::create_symlink(contents / "Helpers/awiline", contents / "Resources/app/scripts/awiline-doctor.py");
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects script escaping code resources", failures);
    fs::remove(contents / "Resources/app/scripts/awiline-doctor.py");
    std::ofstream(contents / "Resources/app/scripts/awiline-doctor.py") << "fixture";
    fs::rename(contents / "Frameworks/Python", contents / "Frameworks/Python.framework");
    fs::create_directory_symlink("Python.framework", contents / "Frameworks/Python");
    fs::rename(contents / "Frameworks/Wine", contents / "Frameworks/Wine.framework");
    fs::create_directory_symlink("Wine.framework", contents / "Frameworks/Wine");
    Expect(awiline::core::Paths::Standalone(contents, data).ok(), "standalone accepts relative internal framework payload aliases", failures);
    const auto external_python = root / "external Python/bin/python3";
    fs::create_directories(external_python.parent_path());
    std::ofstream(external_python) << "fixture";
    fs::permissions(external_python, fs::perms::owner_all);
    fs::remove(contents / "Frameworks/Python");
    fs::create_directory_symlink(external_python.parent_path().parent_path(), contents / "Frameworks/Python");
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects framework payload alias escaping Contents", failures);
    fs::remove(contents / "Frameworks/Python");
    fs::create_directory_symlink("Python.framework", contents / "Frameworks/Python");
    fs::remove(contents / "Frameworks/Python/bin/python3");
    fs::create_symlink("/usr/bin/python3", contents / "Frameworks/Python/bin/python3");
    Expect(!awiline::core::Paths::Standalone(contents, data).ok(), "standalone rejects Python escaping bundle", failures);
    fs::remove_all(root);
}
