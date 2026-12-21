#pragma once

#include <filesystem>
#include "core/status_or.h"

namespace awiline::core {

class Paths {
public:
    explicit Paths(std::filesystem::path repository_root);

    [[nodiscard]] static Paths Development();
    [[nodiscard]] static StatusOr<Paths> Standalone(std::filesystem::path app_contents, std::filesystem::path data_root);
    [[nodiscard]] static StatusOr<Paths> FromExecutable(const std::filesystem::path& executable, const std::filesystem::path& data_root);
    [[nodiscard]] bool IsStandalone() const noexcept;
    [[nodiscard]] std::filesystem::path AppContents() const;
    [[nodiscard]] std::filesystem::path CodeRoot() const;
    [[nodiscard]] std::filesystem::path PythonExecutable() const;
    [[nodiscard]] std::filesystem::path RuntimeRoot() const;
    [[nodiscard]] std::filesystem::path WineServerExecutable() const;

    [[nodiscard]] const std::filesystem::path& RepositoryRoot() const noexcept;
    [[nodiscard]] std::filesystem::path DevRoot() const;
    [[nodiscard]] std::filesystem::path BottlesRoot() const;
    [[nodiscard]] std::filesystem::path LogsRoot() const;
    [[nodiscard]] std::filesystem::path WineExecutable() const;
    [[nodiscard]] std::filesystem::path LegacyWineExecutable() const;
    [[nodiscard]] std::filesystem::path TrackManiaWineExecutable() const;
    [[nodiscard]] std::filesystem::path VulkanWineExecutable() const;

private:
    std::filesystem::path repository_root_;
    std::filesystem::path app_contents_;
};

}  // namespace awiline::core
