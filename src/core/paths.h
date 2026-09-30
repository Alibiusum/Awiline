#pragma once

#include <filesystem>

namespace awiline::core {

class Paths {
public:
    explicit Paths(std::filesystem::path repository_root);

    [[nodiscard]] static Paths Development();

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
};

}  // namespace awiline::core
