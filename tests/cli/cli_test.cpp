#include "cli/cli.h"
#include "launcher/launch_plan.h"
#include "support/fake_process_runner.h"
#include "support/fake_runtime_controller.h"

#include <chrono>
#include <cstdlib>
#include <csignal>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <vector>

namespace {

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

std::filesystem::path TemporaryRepository(std::string_view label)
{
    return std::filesystem::temp_directory_path()
        / ("awiline-cli-" + std::string{label} + '-' + std::to_string(getpid()));
}

void RemoveTree(const std::filesystem::path& path)
{
    std::error_code ignored;
    std::filesystem::remove_all(path, ignored);
}

awiline::bottle::RuntimeId CurrentRuntimeId()
{
    return awiline::bottle::RuntimeId::Parse("wine-11.0-rosetta").value();
}

struct CliFixture {
    explicit CliFixture(std::string_view label)
        : root(TemporaryRepository(label))
        , paths(root)
        , runtimeDescriptor{
              CurrentRuntimeId(),
              paths.WineExecutable(),
              "arm64",
              "x86_64",
              true,
              true,
              "Rosetta",
          }
        , catalog({runtimeDescriptor})
        , store(paths)
        , manager(store, runtimeController)
        , context{paths, catalog, manager, runtimeController, &processRunner}
    {
        RemoveTree(root);
        std::filesystem::create_directories(runtimeDescriptor.wineExecutable.parent_path());
        std::ofstream output(runtimeDescriptor.wineExecutable);
        output << "fake Wine\n";
        output.close();
        std::filesystem::permissions(
            runtimeDescriptor.wineExecutable,
            std::filesystem::perms::owner_read
                | std::filesystem::perms::owner_write
                | std::filesystem::perms::owner_exec);
        std::filesystem::create_directories(paths.DevRoot() / "cache");
    }

    ~CliFixture()
    {
        RemoveTree(root);
    }

    std::filesystem::path root;
    awiline::core::Paths paths;
    awiline::runtime::RuntimeDescriptor runtimeDescriptor;
    awiline::runtime::RuntimeCatalog catalog;
    awiline::bottle::BottleStore store;
    awiline::test::FakeRuntimeController runtimeController;
    awiline::bottle::BottleManager manager;
    awiline::test::FakeProcessRunner processRunner;
    awiline::cli::CliContext context;
};

void CreateDoctorScript(const CliFixture& fixture)
{
    const std::filesystem::path script = fixture.root / "scripts" / "awiline-doctor.py";
    std::filesystem::create_directories(script.parent_path());
    std::ofstream output(script);
    output << "# Doctor entry point fixture\n";
}

struct Invocation {
    int exitCode;
    std::string out;
    std::string error;
};

Invocation Invoke(CliFixture& fixture, std::vector<std::string> arguments)
{
    std::ostringstream output;
    std::ostringstream error;
    const int exit_code =
        awiline::cli::Run(arguments, fixture.context, output, error);
    return Invocation{exit_code, output.str(), error.str()};
}

void TestVersionAndInvalidInput(std::vector<std::string>& failures)
{
    CliFixture fixture{"version"};
    const Invocation version = Invoke(fixture, {"--version"});
    Expect(version.exitCode == 0, "--version exits zero", failures);
    Expect(version.out == "Awiline 0.0.3-dev\n", "--version output is exact", failures);
    Expect(version.error.empty(), "--version has no stderr", failures);

    const Invocation empty = Invoke(fixture, {});
    Expect(empty.exitCode != 0, "empty CLI input exits nonzero", failures);
    Expect(empty.error.find("Usage:") != std::string::npos, "empty input prints usage", failures);

    const Invocation unknown = Invoke(fixture, {"unknown"});
    Expect(unknown.exitCode != 0, "unknown command exits nonzero", failures);
}

void TestRegisteredProductLaunchUsesBottlePlan(std::vector<std::string>& failures)
{
    CliFixture fixture{"registered-plan"};
    const std::string id{"game-12345678-1234-1234-1234-123456789abc"};
    const auto bottle = fixture.paths.BottlesRoot() / id;
    const auto app = bottle / "prefix/drive_c/awiline-app";
    std::filesystem::create_directories(app);
    const auto source = fixture.root / "Steam/Game.exe";
    std::filesystem::create_directories(source.parent_path());
    std::ofstream(source) << "MZ";
    std::ofstream(app / "Game.exe") << "MZ";
    std::ofstream(bottle / "state") << "ready\n";
    std::ofstream(bottle / "metadata.conf")
        << "schema_version=1\nid=" << id << "\nruntime_id=wine-11.0-rosetta\n"
           "prefix_mode=wow64\nbootstrap_addons=disabled_during_bootstrap\n";
    std::ofstream(bottle / "product.json")
        << "{\"schema_version\":1,\"source_executable\":\"" << source.string()
        << "\",\"relative_executable\":\"drive_c/awiline-app/Game.exe\"}\n";
    fixture.processRunner.SetResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Exited, 0, 0});
    const auto result = Invoke(fixture, {"launch", "--bottle", id, source.string()});
    Expect(result.exitCode == 0, "registered product launch succeeds: " + result.error, failures);
    Expect(fixture.processRunner.Calls().size() == 1,
           "registered product launch runs native plan once", failures);
    if (!fixture.processRunner.Calls().empty()) {
        const auto& call = fixture.processRunner.Calls().back();
        Expect(call.executable == fixture.runtimeDescriptor.wineExecutable,
               "plan uses catalog runtime", failures);
        Expect(call.arguments.front() == (app / "Game.exe").string(),
               "plan uses imported executable", failures);
        Expect(call.environment.Get("WINEPREFIX") == (bottle / "prefix").string(),
               "plan uses real prefix", failures);
        Expect(call.environment.Get("WINEDEBUG") == "fixme-all",
               "registered gameplay suppresses routine FIXMEs while retaining Wine errors", failures);
    }
}

