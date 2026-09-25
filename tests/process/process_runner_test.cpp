#include "process/process_runner.h"
#include "support/fake_process_runner.h"

#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

namespace {

using awiline::core::ErrorCode;
using awiline::process::PosixProcessRunner;
using awiline::process::ProcessCleanupSpec;
using awiline::process::ProcessResult;
using awiline::process::ProcessSpec;
using awiline::process::ProcessTerminationKind;

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

std::filesystem::path ProbePath()
{
    return std::filesystem::path{AWILINE_PROCESS_PROBE_PATH};
}

std::filesystem::path TemporaryPath(std::string_view label)
{
    return std::filesystem::temp_directory_path()
        / ("awiline-" + std::string{label} + '-' + std::to_string(getpid()));
}

void RemoveIfPresent(const std::filesystem::path& path)
{
    std::error_code error;
    std::filesystem::remove(path, error);
}

void RemoveTreeIfPresent(const std::filesystem::path& path)
{
    std::error_code error;
    std::filesystem::remove_all(path, error);
}

bool ProcessExists(pid_t process)
{
    return kill(process, 0) == 0 || errno == EPERM;
}

bool WaitUntilGone(pid_t process)
{
    for (int attempt = 0; attempt < 500; ++attempt) {
        if (!ProcessExists(process)) {
            return true;
        }
        usleep(10'000);
    }
    return false;
}

std::vector<pid_t> ReadProcessIds(const std::filesystem::path& path)
{
    std::ifstream input(path);
    std::vector<pid_t> processes;
    pid_t process = 0;
    while (input >> process) {
        processes.push_back(process);
    }
    return processes;
}

pid_t SpawnCancellationSignaler(const std::filesystem::path& ready_path, int signal = SIGINT)
{
    const pid_t parent = getpid();
    const pid_t signaler = fork();
    if (signaler != 0) {
        return signaler;
    }

    for (int attempt = 0; attempt < 5'000; ++attempt) {
        if (access(ready_path.c_str(), F_OK) == 0) {
            kill(parent, signal);
            _exit(0);
        }
        usleep(1'000);
    }
    _exit(75);
}

pid_t SpawnUnrelatedProcess()
{
    const pid_t unrelated = fork();
    if (unrelated != 0) {
        return unrelated;
    }
    setpgid(0, 0);
    for (;;) {
        pause();
    }
}

std::string ReadFile(const std::filesystem::path& path)
{
    std::ifstream input(path, std::ios::binary);
    return std::string{std::istreambuf_iterator<char>{input}, std::istreambuf_iterator<char>{}};
}

std::string EncodeArguments(const std::vector<std::string>& arguments)
{
    std::string encoded;
    for (const std::string& argument : arguments) {
        encoded += "ARG " + std::to_string(argument.size()) + ':' + argument + '\n';
    }
    return encoded;
}

class ScopedParentEnvironment {
public:
    ScopedParentEnvironment(std::string key, std::string value)
        : key_(std::move(key))
    {
        if (const char* current = std::getenv(key_.c_str())) {
            original_ = current;
        }
        setenv(key_.c_str(), value.c_str(), 1);
    }

    ~ScopedParentEnvironment()
    {
        if (original_) {
            setenv(key_.c_str(), original_->c_str(), 1);
        } else {
            unsetenv(key_.c_str());
        }
    }

private:
    std::string key_;
    std::optional<std::string> original_;
};

void TestSuccessfulAndNonzeroExit(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;

    ProcessSpec zero_spec{ProbePath(), {"--exit", "0"}, {}};
    const auto zero_result = runner.Run(zero_spec);
    Expect(zero_result.ok(), "exit 0 process run succeeds", failures);
    if (zero_result.ok()) {
        Expect(zero_result.value().termination == ProcessTerminationKind::Exited,
               "exit 0 is normal termination", failures);
        Expect(zero_result.value().exitCode == 0, "exit 0 retains exit code", failures);
        Expect(zero_result.value().terminationSignal == 0, "exit 0 has no signal", failures);
    }

    ProcessSpec nonzero_spec{ProbePath(), {"--exit", "37"}, {}};
    const auto nonzero_result = runner.Run(nonzero_spec);
    Expect(nonzero_result.ok(), "exit 37 remains a successful process run", failures);
    if (nonzero_result.ok()) {
        Expect(nonzero_result.value().termination == ProcessTerminationKind::Exited,
               "exit 37 is normal termination", failures);
        Expect(nonzero_result.value().exitCode == 37, "exit 37 retains exit code", failures);
        Expect(nonzero_result.value().terminationSignal == 0, "exit 37 has no signal", failures);
    }
}

void TestArgumentPreservationAndNoShell(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;
    const std::filesystem::path report_path = TemporaryPath("argument-report");
    const std::filesystem::path injection_path = TemporaryPath("shell-injection-target");
    RemoveIfPresent(report_path);
    RemoveIfPresent(injection_path);

    const std::vector<std::string> literal_arguments{
        "hello world",
        "semicolon;value",
        "$HOME",
        "\"quoted value\"",
        "",
        "$(touch " + injection_path.string() + ")",
        "*",
        "&&",
        "|",
    };
    std::vector<std::string> probe_arguments{"--report", report_path.string()};
    probe_arguments.insert(probe_arguments.end(), literal_arguments.begin(), literal_arguments.end());

    const auto result = runner.Run(ProcessSpec{ProbePath(), probe_arguments, {}});
    Expect(result.ok(), "argument-report process runs", failures);
    Expect(ReadFile(report_path) == EncodeArguments(literal_arguments),
           "arguments arrive literally and in order", failures);
    Expect(!std::filesystem::exists(injection_path), "shell metacharacters do not execute", failures);

    RemoveIfPresent(report_path);
    RemoveIfPresent(injection_path);
}

void TestExplicitAndIsolatedEnvironment(std::vector<std::string>& failures)
{
    constexpr const char* key = "AWILINE_TEST_VALUE";
    ScopedParentEnvironment parent_environment{key, "parent-value"};
    PosixProcessRunner runner;

    const std::filesystem::path empty_report = TemporaryPath("empty-environment");
    RemoveIfPresent(empty_report);
    const auto empty_result = runner.Run(ProcessSpec{
        ProbePath(),
        {"--report-env", empty_report.string(), key},
        {},
    });
    Expect(empty_result.ok(), "empty-environment probe runs", failures);
    Expect(ReadFile(empty_report) == "UNSET\n", "empty Environment does not inherit parent", failures);

    const std::filesystem::path explicit_report = TemporaryPath("explicit-environment");
    RemoveIfPresent(explicit_report);
    awiline::core::Environment child_environment;
    Expect(child_environment.Set(key, "expected-value").ok(), "child environment accepts explicit value", failures);
    const auto explicit_result = runner.Run(ProcessSpec{
        ProbePath(),
        {"--report-env", explicit_report.string(), key},
        child_environment,
    });
    Expect(explicit_result.ok(), "explicit-environment probe runs", failures);
    Expect(ReadFile(explicit_report) == "VALUE 14:expected-value\n",
           "explicit child environment reaches probe", failures);
    const char* parent_value = std::getenv(key);
    Expect(parent_value != nullptr && std::string_view{parent_value} == "parent-value",
           "child environment does not mutate parent", failures);

    RemoveIfPresent(empty_report);
    RemoveIfPresent(explicit_report);
}

void TestInvalidAndMissingExecutables(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;

    const auto empty_result = runner.Run(ProcessSpec{{}, {}, {}});
    Expect(!empty_result.ok(), "empty executable is rejected", failures);
    Expect(empty_result.status().code() == ErrorCode::InvalidArgument,
           "empty executable uses InvalidArgument", failures);

    const auto relative_result = runner.Run(ProcessSpec{"./some-program", {}, {}});
    Expect(!relative_result.ok(), "relative executable is rejected", failures);
    Expect(relative_result.status().code() == ErrorCode::InvalidArgument,
           "relative executable uses InvalidArgument", failures);

    const std::filesystem::path nonexistent = TemporaryPath("nonexistent-executable");
    RemoveIfPresent(nonexistent);
    const auto nonexistent_result = runner.Run(ProcessSpec{nonexistent, {}, {}});
    Expect(!nonexistent_result.ok(), "nonexistent executable returns an error", failures);
    Expect(nonexistent_result.status().code() == ErrorCode::ProcessSpawnFailed,
           "nonexistent executable uses ProcessSpawnFailed", failures);

    const std::string nul_argument{"before\0after", 12};
    const auto nul_result = runner.Run(ProcessSpec{ProbePath(), {nul_argument}, {}});
    Expect(!nul_result.ok(), "embedded NUL argument is rejected", failures);
    Expect(nul_result.status().code() == ErrorCode::InvalidArgument,
           "embedded NUL argument uses InvalidArgument", failures);
}

void TestSignalTermination(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;
    const auto result = runner.Run(ProcessSpec{
        ProbePath(),
        {"--raise-signal", std::to_string(SIGTERM)},
        {},
    });
    Expect(result.ok(), "signal termination remains a successful process run", failures);
    if (result.ok()) {
        Expect(result.value().termination == ProcessTerminationKind::Signaled,
               "signal termination kind is Signaled", failures);
        Expect(result.value().exitCode == -1, "signal termination uses exit sentinel", failures);
        Expect(result.value().terminationSignal == SIGTERM, "signal termination retains signal", failures);
    }
}

void TestCancellationTerminatesOwnedTreeOnly(std::vector<std::string>& failures)
{
    constexpr const char* environment_key = "AWILINE_CANCELLATION_PARENT";
    ScopedParentEnvironment parent_environment{environment_key, "unchanged"};
    PosixProcessRunner runner;
    const std::filesystem::path parent_before = std::filesystem::current_path();
    const std::filesystem::path process_report = TemporaryPath("cancellation-processes");
    const std::filesystem::path cleanup_report = TemporaryPath("cancellation-cleanup");
    RemoveIfPresent(process_report);
    RemoveIfPresent(cleanup_report);

    const pid_t unrelated = SpawnUnrelatedProcess();
    const pid_t signaler = SpawnCancellationSignaler(process_report);
    const auto result = runner.Run(ProcessSpec{
        ProbePath(),
        {"--spawn-descendant-and-wait", process_report.string()},
        {},
        std::nullopt,
        ProcessCleanupSpec{
            ProbePath(),
            {"--write-marker", cleanup_report.string()},
            {},
            std::nullopt,
        },
    });

    int signaler_status = 0;
    waitpid(signaler, &signaler_status, 0);
    const std::vector<pid_t> owned_processes = ReadProcessIds(process_report);

    Expect(WIFEXITED(signaler_status) && WEXITSTATUS(signaler_status) == 0,
           "cancellation signaler observes a ready child", failures);
    Expect(result.ok(), "cancellation is represented as a process result", failures);
    if (result.ok()) {
        Expect(result.value().termination == ProcessTerminationKind::Cancelled,
               "cancellation has an explicit termination kind", failures);
        Expect(result.value().exitCode == -1, "cancellation uses exit sentinel", failures);
        Expect(result.value().terminationSignal == SIGINT,
               "cancellation retains SIGINT", failures);
        Expect(result.value().cleanupSucceeded,
               "cancellation cleanup command succeeds", failures);
    }
    Expect(ReadFile(cleanup_report) == "CLEANUP\n",
           "cancellation executes the configured cleanup command", failures);
    Expect(owned_processes.size() == 2, "probe reports child and descendant", failures);
    for (const pid_t owned_process : owned_processes) {
        Expect(WaitUntilGone(owned_process),
               "cancellation terminates each owned process", failures);
    }
    Expect(ProcessExists(unrelated), "unrelated process survives cancellation", failures);
    Expect(std::filesystem::current_path() == parent_before,
           "cancellation leaves parent working directory unchanged", failures);
    const char* parent_value = std::getenv(environment_key);
    Expect(parent_value != nullptr && std::string_view{parent_value} == "unchanged",
           "cancellation leaves parent environment unchanged", failures);

    kill(unrelated, SIGTERM);
    waitpid(unrelated, nullptr, 0);
    RemoveIfPresent(process_report);
    RemoveIfPresent(cleanup_report);
}

void CheckDelayedCancellation(
    ProcessSpec spec,
    std::string_view label,
    bool cleanup_expected,
    std::vector<std::string>& failures)
{
    const std::filesystem::path ready = TemporaryPath(std::string{label} + "-ready");
    const std::filesystem::path report = TemporaryPath(std::string{label} + "-report");
    RemoveIfPresent(ready);
    RemoveIfPresent(report);
    spec.arguments = {"--delayed-termination-cleanup", ready.string(), report.string(), "2500"};

    const pid_t signaler = SpawnCancellationSignaler(ready);
    PosixProcessRunner runner;
    const auto result = runner.Run(spec);
    int signaler_status = 0;
    waitpid(signaler, &signaler_status, 0);

    Expect(WIFEXITED(signaler_status) && WEXITSTATUS(signaler_status) == 0,
           std::string{label} + " signaler observes the ready child", failures);
    Expect(result.ok() && result.value().termination == ProcessTerminationKind::Cancelled
               && result.value().terminationSignal == SIGINT,
           std::string{label} + " retains cancellation status", failures);
    Expect(std::filesystem::exists(report) == cleanup_expected,
           std::string{label} + " respects the configured grace before killing the child", failures);
    if (cleanup_expected) {
        Expect(ReadFile(report) == "CLEANUP\n",
               std::string{label} + " permits the final cleanup report", failures);
    }
    RemoveIfPresent(ready);
    RemoveIfPresent(report);
}

void TestCancellationGracePeriod(std::vector<std::string>& failures)
{
    ProcessSpec spec{ProbePath(), {}, {}};
    Expect(spec.cancellationGracePeriod == std::chrono::seconds{2},
           "ordinary processes retain the existing two-second cancellation grace", failures);
    CheckDelayedCancellation(spec, "default-cancellation-grace", false, failures);

    spec.cancellationGracePeriod = std::chrono::seconds{4};
    CheckDelayedCancellation(spec, "longer-cancellation-grace", true, failures);

    spec.cancellationGracePeriod = std::chrono::milliseconds{0};
    CheckDelayedCancellation(spec, "zero-cancellation-grace", false, failures);

    spec.cancellationGracePeriod = std::chrono::milliseconds{-1};
    spec.arguments = {"--exit", "0"};
    PosixProcessRunner runner;
    const auto invalid = runner.Run(spec);
    Expect(!invalid.ok() && invalid.status().code() == ErrorCode::InvalidArgument,
           "negative cancellation grace is rejected before starting a child", failures);
}

volatile std::sig_atomic_t g_observed_sigterm = 0;

extern "C" void ObserveSigterm(int)
{
    g_observed_sigterm = 1;
}

void TestOptInSigtermCancellation(std::vector<std::string>& failures)
{
    struct sigaction observer {};
    observer.sa_handler = ObserveSigterm;
    sigemptyset(&observer.sa_mask);
    struct sigaction previous {};
    const bool observer_installed = sigaction(SIGTERM, &observer, &previous) == 0;
    Expect(observer_installed, "SIGTERM test observer installs", failures);
    if (!observer_installed) {
        return;
    }

    ProcessSpec spec{ProbePath(), {}, {}};
    Expect(!spec.handleSigtermCancellation,
           "ordinary processes do not opt in to SIGTERM cancellation", failures);
    for (const bool handle_sigterm : {false, true}) {
        const std::string label = handle_sigterm ? "sigterm-opt-in" : "sigterm-default";
        const std::filesystem::path ready = TemporaryPath(label + "-ready");
        const std::filesystem::path report = TemporaryPath(label + "-report");
        RemoveIfPresent(ready);
        RemoveIfPresent(report);
        spec.arguments = {"--delayed-termination-cleanup", ready.string(), report.string(), "100"};
        spec.handleSigtermCancellation = handle_sigterm;
        g_observed_sigterm = 0;

        const pid_t signaler = SpawnCancellationSignaler(ready, SIGTERM);
        PosixProcessRunner runner;
        const auto result = runner.Run(spec);
        int signaler_status = 0;
        waitpid(signaler, &signaler_status, 0);
        Expect(WIFEXITED(signaler_status) && WEXITSTATUS(signaler_status) == 0,
               label + " signaler observes the ready child", failures);
        Expect(result.ok(), label + " returns a process result", failures);
        if (result.ok()) {
            Expect(result.value().termination == (handle_sigterm
                       ? ProcessTerminationKind::Cancelled : ProcessTerminationKind::Exited),
                   label + " retains the expected termination behavior", failures);
            Expect(result.value().terminationSignal == (handle_sigterm ? SIGTERM : 0),
                   label + " retains the expected termination signal", failures);
            if (!handle_sigterm) {
                Expect(result.value().exitCode == 79,
                       "default SIGTERM handler lets the child reach its bounded timeout", failures);
            }
        }
        Expect((g_observed_sigterm != 0) == !handle_sigterm,
               label + " uses the appropriate SIGTERM handler", failures);
        Expect(std::filesystem::exists(report) == handle_sigterm,
               label + " performs child cleanup only when SIGTERM cancellation is enabled", failures);
        if (handle_sigterm) {
            Expect(ReadFile(report) == "CLEANUP\n",
                   "SIGTERM cancellation waits for the child's final cleanup report", failures);
        }
        struct sigaction restored {};
        const bool read_handler = sigaction(SIGTERM, nullptr, &restored) == 0;
        Expect(read_handler && restored.sa_handler == ObserveSigterm,
               label + " restores the caller's SIGTERM handler", failures);
        RemoveIfPresent(ready);
        RemoveIfPresent(report);
    }
    sigaction(SIGTERM, &previous, nullptr);
}

void TestWorkingDirectory(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;
    const std::filesystem::path parent_before = std::filesystem::current_path();
    const std::filesystem::path child_directory = TemporaryPath("child cwd with spaces");
    const std::filesystem::path report_path = TemporaryPath("cwd-report");
    RemoveTreeIfPresent(child_directory);
    RemoveIfPresent(report_path);
    std::filesystem::create_directories(child_directory);

    const auto result = runner.Run(ProcessSpec{
        ProbePath(),
        {"--report-cwd", report_path.string()},
        {},
        child_directory,
    });
    Expect(result.ok(), "working-directory probe runs", failures);
    if (result.ok()) {
        Expect(
            result.value().termination == ProcessTerminationKind::Exited
                && result.value().exitCode == 0,
            "working-directory probe exits successfully",
            failures);
    }
    Expect(
        ReadFile(report_path) == std::filesystem::canonical(child_directory).string() + '\n',
        "child sees requested working directory including spaces",
        failures);
    Expect(
        std::filesystem::current_path() == parent_before,
        "parent working directory remains unchanged",
        failures);

    RemoveIfPresent(report_path);
    RemoveTreeIfPresent(child_directory);
}

void TestInvalidWorkingDirectories(std::vector<std::string>& failures)
{
    PosixProcessRunner runner;
    const auto relative = runner.Run(ProcessSpec{
        ProbePath(),
        {"--exit", "0"},
        {},
        "relative/directory",
    });
    Expect(!relative.ok(), "relative working directory is rejected", failures);
    if (!relative.ok()) {
        Expect(
            relative.status().code() == ErrorCode::InvalidArgument,
            "relative working directory uses InvalidArgument",
            failures);
    }

    const std::filesystem::path nonexistent = TemporaryPath("missing-working-directory");
    RemoveTreeIfPresent(nonexistent);
    const auto missing = runner.Run(ProcessSpec{
        ProbePath(),
        {"--exit", "0"},
        {},
        nonexistent,
    });
    Expect(!missing.ok(), "nonexistent working directory is rejected", failures);
    if (!missing.ok()) {
        Expect(
            missing.status().code() == ErrorCode::InvalidArgument,
            "nonexistent working directory uses InvalidArgument",
            failures);
    }

    const std::filesystem::path regular_file = TemporaryPath("working-directory-file");
    RemoveIfPresent(regular_file);
    {
        std::ofstream output(regular_file);
        output << "not a directory\n";
    }
    const auto file = runner.Run(ProcessSpec{
        ProbePath(),
        {"--exit", "0"},
        {},
        regular_file,
    });
    Expect(!file.ok(), "regular-file working directory is rejected", failures);
    if (!file.ok()) {
        Expect(
            file.status().code() == ErrorCode::InvalidArgument,
            "regular-file working directory uses InvalidArgument",
            failures);
    }
    RemoveIfPresent(regular_file);

    const std::string nul_value{"/tmp/awiline\0invalid", 20};
    const auto nul = runner.Run(ProcessSpec{
        ProbePath(),
        {"--exit", "0"},
        {},
        std::filesystem::path{nul_value},
    });
    Expect(!nul.ok(), "working directory with embedded NUL is rejected", failures);
    if (!nul.ok()) {
        Expect(
            nul.status().code() == ErrorCode::InvalidArgument,
            "NUL working directory uses InvalidArgument",
            failures);
    }
}

void TestFakeProcessRunner(std::vector<std::string>& failures)
{
    awiline::test::FakeProcessRunner fake;
    ProcessSpec spec{ProbePath(), {"literal argument"}, {}};
    const auto default_result = fake.Run(spec);
    Expect(default_result.ok(), "fake runner returns configurable default result", failures);
    Expect(fake.Calls().size() == 1, "fake runner captures calls", failures);
    Expect(fake.Calls().front().arguments == spec.arguments, "fake runner retains captured spec", failures);

    fake.SetResult(ProcessResult{ProcessTerminationKind::Exited, 37, 0});
    const auto configured_result = fake.Run(spec);
    Expect(configured_result.ok() && configured_result.value().exitCode == 37,
           "fake runner returns configured ProcessResult", failures);

    fake.SetError(awiline::core::Status{ErrorCode::ProcessSpawnFailed, "configured failure"});
    const auto configured_error = fake.Run(spec);
    Expect(!configured_error.ok(), "fake runner returns configured Status error", failures);
    Expect(configured_error.status().code() == ErrorCode::ProcessSpawnFailed,
           "fake runner retains configured error code", failures);
}

}  // namespace

void RunProcessRunnerTests(std::vector<std::string>& failures)
{
    TestSuccessfulAndNonzeroExit(failures);
    TestArgumentPreservationAndNoShell(failures);
    TestExplicitAndIsolatedEnvironment(failures);
    TestInvalidAndMissingExecutables(failures);
    TestSignalTermination(failures);
    TestCancellationTerminatesOwnedTreeOnly(failures);
    TestCancellationGracePeriod(failures);
    TestOptInSigtermCancellation(failures);
    TestWorkingDirectory(failures);
    TestInvalidWorkingDirectories(failures);
    TestFakeProcessRunner(failures);
}
