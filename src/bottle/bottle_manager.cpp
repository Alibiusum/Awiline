#include "bottle/bottle_manager.h"

namespace awiline::bottle {

BottleManager::BottleManager(
    BottleStore& store,
    runtime::IRuntimeController& runtime_controller)
    : store_(store)
    , runtime_controller_(runtime_controller)
{
}

core::Status BottleManager::PreserveFailureAndMarkBroken(
    const BottleId& id,
    const core::Status& failure)
{
    const core::Status broken_status = store_.TransitionState(id, BottleState::Broken);
    if (broken_status.ok()) {
        return failure;
    }
    return core::Status{
        failure.code(),
        failure.message() + "; additionally failed to persist Broken state: "
            + broken_status.message(),
    };
}

core::StatusOr<BottleRecord> BottleManager::CreateBottle(const BottleMetadata& metadata)
{
    const auto skeleton = store_.CreateSkeleton(metadata);
    if (!skeleton.ok()) {
        return skeleton.status();
    }

    const core::Status bootstrap_status =
        runtime_controller_.Bootstrap(skeleton.value().metadata, skeleton.value().prefix);
    if (!bootstrap_status.ok()) {
        return PreserveFailureAndMarkBroken(metadata.id, bootstrap_status);
    }

    const core::Status health_status =
        runtime_controller_.CheckHealth(skeleton.value().metadata, skeleton.value().prefix);
    if (!health_status.ok()) {
        return PreserveFailureAndMarkBroken(metadata.id, health_status);
    }

    const core::Status ready_status = store_.TransitionState(metadata.id, BottleState::Ready);
    if (!ready_status.ok()) {
        return PreserveFailureAndMarkBroken(metadata.id, ready_status);
    }
    return store_.Load(metadata.id);
}

core::StatusOr<std::vector<BottleRecord>> BottleManager::ListBottles() const
{
    return store_.List();
}

core::StatusOr<BottleRecord> BottleManager::InspectBottle(const BottleId& id) const
{
    return store_.Load(id);
}

core::StatusOr<process::ProcessResult> BottleManager::Run(
    const BottleId& id,
    const std::filesystem::path& windows_executable,
    const std::vector<std::string>& arguments,
    const std::optional<std::filesystem::path>& working_directory)
{
    const auto bottle = store_.Load(id);
    if (!bottle.ok()) {
        return bottle.status();
    }
    if (bottle.value().state != BottleState::Ready) {
        return core::Status{
            core::ErrorCode::BottleNotReady,
            "bottle is not ready: '" + id.Value() + "'",
        };
    }

    return runtime_controller_.Run(
        bottle.value().metadata,
        bottle.value().prefix,
        windows_executable,
        arguments,
        working_directory);
}

}  // namespace awiline::bottle
