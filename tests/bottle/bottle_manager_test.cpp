#include "bottle/bottle_manager.h"
#include "support/fake_runtime_controller.h"

#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <vector>

namespace {

using awiline::bottle::BootstrapAddonPolicy;
using awiline::bottle::BottleId;
using awiline::bottle::BottleManager;
using awiline::bottle::BottleMetadata;
using awiline::bottle::BottleState;
using awiline::bottle::BottleStore;
using awiline::bottle::PrefixMode;
using awiline::bottle::RuntimeId;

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

BottleMetadata Metadata(std::string_view id)
{
    return BottleMetadata{
        RequireBottleId(id),
        RuntimeId::Parse("wine-11.0-rosetta-baseline").value(),
        PrefixMode::Wow64,
        BootstrapAddonPolicy::DisabledDuringBootstrap,
    };
}

std::filesystem::path TemporaryRepository(std::string_view label)
{
    return std::filesystem::temp_directory_path()
        / ("awiline-bottle-manager-" + std::string{label} + '-' + std::to_string(getpid()));
}

void RemoveTree(const std::filesystem::path& path)
{
    std::error_code ignored;
    std::filesystem::remove_all(path, ignored);
}

void TestSuccessfulCreate(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("create");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    BottleManager manager{store, runtime};
    const BottleMetadata metadata = Metadata("game-test");

    const auto created = manager.CreateBottle(metadata);
    Expect(created.ok(), "manager creates bottle after bootstrap and health pass", failures);
    if (created.ok()) {
        Expect(created.value().state == BottleState::Ready, "created bottle is Ready", failures);
        Expect(created.value().metadata == metadata, "created bottle retains metadata", failures);
        Expect(
            created.value().prefix == root / ".awiline-dev/state/bottles/game-test/prefix",
            "created bottle exposes isolated prefix",
            failures);
    }
    Expect(runtime.BootstrapCalls().size() == 1, "create bootstraps exactly once", failures);
    Expect(runtime.HealthCalls().size() == 1, "create health-checks exactly once", failures);
    if (!runtime.BootstrapCalls().empty() && !runtime.HealthCalls().empty()) {
        Expect(
            runtime.BootstrapCalls().front().prefix == runtime.HealthCalls().front().prefix,
            "bootstrap and health use the same prefix",
            failures);
        Expect(
            runtime.BootstrapCalls().front().metadata == metadata,
            "bootstrap receives persisted metadata",
            failures);
    }

    const auto persisted = store.Load(metadata.id);
    Expect(
        persisted.ok() && persisted.value().state == BottleState::Ready,
        "Ready state is persisted",
        failures);
    RemoveTree(root);
}

void TestBootstrapFailurePreservesBrokenBottle(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("bootstrap-failure");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    runtime.SetBootstrapStatus({
        awiline::core::ErrorCode::BottleBootstrapFailed,
        "diagnostic bootstrap failure",
    });
    BottleManager manager{store, runtime};
    const BottleMetadata metadata = Metadata("broken-bootstrap");

    const auto created = manager.CreateBottle(metadata);
    Expect(!created.ok(), "bootstrap failure fails create", failures);
    if (!created.ok()) {
        Expect(
            created.status().code() == awiline::core::ErrorCode::BottleBootstrapFailed,
            "bootstrap error category is retained",
            failures);
        Expect(
            created.status().message().find("diagnostic bootstrap failure") != std::string::npos,
            "bootstrap diagnostic message is retained",
            failures);
    }
    Expect(runtime.HealthCalls().empty(), "health is not called after bootstrap failure", failures);
    const auto persisted = store.Load(metadata.id);
    Expect(persisted.ok(), "failed bottle remains available for diagnosis", failures);
    if (persisted.ok()) {
        Expect(persisted.value().state == BottleState::Broken, "bootstrap failure persists Broken", failures);
        Expect(std::filesystem::is_directory(persisted.value().prefix), "failed prefix is retained", failures);
    }
    RemoveTree(root);
}

void TestHealthFailurePreservesBrokenBottle(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("health-failure");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    runtime.SetHealthStatus({
        awiline::core::ErrorCode::BottleNotReady,
        "SysWOW64 incomplete",
    });
    BottleManager manager{store, runtime};
    const BottleMetadata metadata = Metadata("broken-health");

    const auto created = manager.CreateBottle(metadata);
    Expect(!created.ok(), "health failure fails create", failures);
    const auto persisted = store.Load(metadata.id);
    Expect(
        persisted.ok() && persisted.value().state == BottleState::Broken,
        "health failure persists Broken state",
        failures);
    RemoveTree(root);
}

void TestDuplicateDoesNotInvokeRuntime(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("duplicate");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    BottleManager manager{store, runtime};
    const BottleMetadata metadata = Metadata("duplicate");
    Expect(manager.CreateBottle(metadata).ok(), "duplicate fixture creates once", failures);

    const auto duplicate = manager.CreateBottle(metadata);
    Expect(!duplicate.ok(), "manager rejects duplicate bottle", failures);
    if (!duplicate.ok()) {
        Expect(
            duplicate.status().code() == awiline::core::ErrorCode::AlreadyExists,
            "duplicate manager create uses AlreadyExists",
            failures);
    }
    Expect(runtime.BootstrapCalls().size() == 1, "duplicate does not bootstrap again", failures);
    RemoveTree(root);
}

void TestRunRequiresReadyAndPreservesChildResult(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("run");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    BottleManager manager{store, runtime};
    const BottleMetadata ready_metadata = Metadata("ready-game");
    Expect(manager.CreateBottle(ready_metadata).ok(), "run fixture creates Ready bottle", failures);
    runtime.SetRunResult(awiline::process::ProcessResult{
        awiline::process::ProcessTerminationKind::Exited,
        37,
        0,
    });

    const std::filesystem::path executable{"/tmp/Awiline Game/game.exe"};
    const std::filesystem::path working_directory{"/tmp/Awiline Game"};
    const std::vector<std::string> arguments{"--literal", "space value", "$HOME"};
    const auto run = manager.Run(
        ready_metadata.id,
        executable,
        arguments,
        working_directory);
    Expect(run.ok(), "manager returns successfully spawned child result", failures);
    if (run.ok()) {
        Expect(run.value().exitCode == 37, "manager preserves nonzero child exit", failures);
    }
    Expect(runtime.RunCalls().size() == 1, "Ready bottle invokes runtime once", failures);
    if (!runtime.RunCalls().empty()) {
        const auto& call = runtime.RunCalls().front();
        Expect(call.metadata == ready_metadata, "run uses persisted metadata", failures);
        Expect(call.windowsExecutable == executable, "run preserves executable", failures);
        Expect(call.arguments == arguments, "run preserves arguments", failures);
        Expect(call.workingDirectory == working_directory, "run preserves cwd", failures);
    }

    const BottleMetadata creating_metadata = Metadata("still-creating");
    Expect(store.CreateSkeleton(creating_metadata).ok(), "creating fixture is published", failures);
    const auto not_ready = manager.Run(
        creating_metadata.id,
        executable,
        {},
        std::nullopt);
    Expect(!not_ready.ok(), "manager rejects Creating bottle run", failures);
    if (!not_ready.ok()) {
        Expect(
            not_ready.status().code() == awiline::core::ErrorCode::BottleNotReady,
            "Creating bottle run uses BottleNotReady",
            failures);
    }
    Expect(runtime.RunCalls().size() == 1, "not-ready bottle does not invoke runtime", failures);
    RemoveTree(root);
}

void TestListAndInspect(std::vector<std::string>& failures)
{
    const std::filesystem::path root = TemporaryRepository("query");
    RemoveTree(root);
    BottleStore store{awiline::core::Paths{root}};
    awiline::test::FakeRuntimeController runtime;
    BottleManager manager{store, runtime};
    Expect(manager.CreateBottle(Metadata("zeta")).ok(), "query fixture zeta creates", failures);
    Expect(manager.CreateBottle(Metadata("Alpha")).ok(), "query fixture Alpha creates", failures);

    const auto listed = manager.ListBottles();
    Expect(listed.ok() && listed.value().size() == 2, "manager lists bottles", failures);
    if (listed.ok() && listed.value().size() == 2) {
        Expect(
            listed.value()[0].metadata.id.Value() == "Alpha"
                && listed.value()[1].metadata.id.Value() == "zeta",
            "manager retains deterministic store order",
            failures);
    }
    const auto inspected = manager.InspectBottle(RequireBottleId("Alpha"));
    Expect(
        inspected.ok() && inspected.value().state == BottleState::Ready,
        "manager inspects persisted Ready bottle",
        failures);
    RemoveTree(root);
}

}  // namespace

void RunBottleManagerTests(std::vector<std::string>& failures)
{
    TestSuccessfulCreate(failures);
    TestBootstrapFailurePreservesBrokenBottle(failures);
    TestHealthFailurePreservesBrokenBottle(failures);
    TestDuplicateDoesNotInvokeRuntime(failures);
    TestRunRequiresReadyAndPreservesChildResult(failures);
    TestListAndInspect(failures);
}
