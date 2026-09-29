#pragma once

#include "bottle/bottle_manager.h"
#include "core/paths.h"
#include "runtime/runtime_catalog.h"
#include "runtime/runtime_controller.h"

#include <iosfwd>
#include <string>
#include <vector>

namespace awiline::cli {

struct CliContext {
    const core::Paths& paths;
    const runtime::RuntimeCatalog& runtimeCatalog;
    bottle::BottleManager& bottleManager;
    runtime::IRuntimeController& runtimeController;
    process::IProcessRunner* processRunner = nullptr;
    std::filesystem::path cliExecutable{};
};

int Run(
    const std::vector<std::string>& arguments,
    CliContext& context,
    std::ostream& output,
    std::ostream& error);

}  // namespace awiline::cli
