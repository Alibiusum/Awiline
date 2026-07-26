#pragma once

#include "core/environment.h"
#include "core/status_or.h"

#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace awiline::process {

struct ProcessSpec {
    std::filesystem::path executable;
    std::vector<std::string> arguments;
    core::Environment environment;
    std::optional<std::filesystem::path> workingDirectory = std::nullopt;
};

enum class ProcessTerminationKind {
    Exited,
    Signaled,
};

struct ProcessResult {
    ProcessTerminationKind termination;
    int exitCode;
    int terminationSignal;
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
