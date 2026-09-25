#pragma once

#include "core/environment.h"
#include "core/status_or.h"

#include <chrono>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace awiline::process {

struct ProcessCleanupSpec {
    std::filesystem::path executable;
    std::vector<std::string> arguments;
    core::Environment environment;
    std::optional<std::filesystem::path> workingDirectory = std::nullopt;
};

struct ProcessSpec {
    std::filesystem::path executable;
    std::vector<std::string> arguments;
    core::Environment environment;
    std::optional<std::filesystem::path> workingDirectory = std::nullopt;
    std::optional<ProcessCleanupSpec> cancellationCleanup = std::nullopt;
    // Time allowed after SIGTERM before forcibly stopping the child process group.
    std::chrono::milliseconds cancellationGracePeriod{std::chrono::seconds{2}};
    bool handleSigtermCancellation = false;
};

enum class ProcessTerminationKind {
    Exited,
    Signaled,
    Cancelled,
};

struct ProcessResult {
    ProcessTerminationKind termination;
    int exitCode;
    int terminationSignal;
    bool cleanupSucceeded = true;
};

class IProcessRunner {
public:
    virtual ~IProcessRunner() = default;

    virtual core::StatusOr<ProcessResult> Run(const ProcessSpec& spec) = 0;
};

class PosixProcessRunner final : public IProcessRunner {
public:
    core::StatusOr<ProcessResult> Run(const ProcessSpec& spec) override;
};

}  // namespace awiline::process