void TestExternalProductRegistrationWithPrettyJson(std::vector<std::string>& failures)
{
    CliFixture fixture{"external-plan"};
    const std::string id{"game-12345678-1234-1234-1234-123456789abd"};
    const auto bottle = fixture.paths.BottlesRoot() / id;
    const auto app = bottle / "prefix/drive_c/Program Files/Game";
    const auto source = fixture.root / "Steam/Game.exe";
    std::filesystem::create_directories(app);
    std::filesystem::create_directories(source.parent_path());
    std::ofstream(source) << "MZ";
    std::ofstream(app / "Game.exe") << "MZ";
    std::ofstream(bottle / "state") << "ready\n";
    std::ofstream(bottle / "metadata.conf")
        << "schema_version=1\nid=" << id << "\nruntime_id=wine-11.0-rosetta\n"
           "prefix_mode=wow64\nbootstrap_addons=disabled_during_bootstrap\n";
    std::ofstream(bottle / "product.json")
        << "{\n  \"source_executable\": \"" << source.string()
        << "\",\n  \"relative_executable\": \"drive_c/Program Files/Game/Game.exe\",\n"
           "  \"external\": true\n}\n";
    fixture.processRunner.SetResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Exited, 0, 0});
    const auto result = Invoke(fixture, {"launch", "--bottle", id, source.string()});
    Expect(result.exitCode == 0, "pretty-printed external product launches: " + result.error, failures);
    Expect(fixture.processRunner.Calls().size() == 1,
           "external product uses registered launch plan", failures);
    if (!fixture.processRunner.Calls().empty()) {
        Expect(fixture.processRunner.Calls().back().arguments.front() == (app / "Game.exe").string(),
               "external product uses its registered prefix executable", failures);
    }
}

