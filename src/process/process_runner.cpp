#include "process/process_runner.h"

#include <Availability.h>
#include <chrono>
#include <cerrno>
#include <csignal>
#include <cstring>
#include <spawn.h>
#include <string>
#include <thread>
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

struct LaunchSpec {
    const std::filesystem::path& executable;
    const std::vector<std::string>& arguments;
    const core::Environment& environment;
    const std::optional<std::filesystem::path>& workingDirectory;
};

core::Status ValidateLaunchSpec(const LaunchSpec& spec, std::string_view description)
{
    if (spec.executable.empty()) {
        return InvalidSpec(std::string{description} + " executable must not be empty");
    }
    if (!spec.executable.is_absolute()) {
        return InvalidSpec(std::string{description} + " executable must be an absolute path");
    }

    if (ContainsNul(spec.executable.native())) {
        return InvalidSpec(std::string{description} + " executable must not contain NUL");
    }
    for (const std::string& argument : spec.arguments) {
        if (ContainsNul(argument)) {
            return InvalidSpec(std::string{description} + " argument must not contain NUL");
        }
    }
    if (!spec.workingDirectory) {
        return core::Status::Ok();
    }
    if (!spec.workingDirectory->is_absolute()) {
        return InvalidSpec(std::string{description} + " working directory must be an absolute path");
    }
    const std::string working_directory = spec.workingDirectory->native();
    if (ContainsNul(working_directory)) {
        return InvalidSpec(std::string{description} + " working directory must not contain NUL");
    }
    std::error_code directory_error;
    if (!std::filesystem::is_directory(*spec.workingDirectory, directory_error)) {
        std::string message =
            std::string{description} + " working directory must be an existing directory: '"
            + working_directory + "'";
        if (directory_error) {
            message += ": " + directory_error.message();
        }
        return InvalidSpec(std::move(message));
    }
    return core::Status::Ok();
}

core::StatusOr<pid_t> SpawnInNewProcessGroup(const LaunchSpec& spec)
{
    const std::string executable = spec.executable.native();
    std::vector<std::string> argument_storage;
    argument_storage.reserve(spec.arguments.size() + 1);
    argument_storage.push_back(executable);
    argument_storage.insert(argument_storage.end(), spec.arguments.begin(), spec.arguments.end());
    std::vector<char*> argv = BuildPointers(argument_storage);

    std::vector<std::string> environment_storage = spec.environment.ToEntries();
    std::vector<char*> envp = BuildPointers(environment_storage);

    posix_spawn_file_actions_t file_actions;
    posix_spawn_file_actions_t* file_actions_pointer = nullptr;
    if (spec.workingDirectory) {
        int actions_error = posix_spawn_file_actions_init(&file_actions);
        if (actions_error != 0) {
            return core::Status{
                core::ErrorCode::ProcessSpawnFailed,
                "failed to initialize process file actions: "
                    + std::string{std::strerror(actions_error)},
            };
        }
#if __MAC_OS_X_VERSION_MAX_ALLOWED >= 260000
        actions_error =
            posix_spawn_file_actions_addchdir(&file_actions, spec.workingDirectory->c_str());
#else
        actions_error =
            posix_spawn_file_actions_addchdir_np(&file_actions, spec.workingDirectory->c_str());
#endif
        if (actions_error != 0) {
            posix_spawn_file_actions_destroy(&file_actions);
            return core::Status{
                core::ErrorCode::ProcessSpawnFailed,
                "failed to set child working directory: "
                    + std::string{std::strerror(actions_error)},
            };
        }
        file_actions_pointer = &file_actions;
    }

    posix_spawnattr_t attributes;
    int attribute_error = posix_spawnattr_init(&attributes);
    if (attribute_error != 0) {
        if (file_actions_pointer != nullptr) {
            posix_spawn_file_actions_destroy(&file_actions);
        }
        return core::Status{
            core::ErrorCode::ProcessSpawnFailed,
            "failed to initialize process attributes: "
                + std::string{std::strerror(attribute_error)},
        };
    }
    attribute_error = posix_spawnattr_setpgroup(&attributes, 0);
    if (attribute_error == 0) {
        attribute_error = posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP);
    }
    if (attribute_error != 0) {
        posix_spawnattr_destroy(&attributes);
        if (file_actions_pointer != nullptr) {
            posix_spawn_file_actions_destroy(&file_actions);
        }
        return core::Status{
            core::ErrorCode::ProcessSpawnFailed,
            "failed to configure child process group: "
                + std::string{std::strerror(attribute_error)},
        };
    }

    pid_t child_pid = 0;
    const int spawn_error = posix_spawn(
        &child_pid,
        executable.c_str(),
        file_actions_pointer,
        &attributes,
        argv.data(),
        envp.data());
    posix_spawnattr_destroy(&attributes);
    if (file_actions_pointer != nullptr) {
        posix_spawn_file_actions_destroy(&file_actions);
    }
    if (spawn_error != 0) {
        return core::Status{
            core::ErrorCode::ProcessSpawnFailed,
            "failed to spawn '" + executable + "': " + std::strerror(spawn_error),
        };
    }
    return child_pid;
}

volatile std::sig_atomic_t g_cancellation_signal = 0;

extern "C" void RecordCancellationSignal(int signal)
{
    g_cancellation_signal = signal;
}

