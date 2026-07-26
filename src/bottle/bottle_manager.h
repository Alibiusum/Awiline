#pragma once

#include "bottle/bottle_store.h"
#include "process/process_runner.h"
#include "runtime/runtime_controller.h"

#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace awiline::bottle {

class BottleManager {
public:
    BottleManager(BottleStore& store, runtime::IRuntimeController& runtime_controller);

    [[nodiscard]] core::StatusOr<BottleRecord> CreateBottle(const BottleMetadata& metadata);
    [[nodiscard]] core::StatusOr<std::vector<BottleRecord>> ListBottles() const;
    [[nodiscard]] core::StatusOr<BottleRecord> InspectBottle(const BottleId& id) const;
    [[nodiscard]] core::StatusOr<process::ProcessResult> Run(
        const BottleId& id,
        const std::filesystem::path& windows_executable,
        const std::vector<std::string>& arguments,
        const std::optional<std::filesystem::path>& working_directory);

private:
    [[nodiscard]] core::Status PreserveFailureAndMarkBroken(
        const BottleId& id,
        const core::Status& failure);

    BottleStore& store_;
    runtime::IRuntimeController& runtime_controller_;
};

}  // namespace awiline::bottle
