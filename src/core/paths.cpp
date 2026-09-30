#include "core/paths.h"

namespace awiline::core {

Paths::Paths(std::filesystem::path repository_root)
    : repository_root_(repository_root.lexically_normal())
{
}

Paths Paths::Development()
{
    return Paths{std::filesystem::path{AWILINE_DEVELOPMENT_ROOT}};
}

const std::filesystem::path& Paths::RepositoryRoot() const noexcept
{
    return repository_root_;
}

std::filesystem::path Paths::DevRoot() const
{
    return repository_root_ / ".awiline-dev";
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
    return DevRoot() / "build" / "wine-11.0-rosetta" / "wine";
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
