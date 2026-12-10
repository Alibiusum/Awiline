#include "cli/cli.h"
#include "launcher/launch_plan.h"

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <ostream>
#include <string_view>
#include <system_error>
#include <unistd.h>

namespace awiline::cli {
namespace {

constexpr std::string_view kVersion = "0.0.3-dev";

std::string_view ErrorCodeName(core::ErrorCode code)
{
    switch (code) {
    case core::ErrorCode::Ok:
        return "Ok";
    case core::ErrorCode::InvalidArgument:
        return "InvalidArgument";
    case core::ErrorCode::InvalidData:
        return "InvalidData";
    case core::ErrorCode::NotFound:
        return "NotFound";
    case core::ErrorCode::AlreadyExists:
        return "AlreadyExists";
    case core::ErrorCode::IoError:
        return "IoError";
    case core::ErrorCode::RuntimeUnavailable:
        return "RuntimeUnavailable";
    case core::ErrorCode::RuntimeVersionMismatch:
        return "RuntimeVersionMismatch";
    case core::ErrorCode::BottleNotFound:
        return "BottleNotFound";
    case core::ErrorCode::BottleNotReady:
        return "BottleNotReady";
    case core::ErrorCode::BottleBootstrapFailed:
        return "BottleBootstrapFailed";
    case core::ErrorCode::ProcessSpawnFailed:
        return "ProcessSpawnFailed";
    case core::ErrorCode::ProcessFailed:
        return "ProcessFailed";
    case core::ErrorCode::InternalInvariantViolation:
        return "InternalInvariantViolation";
    }
    return "Unknown";
}

int ExitCodeFor(core::ErrorCode code)
{
    switch (code) {
    case core::ErrorCode::InvalidArgument:
        return 2;
    case core::ErrorCode::NotFound:
    case core::ErrorCode::BottleNotFound:
        return 3;
    case core::ErrorCode::RuntimeUnavailable:
    case core::ErrorCode::RuntimeVersionMismatch:
        return 4;
    case core::ErrorCode::BottleNotReady:
    case core::ErrorCode::BottleBootstrapFailed:
        return 5;
    case core::ErrorCode::ProcessSpawnFailed:
        return 126;
    case core::ErrorCode::ProcessFailed:
        return 125;
    case core::ErrorCode::Ok:
        return 0;
    default:
        return 1;
    }
}

int ReportStatus(const core::Status& status, std::ostream& error)
{
    error << "error[" << ErrorCodeName(status.code()) << "]: " << status.message() << '\n';
    return ExitCodeFor(status.code());
}

int Usage(std::ostream& error)
{
    error
        << "Usage:\n"
        << "  awiline --version\n"
        << "  awiline doctor\n"
        << "  awiline doctor <exe> [options] [-- args...] (see: awiline doctor --help)\n"
        << "  awiline doctor benchmark <freeze|verify|register|run> [options]\n"
        << "  awiline bottle create <id>\n"
        << "  awiline bottle list\n"
        << "  awiline bottle inspect <id>\n"
        << "  awiline launch --bottle <game-uuid> [--cwd <path>] <windows-executable> [-- args...]\n"
        << "  awiline run --bottle <id> [--cwd <path>] <windows-executable> [-- args...]\n";
    return 2;
}

std::string_view StateName(bottle::BottleState state)
{
    switch (state) {
    case bottle::BottleState::Creating:
        return "creating";
    case bottle::BottleState::Ready:
        return "ready";
    case bottle::BottleState::Broken:
        return "broken";
    }
    return "unknown";
}

std::string_view PrefixModeName(bottle::PrefixMode mode)
{
    switch (mode) {
    case bottle::PrefixMode::Wow64:
        return "wow64";
    }
    return "unknown";
}

std::string_view BootstrapPolicyName(bottle::BootstrapAddonPolicy policy)
{
    switch (policy) {
    case bottle::BootstrapAddonPolicy::Default:
        return "default";
    case bottle::BootstrapAddonPolicy::DisabledDuringBootstrap:
        return "disabled_during_bootstrap";
    }
    return "unknown";
}

core::StatusOr<bottle::BottleId> ParseBottleId(std::string_view text)
{
    return bottle::BottleId::Parse(text);
}

core::StatusOr<bottle::RuntimeId> CurrentRuntimeId()
{
    return runtime::RuntimeCatalog::DefaultRuntimeId();
}

int CreateBottle(
    std::string_view id_text,
    CliContext& context,
    std::ostream& output,
    std::ostream& error)
{
    const auto id = ParseBottleId(id_text);
    if (!id.ok()) {
        return ReportStatus(id.status(), error);
    }
    const auto runtime_id = CurrentRuntimeId();
    if (!runtime_id.ok()) {
        return ReportStatus(runtime_id.status(), error);
    }
    const bottle::BottleMetadata metadata{
        id.value(),
        runtime_id.value(),
        bottle::PrefixMode::Wow64,
        bottle::BootstrapAddonPolicy::DisabledDuringBootstrap,
    };

    output << "Creating bottle '" << metadata.id.Value() << "'\n";
    output << "Runtime: " << metadata.runtimeId.Value() << '\n';
    output << "Prefix mode: " << PrefixModeName(metadata.prefixMode) << '\n';
    output << "Bootstrap add-ons: " << BootstrapPolicyName(metadata.bootstrapAddonPolicy) << '\n';
    output << "Bootstrapping and checking health...\n";
    const auto created = context.bottleManager.CreateBottle(metadata);
    if (!created.ok()) {
        return ReportStatus(created.status(), error);
    }
    output << "Bottle ready.\n";
    return 0;
}

int ListBottles(CliContext& context, std::ostream& output, std::ostream& error)
{
    const auto bottles = context.bottleManager.ListBottles();
    if (!bottles.ok()) {
        return ReportStatus(bottles.status(), error);
    }
    if (bottles.value().empty()) {
        output << "No bottles.\n";
        return 0;
    }
    for (const bottle::BottleRecord& record : bottles.value()) {
        output << record.metadata.id.Value() << '\t'
               << StateName(record.state) << '\t'
               << record.metadata.runtimeId.Value() << '\n';
    }
    return 0;
}

int InspectBottle(
    std::string_view id_text,
    CliContext& context,
    std::ostream& output,
    std::ostream& error)
{
    const auto id = ParseBottleId(id_text);
    if (!id.ok()) {
        return ReportStatus(id.status(), error);
    }
    const auto bottle = context.bottleManager.InspectBottle(id.value());
    if (!bottle.ok()) {
        return ReportStatus(bottle.status(), error);
    }
    const bottle::BottleRecord& record = bottle.value();
    output << "id: " << record.metadata.id.Value() << '\n';
    output << "runtime_id: " << record.metadata.runtimeId.Value() << '\n';
    output << "prefix_mode: " << PrefixModeName(record.metadata.prefixMode) << '\n';
    output << "bootstrap_addons: "
           << BootstrapPolicyName(record.metadata.bootstrapAddonPolicy) << '\n';
    output << "state: " << StateName(record.state) << '\n';
    output << "root: " << record.root.string() << '\n';
    output << "prefix: " << record.prefix.string() << '\n';
    return 0;
}

bool IsAccessibleDirectory(const std::filesystem::path& path, int mode)
{
    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(path, error);
    return !error && !std::filesystem::is_symlink(status)
        && std::filesystem::is_directory(status) && access(path.c_str(), mode) == 0;
}

std::filesystem::path NearestExistingParent(std::filesystem::path path)
{
    std::error_code error;
    while (!path.empty() && !std::filesystem::exists(path, error)) {
        error.clear();
        const std::filesystem::path parent = path.parent_path();
        if (parent == path) {
            break;
        }
        path = parent;
    }
    return path;
}

int Doctor(CliContext& context, std::ostream& output, std::ostream& error)
{
    bool healthy = true;
    if (IsAccessibleDirectory(context.paths.RepositoryRoot(), R_OK | X_OK)) {
        output << "Repository root: " << context.paths.RepositoryRoot().string() << " [PASS]\n";
    } else {
        error << "Repository root is not accessible.\n";
        healthy = false;
    }
    if (IsAccessibleDirectory(context.paths.DevRoot(), R_OK | X_OK)) {
        output << "Development root: " << context.paths.DevRoot().string() << " [PASS]\n";
    } else {
        error << "Development root is not accessible.\n";
        healthy = false;
    }

    const auto runtime_id = CurrentRuntimeId();
    if (!runtime_id.ok()) {
        return ReportStatus(runtime_id.status(), error);
    }
    const auto descriptor = context.runtimeCatalog.Find(runtime_id.value());
    if (!descriptor.ok()) {
        return ReportStatus(descriptor.status(), error);
    }
    output << "Runtime: " << descriptor.value().id.Value() << " [PASS]\n";

    std::error_code executable_error;
    if (std::filesystem::is_regular_file(
            descriptor.value().wineExecutable,
            executable_error)
        && access(descriptor.value().wineExecutable.c_str(), X_OK) == 0) {
        output << "Wine executable: " << descriptor.value().wineExecutable.string() << " [PASS]\n";
    } else {
        error << "Wine executable is missing or not executable: "
              << descriptor.value().wineExecutable.string() << '\n';
        healthy = false;
    }

    const std::filesystem::path sentinel =
        context.paths.DevRoot() / "cache" / "awiline-doctor-prefix-sentinel";
    if (std::filesystem::exists(sentinel)) {
        error << "Doctor WINEPREFIX sentinel already exists; refusing to probe: "
              << sentinel.string() << '\n';
        healthy = false;
    } else if (healthy) {
        output.flush();
        const auto probe = context.runtimeController.ProbeRuntime(runtime_id.value(), sentinel);
        if (!probe.ok()) {
            error << "Wine executable launch failed: " << probe.status().message() << '\n';
            healthy = false;
        } else if (probe.value().termination != process::ProcessTerminationKind::Exited
                   || probe.value().exitCode != 0) {
            error << "Wine version query did not exit successfully.\n";
            healthy = false;
        } else if (std::filesystem::exists(sentinel)) {
            error << "Wine version query unexpectedly created a prefix.\n";
            healthy = false;
        } else {
            output << "Wine executable launch: PASS\n";
            if (descriptor.value().hostArchitecture == "arm64"
                && descriptor.value().wineHostArchitecture == "x86_64"
                && descriptor.value().cpuTranslation == "Rosetta") {
                output << "Rosetta: PASS (x86_64 Wine launched on arm64)\n";
            } else {
                output << "CPU translation: " << descriptor.value().cpuTranslation << " [PASS]\n";
            }
        }
    }

    const std::filesystem::path bottle_root = context.paths.BottlesRoot();
    std::error_code bottle_error;
    const bool bottle_root_exists = std::filesystem::exists(bottle_root, bottle_error);
    if (bottle_error) {
        error << "Bottle root could not be inspected: " << bottle_error.message() << '\n';
        healthy = false;
    } else if (bottle_root_exists) {
        if (IsAccessibleDirectory(bottle_root, R_OK | X_OK)) {
            output << "Bottle root: " << bottle_root.string() << " [PASS]\n";
        } else {
            error << "Bottle root exists but is not safely accessible.\n";
            healthy = false;
        }
    } else {
        const std::filesystem::path parent = NearestExistingParent(bottle_root.parent_path());
        if (!parent.empty() && IsAccessibleDirectory(parent, R_OK | W_OK | X_OK)) {
            output << "Bottle root: " << bottle_root.string()
                   << " [NOT CREATED; parent accessible]\n";
        } else {
            error << "Bottle root parent is not accessible.\n";
            healthy = false;
        }
    }

    return healthy ? 0 : 1;
}

int ValidateStandaloneRuntime(CliContext& context, std::ostream& error)
{
    process::ProcessSpec spec{
        context.paths.PythonExecutable(),
        {"-I", "-B", (context.paths.CodeRoot() / "scripts/awiline-library.py").string(),
         "--repository-root", context.paths.RepositoryRoot().string(), "runtime-check"},
        runtime::BuildControlledHostEnvironment(),
    };
    (void)spec.environment.Set("AWILINE_DATA_ROOT", context.paths.RepositoryRoot().string());
    spec.handleSigtermCancellation = true;
    process::PosixProcessRunner fallback_runner;
    auto& runner = context.processRunner != nullptr ? *context.processRunner : fallback_runner;
    const auto result = runner.Run(spec);
    if (!result.ok()) return ReportStatus(result.status(), error);
    if (result.value().termination == process::ProcessTerminationKind::Exited && result.value().exitCode == 0)
        return 0;
    error << "Bundled runtime validation failed; no Wine operation was started.\n";
    return result.value().termination == process::ProcessTerminationKind::Exited
        ? result.value().exitCode : std::min(255, 128 + result.value().terminationSignal);
}

int RunDoctorCommand(
    const std::vector<std::string>& arguments,
    CliContext& context,
    std::ostream& output,
    std::ostream& error)
{
    const bool product = arguments[0] == "launch";
    const std::filesystem::path script =
        context.paths.CodeRoot() / "scripts" / (product ? "awiline-launch.py" : "awiline-doctor.py");
    std::error_code script_error;
    if (!std::filesystem::is_regular_file(script, script_error)) {
        return ReportStatus(
            core::Status{
                core::ErrorCode::NotFound,
                "Doctor subsystem is missing: '" + script.string()
                    + "'. Restore the application resources or repository scripts.",
            },
            error);
    }

    process::ProcessSpec spec{
        context.paths.PythonExecutable(),
        {"-B", script.string(), "--repository-root", context.paths.RepositoryRoot().string()},
        runtime::BuildControlledHostEnvironment(),
    };
    if (context.paths.IsStandalone()) {
        spec.arguments.insert(spec.arguments.begin(), "-I");
        (void)spec.environment.Set("AWILINE_DATA_ROOT", context.paths.RepositoryRoot().string());
    }
    if (product) {
        if (context.cliExecutable.empty()) {
            return ReportStatus(core::Status{core::ErrorCode::InvalidArgument,
                                            "Product launch requires the native helper path"}, error);
        }
        spec.arguments.insert(spec.arguments.end(), {"--cli", context.cliExecutable.string()});
    }
    spec.arguments.insert(spec.arguments.end(), arguments.begin() + 1, arguments.end());
    spec.cancellationGracePeriod = std::chrono::seconds{30};
    spec.handleSigtermCancellation = true;

    process::PosixProcessRunner fallback_runner;
    process::IProcessRunner& runner =
        context.processRunner != nullptr ? *context.processRunner : fallback_runner;
    output.flush();
    const auto result = runner.Run(spec);
    if (!result.ok()) {
        return ReportStatus(result.status(), error);
    }
    if (result.value().termination == process::ProcessTerminationKind::Exited) {
        return result.value().exitCode;
    }
    if (result.value().termination == process::ProcessTerminationKind::Cancelled) {
        error << "Doctor cancelled by signal " << result.value().terminationSignal << ".\n";
        if (!result.value().cleanupSucceeded) {
            error << "Warning: Doctor process cleanup did not complete successfully.\n";
        }
    } else {
        error << "Doctor process terminated by signal "
              << result.value().terminationSignal << ".\n";
    }
    return std::min(255, 128 + result.value().terminationSignal);
}

int RunRegisteredProduct(
    const std::vector<std::string>& arguments,
    CliContext& context,
    std::ostream& output,
    std::ostream& error)
{
    // Explicit import/control and registered Steam games use the shared-session manager.
    // Ordinary registered bottles retain their existing native launch path.
    if (arguments.size() >= 4 && arguments[1] == "--bottle") {
        const auto metadata = context.paths.DevRoot() / "state/steam/games"
            / (arguments[2] + ".json");
        std::error_code steam_error;
        if (std::find(arguments.begin(), arguments.end(), "--register") != arguments.end()
            || std::find(arguments.begin(), arguments.end(), "--stop-steam") != arguments.end()
            || std::filesystem::is_regular_file(metadata, steam_error)) {
            return RunDoctorCommand(arguments, context, output, error);
        }
    }
    if (arguments.size() < 4 || arguments[1] != "--bottle") {
        return Usage(error);
    }
    std::size_t index = 3;
    if (index < arguments.size() && arguments[index] == "--cwd") {
        if (index + 1 >= arguments.size()) {
            return Usage(error);
        }
        index += 2;
    }
    if (index >= arguments.size()) {
        return Usage(error);
    }
    const std::filesystem::path source{arguments[index++]};
    if (!source.is_absolute()) {
        return ReportStatus(core::Status{core::ErrorCode::InvalidArgument,
                                         "Windows executable path must be absolute"}, error);
    }
    std::vector<std::string> child_arguments;
    if (index < arguments.size()) {
        if (arguments[index++] != "--") {
            return Usage(error);
        }
        child_arguments.assign(arguments.begin() + static_cast<std::ptrdiff_t>(index), arguments.end());
    }
    const auto plan = launcher::ResolveRegisteredLaunch(
        context.paths, context.bottleManager, context.runtimeCatalog, arguments[2], source,
        child_arguments);
    if (!plan.ok()) {
        if (plan.status().code() == core::ErrorCode::NotFound) {
            return RunDoctorCommand(arguments, context, output, error);
        }
        return ReportStatus(plan.status(), error);
    }
    process::PosixProcessRunner fallback_runner;
    process::IProcessRunner& runner = context.processRunner != nullptr
        ? *context.processRunner : fallback_runner;
    output << "{\"event\":\"launching\",\"bottle_id\":\"" << plan.value().bottleId << "\"}\n";
    output.flush();
    const auto result = runner.Run(plan.value().process);
    if (!result.ok()) {
        return ReportStatus(result.status(), error);
    }
    if (result.value().termination == process::ProcessTerminationKind::Exited) {
        if (result.value().exitCode == 0) {
            output << "{\"event\":\"finished\",\"status\":\"launched\",\"bottle_id\":\""
                   << plan.value().bottleId << "\"}\n";
        }
        return result.value().exitCode;
    }
    if (result.value().termination == process::ProcessTerminationKind::Cancelled) {
        error << "Launch cancelled by signal " << result.value().terminationSignal << ".\n";
        return 130;
    }
    error << "Game terminated by signal " << result.value().terminationSignal << ".\n";
    return std::min(255, 128 + result.value().terminationSignal);
}

int RunWindowsProgram(
    const std::vector<std::string>& arguments,
    CliContext& context,
    std::ostream& error)
{
    if (arguments.size() < 4 || arguments[1] != "--bottle") {
        return Usage(error);
    }
    const auto bottle_id = ParseBottleId(arguments[2]);
    if (!bottle_id.ok()) {
        return ReportStatus(bottle_id.status(), error);
    }

    std::size_t index = 3;
    std::optional<std::filesystem::path> working_directory;
    if (index < arguments.size() && arguments[index] == "--cwd") {
        if (index + 1 >= arguments.size()) {
            return Usage(error);
        }
        working_directory = std::filesystem::path{arguments[index + 1]};
        index += 2;
    }
    if (index >= arguments.size()) {
        return Usage(error);
    }
    const std::filesystem::path executable{arguments[index++]};
    if (!executable.is_absolute()) {
        return ReportStatus(
            core::Status{core::ErrorCode::InvalidArgument, "Windows executable path must be absolute"},
            error);
    }
    if (working_directory && !working_directory->is_absolute()) {
        return ReportStatus(
            core::Status{core::ErrorCode::InvalidArgument, "working directory path must be absolute"},
            error);
    }
    if (!working_directory && !executable.parent_path().empty()) {
        working_directory = executable.parent_path();
    }

    std::vector<std::string> child_arguments;
    if (index < arguments.size()) {
        if (arguments[index] != "--") {
            return Usage(error);
        }
        ++index;
        child_arguments.assign(arguments.begin() + static_cast<std::ptrdiff_t>(index), arguments.end());
    }

    const auto result = context.bottleManager.Run(
        bottle_id.value(),
        executable,
        child_arguments,
        working_directory);
    if (!result.ok()) {
        return ReportStatus(result.status(), error);
    }
    if (result.value().termination == process::ProcessTerminationKind::Exited) {
        return result.value().exitCode;
    }
    if (result.value().termination == process::ProcessTerminationKind::Cancelled) {
        error << "Run cancelled by signal " << result.value().terminationSignal << ".\n";
        if (!result.value().cleanupSucceeded) {
            error << "Warning: bottle-scoped runtime cleanup did not complete successfully.\n";
        }
        return std::min(255, 128 + result.value().terminationSignal);
    }
    error << "Child process terminated by signal " << result.value().terminationSignal << ".\n";
    return std::min(255, 128 + result.value().terminationSignal);
}

}  // namespace

int Run(
    const std::vector<std::string>& arguments,
    CliContext& context,
    std::ostream& output,
    std::ostream& error)
{
    if (arguments == std::vector<std::string>{"--version"}) {
        output << "Awiline " << kVersion << '\n';
        return 0;
    }
    const bool native_runtime_action = !arguments.empty()
        && (arguments[0] == "run" || arguments[0] == "launch"
            || arguments == std::vector<std::string>{"doctor"}
            || (arguments.size() >= 2 && arguments[0] == "bottle" && arguments[1] == "create"));
    if (context.paths.IsStandalone() && native_runtime_action) {
        output.flush();
        const int validation = ValidateStandaloneRuntime(context, error);
        if (validation != 0) return validation;
    }
    if (arguments == std::vector<std::string>{"doctor"}) {
        return Doctor(context, output, error);
    }
    if (arguments.size() >= 2 && arguments[0] == "doctor") {
        return RunDoctorCommand(arguments, context, output, error);
    }
    if (!arguments.empty() && arguments[0] == "launch") {
        return RunRegisteredProduct(arguments, context, output, error);
    }
    if (arguments.size() >= 2 && arguments[0] == "bottle") {
        if (arguments.size() == 3 && arguments[1] == "create") {
            return CreateBottle(arguments[2], context, output, error);
        }
        if (arguments.size() == 2 && arguments[1] == "list") {
            return ListBottles(context, output, error);
        }
        if (arguments.size() == 3 && arguments[1] == "inspect") {
            return InspectBottle(arguments[2], context, output, error);
        }
        return Usage(error);
    }
    if (!arguments.empty() && arguments[0] == "run") {
        return RunWindowsProgram(arguments, context, error);
    }
    return Usage(error);
}

}  // namespace awiline::cli
