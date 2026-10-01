#pragma once

#include "bottle/bottle_manager.h"
#include "core/paths.h"
#include "process/process_runner.h"
#include "runtime/runtime_catalog.h"

#include <filesystem>
#include <string>
#include <vector>

namespace awiline::launcher {

struct RegisteredLaunchPlan {
    std::string bottleId;
    process::ProcessSpec process;
};

[[nodiscard]] core::StatusOr<RegisteredLaunchPlan> ResolveRegisteredLaunch(
    const core::Paths& paths,
    bottle::BottleManager& bottles,
    const runtime::RuntimeCatalog& runtimes,
    const std::string& requested_bottle,
    const std::filesystem::path& source_executable,
    const std::vector<std::string>& arguments);

}  // namespace awiline::launcher