void TestGraphicsRepairPlan(std::vector<std::string>& failures)
{
    CliFixture fixture{"graphics-plan"};
    const std::string id{"game-87654321-1234-1234-1234-123456789abc"};
    const auto bottle = fixture.paths.BottlesRoot() / id;
    const auto app = bottle / "prefix/drive_c/awiline-app";
    const auto graphics = bottle / "awiline-support/graphics";
    const auto source = fixture.root / "Steam/Generic.exe";
    std::filesystem::create_directories(app);
    std::filesystem::create_directories(graphics / "moltenvk");
    std::filesystem::create_directories(source.parent_path());
    std::ofstream(source) << "MZ";
    std::ofstream(app / "Generic.exe") << "MZ";
    std::ofstream(graphics / "moltenvk/libMoltenVK.dylib") << "synthetic";
    std::ofstream(bottle / "state") << "ready\n";
    std::ofstream(bottle / "metadata.conf")
        << "schema_version=1\nid=" << id << "\nruntime_id=wine-11.0-ft-vulkan\n"
           "prefix_mode=wow64\nbootstrap_addons=disabled_during_bootstrap\n";
    std::ofstream(bottle / "product.json")
        << "{\"source_executable\":\"" << source.string()
        << "\",\"relative_executable\":\"drive_c/awiline-app/Generic.exe\"}\n";
    std::ofstream(bottle / "repair.json")
        << "{\"runtime_id\":\"wine-11.0-ft-vulkan\",\"selected\":"
           "\"graphics:dxvk-macos-moltenvk\"}\n";
    std::ofstream(graphics / "provider.json")
        << "{\"provider_id\":\"graphics:dxvk-macos-moltenvk\","
           "\"dll_overrides\":\"d3d11=n;d3d10core=n\"}\n";
    std::ofstream(graphics / "runtime.conf")
        << "dll_overrides=d3d11=n;d3d10core=n\n";
    auto descriptor = fixture.runtimeDescriptor;
    descriptor.id = awiline::bottle::RuntimeId::Parse("wine-11.0-ft-vulkan").value();
    descriptor.wineExecutable = fixture.paths.DevRoot() / "build/wine-11.0-ft-vulkan/wine";
    awiline::runtime::RuntimeCatalog catalog({descriptor});
    awiline::cli::CliContext context{fixture.paths, catalog, fixture.manager,
                                    fixture.runtimeController, &fixture.processRunner};
    const char* host_prefix = std::getenv("WINEPREFIX");
    const std::string original_prefix = host_prefix ? host_prefix : "";
    std::ostringstream output;
    std::ostringstream error;
    const int result = awiline::cli::Run({"launch", "--bottle", id, source.string()},
                                         context, output, error);
    Expect(result == 0, "graphics repair launch succeeds: " + error.str(), failures);
    Expect(fixture.processRunner.Calls().size() == 1,
           "graphics repair uses one native launch", failures);
    if (!fixture.processRunner.Calls().empty()) {
        const auto& spec = fixture.processRunner.Calls().back();
        Expect(spec.executable == descriptor.wineExecutable, "repair runtime ID selects Wine", failures);
        Expect(spec.arguments.front() == (app / "Generic.exe").string(),
               "repair uses internal executable", failures);
        Expect(spec.workingDirectory == app, "repair uses internal working directory", failures);
        Expect(spec.environment.Get("WINEPREFIX") == (bottle / "prefix").string(),
               "repair uses prefix directory", failures);
        Expect(spec.environment.Get("WINEDLLOVERRIDES")
                   == "mscoree,mshtml=;d3d11=n;d3d10core=n",
               "managed and graphics overrides merge", failures);
        Expect(spec.environment.Get("DYLD_LIBRARY_PATH") == (graphics / "moltenvk").string(),
               "repair uses bottle-local MoltenVK", failures);
    }
    const char* after_prefix = std::getenv("WINEPREFIX");
    Expect(original_prefix == (after_prefix ? after_prefix : ""),
           "launch does not mutate host WINEPREFIX", failures);
}

void TestBottleCreateListInspect(std::vector<std::string>& failures)
{
    CliFixture fixture{"bottles"};
    const Invocation create = Invoke(fixture, {"bottle", "create", "game-test"});
    Expect(create.exitCode == 0, "bottle create exits zero", failures);
    Expect(create.out.find("Creating bottle 'game-test'") != std::string::npos,
           "create labels bottle", failures);
    Expect(create.out.find("Runtime: wine-11.0-rosetta") != std::string::npos,
           "create reports default runtime", failures);
    Expect(create.out.find("Prefix mode: wow64") != std::string::npos,
           "create reports wow64 default", failures);
    Expect(create.out.find("Bootstrap add-ons: disabled_during_bootstrap") != std::string::npos,
           "create reports diagnostic bootstrap policy", failures);
    Expect(create.out.find("Bottle ready.") != std::string::npos,
           "create reports readiness only after orchestration passes", failures);

    const auto persisted =
        fixture.store.Load(awiline::bottle::BottleId::Parse("game-test").value());
    Expect(persisted.ok(), "CLI create persists bottle", failures);
    if (persisted.ok()) {
        Expect(
            persisted.value().metadata.runtimeId == CurrentRuntimeId(),
            "CLI create persists default runtime id",
            failures);
        Expect(
            persisted.value().metadata.bootstrapAddonPolicy
                == awiline::bottle::BootstrapAddonPolicy::DisabledDuringBootstrap,
            "CLI create persists bootstrap-only add-on policy",
            failures);
    }

    const Invocation duplicate = Invoke(fixture, {"bottle", "create", "game-test"});
    Expect(duplicate.exitCode != 0, "duplicate CLI create exits nonzero", failures);
    Expect(duplicate.error.find("AlreadyExists") != std::string::npos,
           "duplicate CLI error retains category", failures);

    const Invocation list = Invoke(fixture, {"bottle", "list"});
    Expect(list.exitCode == 0, "bottle list exits zero", failures);
    Expect(
        list.out == "game-test\tready\twine-11.0-rosetta\n",
        "bottle list output is compact and deterministic",
        failures);

    const Invocation inspect = Invoke(fixture, {"bottle", "inspect", "game-test"});
    Expect(inspect.exitCode == 0, "bottle inspect exits zero", failures);
    Expect(inspect.out.find("id: game-test\n") != std::string::npos, "inspect reports id", failures);
    Expect(inspect.out.find("runtime_id: wine-11.0-rosetta\n") != std::string::npos,
           "inspect reports runtime", failures);
    Expect(inspect.out.find("prefix_mode: wow64\n") != std::string::npos,
           "inspect reports prefix mode", failures);
    Expect(inspect.out.find("bootstrap_addons: disabled_during_bootstrap\n") != std::string::npos,
           "inspect reports bootstrap policy", failures);
    Expect(inspect.out.find("state: ready\n") != std::string::npos, "inspect reports state", failures);
    Expect(inspect.out.find("root: " + persisted.value().root.string() + '\n') != std::string::npos,
           "inspect reports root", failures);
    Expect(inspect.out.find("prefix: " + persisted.value().prefix.string() + '\n') != std::string::npos,
           "inspect reports prefix", failures);
}

