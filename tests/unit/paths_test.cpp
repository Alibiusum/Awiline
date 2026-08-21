#include "core/paths.h"

#include <filesystem>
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
