#include "core/paths.h"
#include <fstream>
#include <array>
#include <string_view>
#include <unistd.h>
#include <sys/stat.h>
#include <stdexcept>

namespace awiline::core {

Paths::Paths(std::filesystem::path repository_root)
    : repository_root_(repository_root.lexically_normal())
{
}

Paths Paths::Development()
{
#ifdef AWILINE_STANDALONE
    throw std::runtime_error("Standalone Awiline requires a valid application bundle");
#else
    return Paths{std::filesystem::path{AWILINE_DEVELOPMENT_ROOT}};
#endif
}

const std::filesystem::path& Paths::RepositoryRoot() const noexcept
{
    return repository_root_;
}

std::filesystem::path Paths::DevRoot() const
{
    return IsStandalone() ? repository_root_ : repository_root_ / ".awiline-dev";
}

std::filesystem::path Paths::BottlesRoot() const
{
    return DevRoot() / "state" / "bottles";
}

std::filesystem::path Paths::LogsRoot() const
{
    return DevRoot() / "logs";
}

std::filesystem::path Paths::WineExecutable() const
{
    return IsStandalone() ? RuntimeRoot() / "wine" : DevRoot() / "build" / "wine-11.0-rosetta" / "wine";
}

std::filesystem::path Paths::LegacyWineExecutable() const
{
    return DevRoot() / "build" / "wine-11.0-minimal" / "wine";
}

std::filesystem::path Paths::TrackManiaWineExecutable() const
{
    return DevRoot() / "build" / "wine-11.0-freetype" / "wine";
}

std::filesystem::path Paths::VulkanWineExecutable() const
{
    return DevRoot() / "build" / "wine-11.0-ft-vulkan" / "wine";
}

}  // namespace awiline::core

namespace awiline::core {
namespace {
bool Within(const std::filesystem::path& child, const std::filesystem::path& parent)
{
    auto c = child.begin();
    for (auto p = parent.begin(); p != parent.end(); ++p, ++c) {
        if (c == child.end() || *c != *p) return false;
    }
    return true;
}
}
StatusOr<Paths> Paths::Standalone(std::filesystem::path contents, std::filesystem::path data)
{
    const auto invalid = [](const std::string& detail) -> StatusOr<Paths> {
        return Status{ErrorCode::InvalidArgument, "Invalid standalone Awiline bundle: " + detail};
    };
    if (!contents.is_absolute() || !data.is_absolute()) return invalid("bundle and data root must be absolute");
    std::error_code ec;
    const auto resolved = std::filesystem::canonical(contents, ec);
    if (ec) return invalid("Contents is missing");
    const auto resolved_data = std::filesystem::weakly_canonical(data, ec);
    if (ec || Within(resolved_data, resolved.parent_path())) return invalid("data root must be outside the application");
    // New state must be created beneath an existing directory owned by this user.
    auto ancestor = resolved_data;
    while (!ancestor.empty() && !std::filesystem::exists(ancestor, ec)) ancestor = ancestor.parent_path();
    if (ancestor.empty() || ec) return invalid("data root cannot be inspected");
    struct stat ownership{};
    if (::stat(ancestor.c_str(), &ownership) != 0 || ownership.st_uid != getuid() || !S_ISDIR(ownership.st_mode))
        return invalid("data root is not owned by the current user");
    const auto marker = contents / "Resources/standalone-layout";
    const auto resolved_marker = std::filesystem::canonical(marker, ec);
    if (ec || !Within(resolved_marker, resolved / "Resources")) return invalid("layout marker is missing or escapes Resources");
    constexpr std::string_view expected_layout{"awiline-standalone-v1\n"};
    if (std::filesystem::file_size(marker, ec) != expected_layout.size() || ec)
        return invalid("layout marker is malformed");
    std::ifstream stream(marker, std::ios::binary);
    std::array<char, expected_layout.size() + 1> layout{};
    stream.read(layout.data(), layout.size());
    if (stream.bad() || std::string_view{layout.data(), static_cast<std::size_t>(stream.gcount())} != expected_layout)
        return invalid("layout marker is malformed");
    for (const auto& name : {"Helpers/awiline", "Frameworks/Python/bin/python3", "Frameworks/Wine/wine",
                             "Frameworks/Wine/server/wineserver", "Resources/app/scripts/awiline-doctor.py",
                             "Resources/app/scripts/awiline-launch.py", "Resources/app/scripts/awiline-library.py", "Resources/runtime-manifest.json"}) {
        const auto file = contents / name;
        const auto target = std::filesystem::canonical(file, ec);
        // A runtime/Python symlink may only point within its own payload.
        const std::string relative{name};
        const auto boundary_path = relative.starts_with("Frameworks/Python/") ? resolved / "Frameworks/Python"
            : relative.starts_with("Frameworks/Wine/") ? resolved / "Frameworks/Wine"
            : relative.starts_with("Resources/app/") ? resolved / "Resources/app"
            : relative.starts_with("Resources/") ? resolved / "Resources" : resolved / "Helpers";
        if (ec) return invalid("required resource is missing: " + relative);
        const auto boundary = std::filesystem::canonical(boundary_path, ec);
        if (ec || !Within(boundary, resolved) || !Within(target, resolved)
            || !Within(target, boundary) || !std::filesystem::is_regular_file(target, ec) || ec)
            return invalid("required resource is missing or escapes bundle: " + relative);
        if (!relative.starts_with("Resources/") && ::access(target.c_str(), X_OK) != 0)
            return invalid("required executable cannot run: " + relative);
    }
    for (const auto& name : {"Resources/app/launcher", "Resources/app/doctor", "Resources/support"}) {
        const auto target = std::filesystem::canonical(contents / name, ec);
        if (ec || !Within(target, resolved / "Resources") || !std::filesystem::is_directory(target, ec) || ec)
            return invalid("required resource directory is missing or escapes Resources: " + std::string{name});
    }
    Paths paths{data.lexically_normal()};
    paths.app_contents_ = contents.lexically_normal();
    return paths;
}
StatusOr<Paths> Paths::FromExecutable(const std::filesystem::path& executable, const std::filesystem::path& data)
{
    std::error_code ec;
    const auto resolved = std::filesystem::canonical(executable, ec);
    if (ec || resolved.filename() != "awiline" || resolved.parent_path().filename() != "Helpers")
        return Status{ErrorCode::InvalidArgument, "Invalid standalone Awiline helper location"};
    return Standalone(resolved.parent_path().parent_path(), data);
}
bool Paths::IsStandalone() const noexcept { return !app_contents_.empty(); }
std::filesystem::path Paths::AppContents() const { return app_contents_; }
std::filesystem::path Paths::CodeRoot() const { return IsStandalone() ? app_contents_ / "Resources/app" : RepositoryRoot(); }
std::filesystem::path Paths::PythonExecutable() const { return IsStandalone() ? app_contents_ / "Frameworks/Python/bin/python3" : std::filesystem::path{"/usr/bin/python3"}; }
std::filesystem::path Paths::RuntimeRoot() const { return IsStandalone() ? app_contents_ / "Frameworks/Wine" : DevRoot() / "build/wine-11.0-rosetta"; }
std::filesystem::path Paths::WineServerExecutable() const { return RuntimeRoot() / "server/wineserver"; }
}