void TestRunParsingAndExitBehavior(std::vector<std::string>& failures)
{
    CliFixture fixture{"run"};
    Expect(
        Invoke(fixture, {"bottle", "create", "run-test"}).exitCode == 0,
        "run fixture bottle creates",
        failures);

    const std::filesystem::path game_directory = fixture.root / "Game Folder";
    const std::filesystem::path executable = game_directory / "game.exe";
    const std::filesystem::path explicit_cwd = fixture.root / "Explicit Cwd";
    std::filesystem::create_directories(game_directory);
    std::filesystem::create_directories(explicit_cwd);
    {
        std::ofstream output(executable, std::ios::binary);
        output << "MZ-game\n";
    }
    fixture.runtimeController.SetRunResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Exited,
        37,
        0,
    });

    const Invocation default_cwd = Invoke(fixture, {
        "run",
        "--bottle",
        "run-test",
        executable.string(),
        "--",
        "literal value",
        "$HOME",
        "semi;colon",
    });
    Expect(default_cwd.exitCode == 37, "CLI returns normal child exit code exactly", failures);
    Expect(default_cwd.error.empty(), "normal nonzero child exit is not infrastructure stderr", failures);
    Expect(fixture.runtimeController.RunCalls().size() == 1, "CLI run invokes manager/runtime", failures);
    if (!fixture.runtimeController.RunCalls().empty()) {
        const auto& call = fixture.runtimeController.RunCalls().front();
        Expect(call.windowsExecutable == executable, "CLI run preserves executable", failures);
        Expect(
            call.arguments == std::vector<std::string>({"literal value", "$HOME", "semi;colon"}),
            "CLI run preserves arguments exactly",
            failures);
        Expect(
            call.workingDirectory == game_directory,
            "CLI defaults cwd to executable parent",
            failures);
    }

    fixture.runtimeController.SetRunResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Exited,
        0,
        0,
    });
    const Invocation overridden = Invoke(fixture, {
        "run",
        "--bottle",
        "run-test",
        "--cwd",
        explicit_cwd.string(),
        executable.string(),
    });
    Expect(overridden.exitCode == 0, "explicit-cwd run exits zero", failures);
    Expect(fixture.runtimeController.RunCalls().size() == 2, "explicit-cwd run launches", failures);
    if (fixture.runtimeController.RunCalls().size() == 2) {
        Expect(
            fixture.runtimeController.RunCalls()[1].workingDirectory == explicit_cwd,
            "explicit --cwd overrides executable parent",
            failures);
    }

    const Invocation malformed =
        Invoke(fixture, {"run", "--bottle", "run-test", executable.string(), "unseparated"});
    Expect(malformed.exitCode != 0, "unseparated child argument is rejected", failures);

    fixture.runtimeController.SetRunResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Cancelled,
        -1,
        SIGINT,
        true,
    });
    const Invocation cancelled = Invoke(fixture, {
        "run",
        "--bottle",
        "run-test",
        executable.string(),
    });
    Expect(cancelled.exitCode == 128 + SIGINT,
           "cancelled run uses conventional signal exit code", failures);
    Expect(cancelled.error == "Run cancelled by signal 2.\n",
           "cancelled run is reported explicitly", failures);
    Expect(fixture.processRunner.Calls().empty(),
           "normal run never invokes the Doctor process runner", failures);
}