class ScopedCancellationHandlers {
public:
    explicit ScopedCancellationHandlers(bool handle_sigterm)
        : handle_sigterm_(handle_sigterm)
    {
        g_cancellation_signal = 0;
        struct sigaction action {};
        action.sa_handler = RecordCancellationSignal;
        sigemptyset(&action.sa_mask);
        sigint_installed_ = sigaction(SIGINT, &action, &previous_sigint_) == 0;
        if (sigint_installed_ && handle_sigterm_) {
            sigterm_installed_ = sigaction(SIGTERM, &action, &previous_sigterm_) == 0;
        }
    }

    ~ScopedCancellationHandlers()
    {
        if (sigterm_installed_) {
            sigaction(SIGTERM, &previous_sigterm_, nullptr);
        }
        if (sigint_installed_) {
            sigaction(SIGINT, &previous_sigint_, nullptr);
        }
        g_cancellation_signal = 0;
    }

    [[nodiscard]] bool installed() const noexcept
    {
        return sigint_installed_ && (!handle_sigterm_ || sigterm_installed_);
    }

private:
    struct sigaction previous_sigint_ {};
    struct sigaction previous_sigterm_ {};
    bool handle_sigterm_ = false;
    bool sigint_installed_ = false;
    bool sigterm_installed_ = false;
};

bool ProcessGroupExists(pid_t process_group)
{
    return kill(-process_group, 0) == 0 || errno == EPERM;
}

void StopProcessGroup(
    pid_t process_group,
    pid_t child_pid,
    int& wait_status,
    bool& child_reaped,
    std::chrono::milliseconds grace_period = std::chrono::seconds{2})
{
    kill(-process_group, SIGTERM);
    const auto deadline = std::chrono::steady_clock::now() + grace_period;
    while (std::chrono::steady_clock::now() < deadline) {
        if (!child_reaped) {
            const pid_t wait_result = waitpid(child_pid, &wait_status, WNOHANG);
            child_reaped = wait_result == child_pid || (wait_result == -1 && errno == ECHILD);
        }
        if (child_reaped && !ProcessGroupExists(process_group)) {
            return;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds{10});
    }

    if (ProcessGroupExists(process_group)) {
        kill(-process_group, SIGKILL);
    }
    if (!child_reaped) {
        while (waitpid(child_pid, &wait_status, 0) == -1 && errno == EINTR) {
        }
        child_reaped = true;
    }
}

bool RunCancellationCleanup(const ProcessCleanupSpec& cleanup)
{
    const LaunchSpec launch{
        cleanup.executable,
        cleanup.arguments,
        cleanup.environment,
        cleanup.workingDirectory,
    };
    const auto child = SpawnInNewProcessGroup(launch);
    if (!child.ok()) {
        return false;
    }

    int wait_status = 0;
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds{2};
    while (std::chrono::steady_clock::now() < deadline) {
        const pid_t wait_result = waitpid(child.value(), &wait_status, WNOHANG);
        if (wait_result == child.value()) {
            return WIFEXITED(wait_status) && WEXITSTATUS(wait_status) == 0;
        }
        if (wait_result == -1 && errno != EINTR) {
            return false;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds{10});
    }

    bool child_reaped = false;
    StopProcessGroup(child.value(), child.value(), wait_status, child_reaped);
    return false;
}

}  // namespace

core::StatusOr<ProcessResult> PosixProcessRunner::Run(const ProcessSpec& spec)
{
    const LaunchSpec launch{spec.executable, spec.arguments, spec.environment, spec.workingDirectory};
    const core::Status validation = ValidateLaunchSpec(launch, "process");
    if (!validation.ok()) {
        return validation;
    }
    if (spec.cancellationGracePeriod < std::chrono::milliseconds::zero()) {
        return InvalidSpec("cancellation grace period must not be negative");
    }
    if (spec.cancellationCleanup) {
        const LaunchSpec cleanup_launch{
            spec.cancellationCleanup->executable,
            spec.cancellationCleanup->arguments,
            spec.cancellationCleanup->environment,
            spec.cancellationCleanup->workingDirectory,
        };
        const core::Status cleanup_validation =
            ValidateLaunchSpec(cleanup_launch, "cancellation cleanup");
        if (!cleanup_validation.ok()) {
            return cleanup_validation;
        }
    }

    ScopedCancellationHandlers interrupt_handler{spec.handleSigtermCancellation};
    if (!interrupt_handler.installed()) {
        return core::Status{
            core::ErrorCode::ProcessSpawnFailed,
            std::string{spec.handleSigtermCancellation
                    ? "failed to install cancellation signal handlers: "
                    : "failed to install SIGINT handler: "}
                + std::strerror(errno),
        };
    }
    const auto child = SpawnInNewProcessGroup(launch);
    if (!child.ok()) {
        return child.status();
    }

    const pid_t child_pid = child.value();
    int wait_status = 0;
    pid_t wait_result = waitpid(child_pid, &wait_status, 0);
    while (wait_result == -1 && errno == EINTR && g_cancellation_signal == 0) {
        wait_result = waitpid(child_pid, &wait_status, 0);
    }

    if (g_cancellation_signal != 0) {
        const int cancellation_signal = g_cancellation_signal;
        const bool cleanup_succeeded =
            !spec.cancellationCleanup || RunCancellationCleanup(*spec.cancellationCleanup);
        bool child_reaped = wait_result == child_pid;
        StopProcessGroup(
            child_pid, child_pid, wait_status, child_reaped, spec.cancellationGracePeriod);
        return ProcessResult{
            ProcessTerminationKind::Cancelled,
            -1,
            cancellation_signal,
            cleanup_succeeded,
        };
    }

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
