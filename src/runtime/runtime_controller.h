#pragma once

#include "bottle/bottle_metadata.h"
#include "core/environment.h"
#include "process/process_runner.h"
#include "runtime/runtime_catalog.h"

#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace awiline::runtime {

[[nodiscard]] core::Environment BuildControlledHostEnvironment();

class IRuntimeController {
public:
    virtual ~IRuntimeController() = default;

    virtual core::Status Bootstrap(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) = 0;
    [[nodiscard]] virtual core::Status CheckHealth(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) const = 0;
    virtual core::StatusOr<process::ProcessResult> ProbeRuntime(
        const bottle::RuntimeId& runtime_id,
        const std::filesystem::path& explicit_prefix) = 0;
    virtual core::StatusOr<process::ProcessResult> Run(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix,
        const std::filesystem::path& windows_executable,
        const std::vector<std::string>& arguments,
        const std::optional<std::filesystem::path>& working_directory) = 0;
};

class RuntimeController final : public IRuntimeController {
public:
    RuntimeController(
        const RuntimeCatalog& catalog,
        process::IProcessRunner& process_runner,
        core::Environment base_environment);

    core::Status Bootstrap(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) override;
    [[nodiscard]] core::Status CheckHealth(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) const override;
    core::StatusOr<process::ProcessResult> ProbeRuntime(
        const bottle::RuntimeId& runtime_id,
        const std::filesystem::path& explicit_prefix) override;
    core::StatusOr<process::ProcessResult> Run(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix,
        const std::filesystem::path& windows_executable,
        const std::vector<std::string>& arguments,
        const std::optional<std::filesystem::path>& working_directory) override;

private:
    [[nodiscard]] core::Environment WineEnvironment(
        const std::filesystem::path& prefix,
        bool bootstrap,
        bottle::BootstrapAddonPolicy policy) const;

    const RuntimeCatalog& catalog_;
    process::IProcessRunner& process_runner_;
    core::Environment base_environment_;
};

}  // namespace awiline::runtime