void TestDoctorIsReadOnly(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor"};
    const std::filesystem::path sentinel =
        fixture.paths.DevRoot() / "cache" / "awiline-doctor-prefix-sentinel";
    Expect(!std::filesystem::exists(sentinel), "doctor sentinel starts absent", failures);

    const Invocation doctor = Invoke(fixture, {"doctor"});
    Expect(doctor.exitCode == 0, "doctor passes healthy fake development environment", failures);
    Expect(doctor.out.find("Runtime: wine-11.0-rosetta [PASS]") != std::string::npos,
           "doctor reports logical runtime", failures);
    Expect(doctor.out.find("Wine executable launch: PASS") != std::string::npos,
           "doctor reports Wine launch", failures);
    Expect(doctor.out.find("Rosetta: PASS") != std::string::npos,
           "doctor reports Rosetta evidence", failures);
    Expect(fixture.runtimeController.ProbeCalls().size() == 1, "doctor probes runtime once", failures);
    if (!fixture.runtimeController.ProbeCalls().empty()) {
        Expect(
            fixture.runtimeController.ProbeCalls().front().prefix == sentinel,
            "doctor passes explicit sentinel WINEPREFIX",
            failures);
    }
    Expect(!std::filesystem::exists(sentinel), "doctor does not create a prefix", failures);
    Expect(fixture.runtimeController.BootstrapCalls().empty(), "doctor never bootstraps", failures);
    Expect(fixture.processRunner.Calls().empty(),
           "bare doctor never invokes the Doctor subprocess", failures);
    Expect(!std::filesystem::exists(fixture.root / "scripts"),
           "bare doctor does not create the Doctor subsystem", failures);
    Expect(!std::filesystem::exists(fixture.paths.BottlesRoot()),
           "bare doctor does not create a bottle root", failures);
}

void TestDoctorReportsMissingSubsystem(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor-missing"};
    const Invocation doctor = Invoke(fixture, {"doctor", "--help"});
    Expect(doctor.exitCode == 3, "missing Doctor subsystem returns NotFound exit code", failures);
    Expect(doctor.error.find("Doctor subsystem is missing") != std::string::npos,
           "missing Doctor subsystem has a helpful diagnostic", failures);
    Expect(doctor.error.find((fixture.root / "scripts" / "awiline-doctor.py").string())
               != std::string::npos,
           "missing Doctor diagnostic identifies the expected entry script", failures);
    Expect(fixture.runtimeController.ProbeCalls().empty(),
           "extended Doctor does not invoke the legacy runtime probe", failures);
    Expect(fixture.runtimeController.BootstrapCalls().empty(),
           "missing Doctor subsystem does not bootstrap a bottle", failures);
    Expect(fixture.processRunner.Calls().empty(),
           "missing Doctor subsystem never launches a child", failures);

    std::filesystem::create_directories(fixture.root / "scripts" / "awiline-doctor.py");
    Expect(Invoke(fixture, {"doctor", "benchmark", "list"}).exitCode == 3,
           "Doctor rejects a directory in place of its entry script", failures);
    Expect(fixture.processRunner.Calls().empty(),
           "invalid Doctor entry never launches a child", failures);
}

