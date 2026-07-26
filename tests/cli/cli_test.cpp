#include "cli/cli.h"
#include "support/fake_runtime_controller.h"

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
    return awiline::bottle::RuntimeId::Parse("wine-11.0-rosetta-baseline").value();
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
        , context{paths, catalog, manager, runtimeController}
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
    awiline::cli::CliContext context;
};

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

void TestBottleCreateListInspect(std::vector<std::string>& failures)
{
    CliFixture fixture{"bottles"};
    const Invocation create = Invoke(fixture, {"bottle", "create", "game-test"});
    Expect(create.exitCode == 0, "bottle create exits zero", failures);
    Expect(create.out.find("Creating bottle 'game-test'") != std::string::npos,
           "create labels bottle", failures);
    Expect(create.out.find("Runtime: wine-11.0-rosetta-baseline") != std::string::npos,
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
        list.out == "game-test\tready\twine-11.0-rosetta-baseline\n",
        "bottle list output is compact and deterministic",
        failures);

    const Invocation inspect = Invoke(fixture, {"bottle", "inspect", "game-test"});
    Expect(inspect.exitCode == 0, "bottle inspect exits zero", failures);
    Expect(inspect.out.find("id: game-test\n") != std::string::npos, "inspect reports id", failures);
    Expect(inspect.out.find("runtime_id: wine-11.0-rosetta-baseline\n") != std::string::npos,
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
}

void TestDoctorIsReadOnly(std::vector<std::string>& failures)
{
    CliFixture fixture{"doctor"};
    const std::filesystem::path sentinel =
        fixture.paths.DevRoot() / "cache" / "awiline-doctor-prefix-sentinel";
    Expect(!std::filesystem::exists(sentinel), "doctor sentinel starts absent", failures);

    const Invocation doctor = Invoke(fixture, {"doctor"});
    Expect(doctor.exitCode == 0, "doctor passes healthy fake development environment", failures);
    Expect(doctor.out.find("Runtime: wine-11.0-rosetta-baseline [PASS]") != std::string::npos,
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
}

}  // namespace

void RunCliTests(std::vector<std::string>& failures)
{
    TestVersionAndInvalidInput(failures);
    TestBottleCreateListInspect(failures);
    TestRunParsingAndExitBehavior(failures);
    TestDoctorIsReadOnly(failures);
}
