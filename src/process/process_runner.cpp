#include "process/process_runner.h"

#include <cerrno>
#include <cstring>
#include <spawn.h>
#include <string>
#include <sys/wait.h>
#include <utility>
#include <vector>

namespace awiline::process {
namespace {

bool ContainsNul(const std::string& value)
{
    return value.find('\0') != std::string::npos;
}

std::vector<char*> BuildPointers(std::vector<std::string>& storage)
{
    std::vector<char*> pointers;
    pointers.reserve(storage.size() + 1);
    for (std::string& value : storage) {
        pointers.push_back(value.data());
    }
    pointers.push_back(nullptr);
    return pointers;
}

core::Status InvalidSpec(std::string message)
{
    return core::Status{core::ErrorCode::InvalidArgument, std::move(message)};
}

}  // namespace

core::StatusOr<ProcessResult> PosixProcessRunner::Run(const ProcessSpec& spec)
{
    if (spec.executable.empty()) {
        return InvalidSpec("process executable must not be empty");
    }
    if (!spec.executable.is_absolute()) {
        return InvalidSpec("process executable must be an absolute path");
    }

    const std::string executable = spec.executable.native();
    if (ContainsNul(executable)) {
        return InvalidSpec("process executable must not contain NUL");
    }
    for (const std::string& argument : spec.arguments) {
        if (ContainsNul(argument)) {
            return InvalidSpec("process argument must not contain NUL");
        }
    }

    std::vector<std::string> argument_storage;
    argument_storage.reserve(spec.arguments.size() + 1);
    argument_storage.push_back(executable);
    argument_storage.insert(argument_storage.end(), spec.arguments.begin(), spec.arguments.end());
    std::vector<char*> argv = BuildPointers(argument_storage);

    std::vector<std::string> environment_storage = spec.environment.ToEntries();
    std::vector<char*> envp = BuildPointers(environment_storage);

    pid_t child_pid = 0;
    const int spawn_error = posix_spawn(
        &child_pid,
        executable.c_str(),
        nullptr,
        nullptr,
        argv.data(),
        envp.data());
    if (spawn_error != 0) {
        return core::Status{
            core::ErrorCode::ProcessSpawnFailed,
            "failed to spawn '" + executable + "': " + std::strerror(spawn_error),
        };
    }

    int wait_status = 0;
    pid_t wait_result = 0;
    do {
        wait_result = waitpid(child_pid, &wait_status, 0);
    } while (wait_result == -1 && errno == EINTR);

    if (wait_result == -1) {
        const int wait_error = errno;
        return core::Status{
            core::ErrorCode::ProcessFailed,
            "failed to wait for process " + std::to_string(child_pid) + ": " + std::strerror(wait_error),
        };
    }
    if (WIFEXITED(wait_status)) {
        return ProcessResult{ProcessTerminationKind::Exited, WEXITSTATUS(wait_status), 0};
    }
    if (WIFSIGNALED(wait_status)) {
        return ProcessResult{ProcessTerminationKind::Signaled, -1, WTERMSIG(wait_status)};
    }

    return core::Status{
        core::ErrorCode::InternalInvariantViolation,
        "process wait completed without exit or signal termination",
    };
}

}  // namespace awiline::process