void TestDoctorRoutesLiteralArguments(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor path;$HOME'"};
    CreateDoctorScript(fixture);
    const std::vector<std::string> doctor_arguments{
        "doctor", "--exe", "/Game Folder/game;$(echo x).exe", "--bottle", "game-test",
        "--", "literal value", "$HOME", "semi;colon", "single'quote", "double\"quote", "",
    };
    const Invocation doctor = Invoke(fixture, doctor_arguments);
    Expect(doctor.exitCode == 0, "extended Doctor returns successful child exit", failures);
    Expect(doctor.out.empty() && doctor.error.empty(),
           "extended Doctor adds no legacy health-check output", failures);
    Expect(fixture.processRunner.Calls().size() == 1,
           "extended Doctor launches exactly one subprocess", failures);
    if (!fixture.processRunner.Calls().empty()) {
        const auto& spec = fixture.processRunner.Calls().front();
        std::vector<std::string> expected_arguments{
            "-B", (fixture.root / "scripts" / "awiline-doctor.py").string(),
            "--repository-root", fixture.root.string(),
        };
        expected_arguments.insert(
            expected_arguments.end(), doctor_arguments.begin() + 1, doctor_arguments.end());
        Expect(spec.executable == "/usr/bin/python3",
               "Doctor uses the fixed system Python executable", failures);
        Expect(spec.arguments == expected_arguments,
               "Doctor injects its repository root and forwards every argument literally", failures);
        Expect(spec.environment.ToEntries()
                   == awiline::runtime::BuildControlledHostEnvironment().ToEntries(),
               "Doctor uses the controlled host environment exactly", failures);
        Expect(spec.environment.Get("PATH") == "/usr/bin:/bin:/usr/sbin:/sbin",
               "Doctor child PATH contains only system locations", failures);
        Expect(!spec.environment.Contains("WINEPREFIX")
                   && !spec.environment.Contains("PYTHONPATH")
                   && !spec.environment.Contains("DYLD_INSERT_LIBRARIES"),
               "Doctor does not inherit Wine or interpreter injection settings", failures);
        Expect(!spec.workingDirectory.has_value(),
               "Doctor preserves the caller working directory for relative arguments", failures);
        Expect(!spec.cancellationCleanup.has_value(),
               "Doctor does not invent an unscoped runtime cleanup command", failures);
        Expect(spec.cancellationGracePeriod == std::chrono::seconds{30},
               "Doctor allows thirty seconds for scoped cleanup and its final report", failures);
        Expect(spec.handleSigtermCancellation,
               "Doctor opts in to SIGTERM cancellation and cleanup", failures);
    }
    Expect(fixture.runtimeController.ProbeCalls().empty()
               && fixture.runtimeController.RunCalls().empty()
               && fixture.runtimeController.BootstrapCalls().empty(),
           "extended Doctor does not launch Wine through the C++ runtime", failures);
}

void TestDoctorRoutesHelpAndBenchmark(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor-commands"};
    CreateDoctorScript(fixture);
    Expect(Invoke(fixture, {"doctor", "--help"}).exitCode == 0,
           "Doctor help routes to the Python subsystem", failures);
    Expect(Invoke(fixture, {"doctor", "benchmark", "compare", "run one", "run;two"}).exitCode == 0,
           "Doctor benchmark routes to the Python subsystem", failures);
    Expect(fixture.processRunner.Calls().size() == 2,
           "help and benchmark each launch once", failures);
    if (fixture.processRunner.Calls().size() == 2) {
        const auto& help = fixture.processRunner.Calls()[0].arguments;
        const auto& benchmark = fixture.processRunner.Calls()[1].arguments;
        Expect(help.size() == 5 && help.back() == "--help",
               "Doctor help is forwarded after injected repository arguments", failures);
        const std::vector<std::string> expected{
            "-B", (fixture.root / "scripts" / "awiline-doctor.py").string(),
            "--repository-root", fixture.root.string(),
            "benchmark", "compare", "run one", "run;two",
        };
        Expect(benchmark == expected, "benchmark arguments retain order and values", failures);
    }
}

void TestDoctorPropagatesProcessResults(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor-results"};
    CreateDoctorScript(fixture);
    fixture.processRunner.SetResult({awiline::process::ProcessTerminationKind::Exited, 37, 0});
    const Invocation exited = Invoke(fixture, {"doctor", "--help"});
    Expect(exited.exitCode == 37, "Doctor preserves the child exit code", failures);
    Expect(exited.error.empty(), "normal Doctor child failures add no infrastructure error", failures);

    fixture.processRunner.SetError({awiline::core::ErrorCode::ProcessSpawnFailed, "spawn denied"});
    const Invocation failed = Invoke(fixture, {"doctor", "--help"});
    Expect(failed.exitCode == 126, "Doctor maps process spawn failures consistently", failures);
    Expect(failed.error == "error[ProcessSpawnFailed]: spawn denied\n",
           "Doctor preserves process infrastructure diagnostics", failures);

    fixture.processRunner.SetResult(
        {awiline::process::ProcessTerminationKind::Signaled, -1, SIGTERM});
    const Invocation signaled = Invoke(fixture, {"doctor", "--help"});
    Expect(signaled.exitCode == 128 + SIGTERM, "Doctor reports signal exit status", failures);
    Expect(signaled.error == "Doctor process terminated by signal 15.\n",
           "Doctor reports child signals explicitly", failures);

    fixture.processRunner.SetResult(
        {awiline::process::ProcessTerminationKind::Cancelled, -1, SIGINT, false});
    const Invocation cancelled = Invoke(fixture, {"doctor", "--help"});
    Expect(cancelled.exitCode == 128 + SIGINT, "Doctor preserves cancellation exit status", failures);
    Expect(cancelled.error == "Doctor cancelled by signal 2.\n"
               "Warning: Doctor process cleanup did not complete successfully.\n",
           "Doctor reports cancellation and unsuccessful cleanup", failures);
}

