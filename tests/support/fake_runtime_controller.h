#pragma once

#include "runtime/runtime_controller.h"

#include <optional>
#include <utility>
#include <vector>

namespace awiline::test {

struct RuntimeBottleCall {
    bottle::BottleMetadata metadata;
    std::filesystem::path prefix;
};

struct RuntimeRunCall {
    bottle::BottleMetadata metadata;
    std::filesystem::path prefix;
    std::filesystem::path windowsExecutable;
    std::vector<std::string> arguments;
    std::optional<std::filesystem::path> workingDirectory;
};

class FakeRuntimeController final : public runtime::IRuntimeController {
public:
    core::Status Bootstrap(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) override
    {
        bootstrap_calls_.push_back(RuntimeBottleCall{metadata, prefix});
        return bootstrap_status_;
    }

    core::Status CheckHealth(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix) const override
    {
        health_calls_.push_back(RuntimeBottleCall{metadata, prefix});
        return health_status_;
    }

    core::StatusOr<process::ProcessResult> Run(
        const bottle::BottleMetadata& metadata,
        const std::filesystem::path& prefix,
        const std::filesystem::path& windows_executable,
        const std::vector<std::string>& arguments,
        const std::optional<std::filesystem::path>& working_directory) override
    {
        run_calls_.push_back(RuntimeRunCall{
            metadata,
            prefix,
            windows_executable,
            arguments,
            working_directory,
        });
        return run_result_;
    }

    void SetBootstrapStatus(core::Status status)
    {
        bootstrap_status_ = std::move(status);
    }

    void SetHealthStatus(core::Status status)
    {
        health_status_ = std::move(status);
    }

    void SetRunResult(core::StatusOr<process::ProcessResult> result)
    {
        run_result_ = std::move(result);
    }

    [[nodiscard]] const std::vector<RuntimeBottleCall>& BootstrapCalls() const noexcept
    {
        return bootstrap_calls_;
    }

    [[nodiscard]] const std::vector<RuntimeBottleCall>& HealthCalls() const noexcept
    {
        return health_calls_;
    }

    [[nodiscard]] const std::vector<RuntimeRunCall>& RunCalls() const noexcept
    {
        return run_calls_;
    }

private:
    core::Status bootstrap_status_ = core::Status::Ok();
    core::Status health_status_ = core::Status::Ok();
    core::StatusOr<process::ProcessResult> run_result_{
        process::ProcessResult{process::ProcessTerminationKind::Exited, 0, 0},
    };
    std::vector<RuntimeBottleCall> bootstrap_calls_;
    mutable std::vector<RuntimeBottleCall> health_calls_;
    std::vector<RuntimeRunCall> run_calls_;
};

}  // namespace awiline::test
