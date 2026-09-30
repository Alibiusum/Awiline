#include "runtime/runtime_controller.h"
#include "support/fake_process_runner.h"

#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <utility>
#include <vector>

namespace {

using awiline::bottle::BootstrapAddonPolicy;
using awiline::bottle::BottleId;
using awiline::bottle::BottleMetadata;
using awiline::bottle::PrefixMode;
using awiline::bottle::RuntimeId;
using awiline::process::ProcessTerminationKind;
using awiline::runtime::RuntimeCatalog;
using awiline::runtime::RuntimeController;
using awiline::runtime::RuntimeDescriptor;

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

BottleId RequireBottleId(std::string_view value)
{
    return BottleId::Parse(value).value();
}

RuntimeId RequireRuntimeId(std::string_view value)
{
    return RuntimeId::Parse(value).value();
}

BottleMetadata Metadata(
    std::string_view runtime_id,
    BootstrapAddonPolicy policy = BootstrapAddonPolicy::DisabledDuringBootstrap)
{
    return BottleMetadata{
        RequireBottleId("runtime-test"),
        RequireRuntimeId(runtime_id),
        PrefixMode::Wow64,
        policy,
    };
}

std::filesystem::path TemporaryPath(std::string_view label)
{
    return std::filesystem::temp_directory_path()
        / ("awiline-runtime-controller-" + std::string{label} + '-' + std::to_string(getpid()));
}

void RemoveTree(const std::filesystem::path& path)
{
    std::error_code ignored;
    std::filesystem::remove_all(path, ignored);
}

void WriteFile(const std::filesystem::path& path)
{
    std::ofstream output(path, std::ios::binary);
    output << "MZ-test\n";
}

void PopulateHealthyPrefix(const std::filesystem::path& prefix)
{
    const std::filesystem::path system32 = prefix / "drive_c/windows/system32";
    const std::filesystem::path syswow64 = prefix / "drive_c/windows/syswow64";
    std::filesystem::create_directories(system32);
    std::filesystem::create_directories(syswow64);
    for (const std::string_view name : {"ntdll.dll", "kernel32.dll", "kernelbase.dll"}) {
        WriteFile(system32 / name);
        WriteFile(syswow64 / name);
    }
}

RuntimeDescriptor Descriptor(std::string_view id, const std::filesystem::path& executable)
{
    return RuntimeDescriptor{
        RequireRuntimeId(id),
        executable,
        "arm64",
        "x86_64",
        true,
        true,
        "Rosetta",
    };
}

awiline::core::Environment ContaminatedBaseEnvironment()
{
    awiline::core::Environment environment;
    environment.Set("HOME", "/Users/tester");
    environment.Set("PATH", "/controlled/bin");
    environment.Set("LANG", "en_US.UTF-8");
    environment.Set("WINEPREFIX", "/tmp/untrusted-prefix");
    environment.Set("WINEARCH", "win32");
    environment.Set("WINEDLLOVERRIDES", "bad=value");
    environment.Set("WINEDEBUG", "+all");
    environment.Set("DYLD_LIBRARY_PATH", "/untrusted/global/injection");
    return environment;
}

class ScopedEnvironmentVariable {
public:
    ScopedEnvironmentVariable(std::string key, std::optional<std::string> value)
        : key_(std::move(key))
    {
        if (const char* current = std::getenv(key_.c_str())) {
            original_ = current;
        }
        if (value) {
            setenv(key_.c_str(), value->c_str(), 1);
        } else {
            unsetenv(key_.c_str());
        }
    }