void TestDoctorRunsWithDefaultProcessRunner(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor-real path;$HOME'"};
    CreateDoctorScript(fixture);
    const std::filesystem::path script = fixture.root / "scripts" / "awiline-doctor.py";
    {
        std::ofstream output(script);
        output << "import pathlib, sys\n"
               << "assert sys.dont_write_bytecode\n"
               << "pathlib.Path(sys.argv[2], 'received-arguments.txt').write_text(\n"
               << "    '\\n'.join(sys.argv[1:]), encoding='utf-8')\n"
               << "raise SystemExit(19)\n";
    }
    fixture.context.processRunner = nullptr;
    const Invocation doctor = Invoke(fixture, {"doctor", "--exe", "game file;$(echo x).exe"});
    Expect(doctor.exitCode == 19, "default Doctor runner executes real system Python", failures);
    Expect(doctor.error.empty(), "real Doctor child exit retains no infrastructure error", failures);
    const std::filesystem::path received = fixture.root / "received-arguments.txt";
    Expect(std::filesystem::is_regular_file(received),
           "real Doctor child writes its expected verification file", failures);
    std::ifstream input(received);
    std::ostringstream contents;
    contents << input.rdbuf();
    Expect(contents.str()
               == "--repository-root\n" + fixture.root.string() + "\n--exe\ngame file;$(echo x).exe",
           "real Doctor subprocess receives the exact root and literal arguments", failures);
    Expect(!std::filesystem::exists(script.parent_path() / "__pycache__"),
           "Doctor does not leave a Python bytecode cache", failures);
    Expect(!std::filesystem::exists(fixture.paths.BottlesRoot()),
           "real Doctor bridge verification does not create a bottle", failures);
}

}  // namespace

void RunCliTests(std::vector<std::string>& failures)
{
    {
        CliFixture fixture{"standalone bridge spaces"};
        const auto contents = fixture.root / "Moved Awiline.app/Contents";
        for (const auto& name : {"Helpers/awiline", "Frameworks/Python/bin/python3", "Frameworks/Wine/wine",
                                 "Frameworks/Wine/server/wineserver", "Resources/app/scripts/awiline-doctor.py",
                                 "Resources/app/scripts/awiline-launch.py", "Resources/app/scripts/awiline-library.py", "Resources/runtime-manifest.json"}) {
            const auto file = contents / name;
            std::filesystem::create_directories(file.parent_path());
            std::ofstream(file) << "fixture";
            std::filesystem::permissions(file, std::filesystem::perms::owner_all);
        }
        for (const auto& name : {"Resources/support", "Resources/app/launcher", "Resources/app/doctor"})
            std::filesystem::create_directories(contents / name);
        std::ofstream(contents / "Resources/standalone-layout") << "awiline-standalone-v1\n";
        const auto standalone = awiline::core::Paths::Standalone(contents, fixture.root / "managed data");
        Expect(standalone.ok(), "standalone CLI fixture is valid", failures);
        if (standalone.ok()) {
            fixture.paths = standalone.value();
            const auto catalog = awiline::runtime::RuntimeCatalog::Development(fixture.paths);
            awiline::bottle::BottleStore store{fixture.paths};
            awiline::bottle::BottleManager manager{store, fixture.runtimeController};
            awiline::cli::CliContext context{fixture.paths, catalog, manager, fixture.runtimeController, &fixture.processRunner, contents / "Helpers/awiline"};
            const auto invoke = [&context](const std::vector<std::string>& arguments) {
                std::ostringstream out, err;
                const int result = awiline::cli::Run(arguments, context, out, err);
                return Invocation{result, out.str(), err.str()};
            };
            const auto invocation = invoke({"launch", "--bottle", "game-id", "--register", "/game path/game.exe"});
            Expect(invocation.exitCode == 0, "standalone CLI invokes bundled coordinator", failures);
            Expect(fixture.processRunner.Calls().size() == 2, "standalone bridge validates runtime then launches coordinator", failures);
            if (!fixture.processRunner.Calls().empty()) {
                const auto& spec = fixture.processRunner.Calls().back();
                Expect(spec.executable == contents / "Frameworks/Python/bin/python3", "standalone CLI selects embedded Python", failures);
                Expect(spec.arguments == std::vector<std::string>{"-I", "-B", (contents / "Resources/app/scripts/awiline-launch.py").string(),
                           "--repository-root", (fixture.root / "managed data").string(), "--cli", context.cliExecutable.string(), "--bottle", "game-id", "--register", "/game path/game.exe"},
                       "standalone CLI isolates Python and forwards managed data root and helper", failures);
                Expect(spec.handleSigtermCancellation && spec.cancellationGracePeriod == std::chrono::seconds{30},
                       "standalone CLI retains scoped cancellation", failures);
            }
            const auto first_call_count = fixture.processRunner.Calls().size();
            Expect(invoke({"--version"}).exitCode == 0 && fixture.processRunner.Calls().size() == first_call_count,
                   "standalone version does not hash the runtime", failures);
            fixture.processRunner.SetResult({awiline::process::ProcessTerminationKind::Exited, 17, 0});
            const auto rejected_create = invoke({"bottle", "create", "blocked-bottle"});
            Expect(rejected_create.exitCode != 0, "failed standalone manifest check blocks bottle creation", failures);
            Expect(fixture.runtimeController.BootstrapCalls().empty() && !std::filesystem::exists(fixture.paths.BottlesRoot()),
                   "failed manifest check creates no prefix or bottle state", failures);
            Expect(invoke({"run", "--bottle", "blocked-bottle", "/game.exe"}).exitCode != 0,
                   "failed manifest check blocks direct run", failures);
            Expect(fixture.runtimeController.RunCalls().empty() && fixture.runtimeController.ProbeCalls().empty(),
                   "failed manifest check never launches Wine", failures);
            const auto& validation = fixture.processRunner.Calls().back();
            Expect(validation.executable == fixture.paths.PythonExecutable()
                       && validation.arguments == std::vector<std::string>{"-I", "-B", (contents / "Resources/app/scripts/awiline-library.py").string(),
                           "--repository-root", fixture.paths.RepositoryRoot().string(), "runtime-check"},
                   "native runtime preflight invokes isolated bundled library runtime-check", failures);
            fixture.processRunner.SetResult({awiline::process::ProcessTerminationKind::Exited, 0, 0});
            Expect(invoke({"bottle", "create", "allowed-bottle"}).exitCode == 0 && fixture.runtimeController.BootstrapCalls().size() == 1,
                   "successful manifest check permits explicit standalone bottle bootstrap", failures);
        }
    }

    {
        CliFixture fixture{"product-launch"};
        fixture.context.cliExecutable = fixture.root / "awiline";
        std::filesystem::create_directories(fixture.root / "scripts");
        std::ofstream(fixture.root / "scripts/awiline-launch.py") << "# product helper\n";
        const auto invocation = Invoke(fixture, {"launch", "--bottle", "game-uuid", "--cwd", "/app folder", "/app folder/program.exe"});
        Expect(invocation.exitCode == 0, "product launch routes to its coordinator", failures);
        Expect(fixture.processRunner.Calls().size() == 1, "product coordinator runs once", failures);
        if (!fixture.processRunner.Calls().empty()) {
            const auto& args = fixture.processRunner.Calls()[0].arguments;
            Expect(args.size() == 11 && args[1] == (fixture.root / "scripts/awiline-launch.py").string()
                       && args[4] == "--cli" && args.back() == "/app folder/program.exe",
                   "product bridge forwards native CLI identity and literal arguments", failures);
        }
    }
    TestVersionAndInvalidInput(failures);
    TestRegisteredProductLaunchUsesBottlePlan(failures);
    TestExternalProductRegistrationWithPrettyJson(failures);
    TestGraphicsRepairPlan(failures);
    TestBottleCreateListInspect(failures);
    TestRunParsingAndExitBehavior(failures);
    TestDoctorIsReadOnly(failures);
    TestDoctorReportsMissingSubsystem(failures);
    TestDoctorRoutesLiteralArguments(failures);
    TestDoctorRoutesHelpAndBenchmark(failures);
    TestDoctorPropagatesProcessResults(failures);
    TestDoctorRunsWithDefaultProcessRunner(failures);
}