    ~ScopedEnvironmentVariable()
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

void TestControlledHostEnvironment(std::vector<std::string>& failures)
{
    ScopedEnvironmentVariable home{"HOME", "/Users/controlled-home"};
    ScopedEnvironmentVariable locale{"LC_CTYPE", "en_US.UTF-8"};
    ScopedEnvironmentVariable secret{"AWILINE_TEST_SECRET", "must-not-leak"};
    ScopedEnvironmentVariable hostile_prefix{"WINEPREFIX", "/tmp/hostile-prefix"};

    const awiline::core::Environment environment =
        awiline::runtime::BuildControlledHostEnvironment();
    Expect(
        environment.Get("HOME") == "/Users/controlled-home",
        "controlled environment retains allowlisted HOME",
        failures);
    Expect(
        environment.Get("LC_CTYPE") == "en_US.UTF-8",
        "controlled environment retains allowlisted locale",
        failures);
    Expect(
        environment.Get("PATH") == "/usr/bin:/bin:/usr/sbin:/sbin",
        "controlled environment uses fixed system PATH",
        failures);
    Expect(
        !environment.Contains("AWILINE_TEST_SECRET"),
        "controlled environment excludes arbitrary parent variables",
        failures);
    Expect(
        !environment.Contains("WINEPREFIX"),
        "controlled environment excludes parent Wine policy",
        failures);
}

void TestBootstrapEnvironmentAndInvocation(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("bootstrap");
    RemoveTree(prefix);
    std::filesystem::create_directories(prefix);
    const RuntimeDescriptor descriptor = Descriptor("runtime-bootstrap", "/tmp/runtime one/wine");
    RuntimeCatalog catalog{{descriptor}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};

    const awiline::core::Status result =
        controller.Bootstrap(Metadata("runtime-bootstrap"), prefix);
    Expect(result.ok(), "bootstrap succeeds when fake Wine exits zero", failures);
    Expect(runner.Calls().size() == 1, "bootstrap launches exactly one process", failures);
    if (runner.Calls().size() == 1) {
        const auto& call = runner.Calls().front();
        Expect(call.executable == descriptor.wineExecutable, "bootstrap selects metadata runtime", failures);
        Expect(
            call.arguments == std::vector<std::string>({"wineboot", "--init"}),
            "bootstrap uses explicit Wineboot initialization invocation",
            failures);
        Expect(
            call.environment.Get("WINEPREFIX") == prefix.string(),
            "bootstrap sets exact WINEPREFIX",
            failures);
        Expect(call.environment.Get("WINEARCH") == "wow64", "bootstrap sets WINEARCH=wow64", failures);
        Expect(
            call.environment.Get("WINEDLLOVERRIDES") == "mscoree,mshtml=",
            "bootstrap applies proven no-addons override",
            failures);
        Expect(!call.environment.Contains("WINEDEBUG"), "bootstrap drops inherited WINEDEBUG", failures);
        Expect(!call.workingDirectory, "bootstrap does not depend on current directory", failures);
    }

    RemoveTree(prefix);
}

void TestDefaultBootstrapPolicyDoesNotOverride(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("default-policy");
    RemoveTree(prefix);
    std::filesystem::create_directories(prefix);
    RuntimeCatalog catalog{{Descriptor("runtime-default", "/tmp/default-runtime/wine")}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};

    const auto result = controller.Bootstrap(
        Metadata("runtime-default", BootstrapAddonPolicy::Default),
        prefix);
    Expect(result.ok(), "default-policy bootstrap launches", failures);
    if (!runner.Calls().empty()) {
        Expect(
            !runner.Calls().front().environment.Contains("WINEDLLOVERRIDES"),
            "default bootstrap policy does not add diagnostic override",
            failures);
    }
    RemoveTree(prefix);
}

void TestNormalRunPolicyAndPreservation(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("normal-run-prefix");
    const std::filesystem::path working_directory = TemporaryPath("normal run cwd");
    const std::filesystem::path executable = TemporaryPath("game.exe");
    RemoveTree(prefix);
    RemoveTree(working_directory);
    std::filesystem::create_directories(prefix);
    std::filesystem::create_directories(working_directory);
    WriteFile(executable);

    const RuntimeDescriptor unused = Descriptor("unused-runtime", "/tmp/unused/wine");
    const RuntimeDescriptor selected = Descriptor("selected-runtime", "/tmp/selected runtime/wine");
    RuntimeCatalog catalog{{unused, selected}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};
    const std::vector<std::string> arguments{"argument with spaces", "$HOME", "semi;colon", ""};

    const auto result = controller.Run(
        Metadata("selected-runtime"),
        prefix,
        executable,
        arguments,
        working_directory);
    Expect(result.ok(), "normal fake Windows run succeeds", failures);
    Expect(runner.Calls().size() == 1, "normal run launches exactly one process", failures);
    if (runner.Calls().size() == 1) {
        const auto& call = runner.Calls().front();
        Expect(call.executable == selected.wineExecutable, "normal run selects metadata runtime", failures);
        std::vector<std::string> expected_arguments{executable.string()};
        expected_arguments.insert(expected_arguments.end(), arguments.begin(), arguments.end());
        Expect(call.arguments == expected_arguments, "normal run preserves executable and arguments", failures);
        Expect(
            call.workingDirectory == working_directory,
            "normal run preserves requested working directory",
            failures);
        Expect(
            call.environment.Get("WINEPREFIX") == prefix.string(),
            "normal run sets exact WINEPREFIX",
            failures);
        Expect(!call.environment.Contains("WINEARCH"), "normal run does not force WINEARCH", failures);
        Expect(
            !call.environment.Contains("WINEDLLOVERRIDES"),
            "normal run does not retain bootstrap-only overrides",
            failures);
        Expect(!call.environment.Contains("WINEDEBUG"), "normal run drops inherited WINEDEBUG", failures);
        Expect(!call.environment.Contains("DYLD_LIBRARY_PATH"),
               "normal run drops inherited global MoltenVK injection", failures);
        Expect(call.cancellationCleanup.has_value(),
               "normal run configures bottle-scoped cancellation cleanup", failures);
        if (call.cancellationCleanup) {
            Expect(
                call.cancellationCleanup->executable
                    == selected.wineExecutable.parent_path() / "server/wineserver",
                "normal run cleanup uses the selected runtime wineserver",
                failures);
            Expect(
                call.cancellationCleanup->arguments == std::vector<std::string>({"-k"}),
                "normal run cleanup requests wineserver shutdown",
                failures);
            Expect(
                call.cancellationCleanup->environment.Get("WINEPREFIX") == prefix.string(),
                "normal run cleanup is scoped to the exact bottle prefix",
                failures);
            Expect(
                !call.cancellationCleanup->environment.Contains("WINEARCH")
                    && !call.cancellationCleanup->environment.Contains("WINEDLLOVERRIDES")
                    && !call.cancellationCleanup->environment.Contains("WINEDEBUG"),
                "normal run cleanup excludes bootstrap and debug policy",
                failures);
        }
    }

    std::error_code ignored;
    std::filesystem::remove(executable, ignored);
    RemoveTree(prefix);
    RemoveTree(working_directory);
}

void TestBottleGraphicsSupportIsScopedAndHashVerified(std::vector<std::string>& failures)
{
    const std::filesystem::path bottle = TemporaryPath("graphics-support");
    const std::filesystem::path prefix = bottle / "prefix";
    const std::filesystem::path graphics = bottle / "awiline-support/graphics";
    const std::filesystem::path executable = bottle / "game.exe";
    RemoveTree(bottle);
    std::filesystem::create_directories(prefix);
    std::filesystem::create_directories(graphics / "moltenvk");
    WriteFile(executable);
    {
        std::ofstream library(graphics / "moltenvk/libMoltenVK.dylib", std::ios::binary);
        library << "graphics test dylib\n";
        std::ofstream provider(graphics / "provider.json");
        provider << "{\"provider_id\":\"graphics:dxvk-macos-moltenvk\"}\n";
        std::ofstream config(graphics / "runtime.conf");
        config << "schema_version=1\n"
               << "dll_overrides=d3d11=n;d3d10core=n\n"
               << "moltenvk_sha256=3d56876dd7d35057391622a4459f8bc8dd7d90663163f08d527412d5c5834690\n";
    }

    RuntimeCatalog catalog{{Descriptor("selected-runtime", "/tmp/selected/wine")}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};
    const auto result = controller.Run(Metadata("selected-runtime"), prefix, executable, {}, std::nullopt);
    Expect(result.ok(), "self-contained graphics bottle launches", failures);
    if (!runner.Calls().empty()) {
        const auto& environment = runner.Calls().front().environment;
        Expect(environment.Get("DYLD_LIBRARY_PATH") == (graphics / "moltenvk").string(),
               "MoltenVK injection is scoped to the bottle support directory", failures);
        Expect(environment.Get("WINEDLLOVERRIDES") == "d3d11=n;d3d10core=n",
               "graphics bottle applies only required DXVK native overrides", failures);
        Expect(runner.Calls().front().cancellationCleanup.has_value()
                   && !runner.Calls().front().cancellationCleanup->environment.Contains("DYLD_LIBRARY_PATH"),
               "bottle-scoped wineserver cleanup does not receive MoltenVK injection", failures);
    }

    std::ofstream corrupt(graphics / "moltenvk/libMoltenVK.dylib", std::ios::binary | std::ios::trunc);
    corrupt << "changed";
    corrupt.close();
    const auto rejected = controller.Run(Metadata("selected-runtime"), prefix, executable, {}, std::nullopt);
    Expect(!rejected.ok(), "modified bottle-local MoltenVK is rejected", failures);
    Expect(runner.Calls().size() == 1, "hash failure prevents launching Wine", failures);
    std::error_code ignored;
    std::filesystem::remove(executable, ignored);
    RemoveTree(bottle);
}

void TestTrackManiaRunKeepsWorkingAddonPolicy(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("trackmania-run-prefix");
    const std::filesystem::path executable = TemporaryPath("trackmania-game.exe");
    RemoveTree(prefix);
    std::filesystem::create_directories(prefix);
    WriteFile(executable);

    RuntimeCatalog catalog{{Descriptor("wine-11.0-freetype", "/tmp/trackmania/wine")}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};
    const auto result = controller.Run(
        Metadata("wine-11.0-freetype"), prefix, executable, {}, std::nullopt);
    Expect(result.ok(), "TrackMania runtime launch succeeds", failures);
    if (!runner.Calls().empty()) {
        Expect(
            runner.Calls().front().environment.Get("WINEDLLOVERRIDES") == "mscoree,mshtml=",
            "TrackMania runtime retains working no-addons override",
            failures);
    }

    std::error_code ignored;
    std::filesystem::remove(executable, ignored);
    RemoveTree(prefix);
}

void TestUnknownRuntimeAndBootstrapFailure(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("runtime-errors");
    RemoveTree(prefix);
    std::filesystem::create_directories(prefix);
    RuntimeCatalog catalog{{Descriptor("known-runtime", "/tmp/known/wine")}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, {}};

    const auto unavailable = controller.Bootstrap(Metadata("unknown-runtime"), prefix);
    Expect(!unavailable.ok(), "bootstrap rejects unknown runtime", failures);
    Expect(
        unavailable.code() == awiline::core::ErrorCode::RuntimeUnavailable,
        "unknown bootstrap runtime uses RuntimeUnavailable",
        failures);
    Expect(runner.Calls().empty(), "unknown runtime does not launch a process", failures);

    runner.SetResult({ProcessTerminationKind::Exited, 9, 0});
    const auto nonzero = controller.Bootstrap(Metadata("known-runtime"), prefix);
    Expect(!nonzero.ok(), "nonzero Wineboot result fails bootstrap", failures);
    Expect(
        nonzero.code() == awiline::core::ErrorCode::BottleBootstrapFailed,
        "nonzero Wineboot uses BottleBootstrapFailed",
        failures);

    RemoveTree(prefix);
}

void TestHealthCheck(std::vector<std::string>& failures)
{
    const std::filesystem::path prefix = TemporaryPath("health");
    RemoveTree(prefix);
    RuntimeCatalog catalog{{Descriptor("health-runtime", "/tmp/health/wine")}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, {}};
    const BottleMetadata metadata = Metadata("health-runtime");

    const auto missing = controller.CheckHealth(metadata, prefix);
    Expect(!missing.ok(), "health check rejects missing prefix", failures);
    Expect(
        missing.code() == awiline::core::ErrorCode::BottleNotReady,
        "missing prefix health uses BottleNotReady",
        failures);

    PopulateHealthyPrefix(prefix);
    const auto healthy = controller.CheckHealth(metadata, prefix);
    Expect(healthy.ok(), "health check accepts populated Wow64 prefix", failures);
    Expect(runner.Calls().empty(), "health check is filesystem-only", failures);

    std::filesystem::remove(prefix / "drive_c/windows/syswow64/kernel32.dll");
    const auto incomplete = controller.CheckHealth(metadata, prefix);
    Expect(!incomplete.ok(), "health check rejects missing 32-bit core DLL", failures);
    Expect(
        incomplete.code() == awiline::core::ErrorCode::BottleNotReady,
        "incomplete Wow64 health uses BottleNotReady",
        failures);

    RemoveTree(prefix);
}

void TestReadOnlyRuntimeProbe(std::vector<std::string>& failures)
{
    const std::filesystem::path sentinel = TemporaryPath("doctor-sentinel");
    RemoveTree(sentinel);
    const RuntimeDescriptor descriptor = Descriptor("probe-runtime", "/tmp/probe runtime/wine");
    RuntimeCatalog catalog{{descriptor}};
    awiline::test::FakeProcessRunner runner;
    RuntimeController controller{catalog, runner, ContaminatedBaseEnvironment()};

    const auto result = controller.ProbeRuntime(descriptor.id, sentinel);
    Expect(result.ok(), "runtime version probe succeeds with fake runner", failures);
    Expect(runner.Calls().size() == 1, "runtime probe launches once", failures);
    if (!runner.Calls().empty()) {
        const auto& call = runner.Calls().front();
        Expect(call.executable == descriptor.wineExecutable, "runtime probe selects descriptor", failures);
        Expect(
            call.arguments == std::vector<std::string>({"--version"}),
            "runtime probe requests Wine version only",
            failures);
        Expect(
            call.environment.Get("WINEPREFIX") == sentinel.string(),
            "runtime probe explicitly sets sentinel WINEPREFIX",
            failures);
        Expect(!call.environment.Contains("WINEARCH"), "runtime probe does not initialize architecture", failures);
        Expect(
            !call.environment.Contains("WINEDLLOVERRIDES"),
            "runtime probe does not apply bootstrap overrides",
            failures);
    }
    Expect(!std::filesystem::exists(sentinel), "fake runtime probe does not create sentinel prefix", failures);
}

}  // namespace

void RunRuntimeControllerTests(std::vector<std::string>& failures)
{
    TestControlledHostEnvironment(failures);
    TestBootstrapEnvironmentAndInvocation(failures);
    TestDefaultBootstrapPolicyDoesNotOverride(failures);
    TestNormalRunPolicyAndPreservation(failures);
    TestTrackManiaRunKeepsWorkingAddonPolicy(failures);
    TestBottleGraphicsSupportIsScopedAndHashVerified(failures);
    TestUnknownRuntimeAndBootstrapFailure(failures);
    TestHealthCheck(failures);
    TestReadOnlyRuntimeProbe(failures);
}
