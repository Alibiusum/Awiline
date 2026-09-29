#include "bottle/bottle_manager.h"
#include "bottle/bottle_store.h"
#include "cli/cli.h"
#include "core/paths.h"
#include "process/process_runner.h"
#include "runtime/runtime_catalog.h"
#include "runtime/runtime_controller.h"

#include <iostream>
#include <string>
#include <vector>
#include <mach-o/dyld.h>
#include <limits.h>

int main(int argc, char* argv[])
{
    char executable_path[PATH_MAX];
    uint32_t executable_size = sizeof(executable_path);
    if (_NSGetExecutablePath(executable_path, &executable_size) != 0) {
        std::cerr << "Could not resolve Awiline helper path.\n";
        return 1;
    }
    const awiline::core::Paths paths = awiline::core::Paths::Development();
    const awiline::runtime::RuntimeCatalog runtime_catalog =
        awiline::runtime::RuntimeCatalog::Development(paths);
    awiline::process::PosixProcessRunner process_runner;
    awiline::runtime::RuntimeController runtime_controller{
        runtime_catalog,
        process_runner,
        awiline::runtime::BuildControlledHostEnvironment(),
    };
    awiline::bottle::BottleStore bottle_store{paths};
    awiline::bottle::BottleManager bottle_manager{bottle_store, runtime_controller};
    awiline::cli::CliContext context{
        paths,
        runtime_catalog,
        bottle_manager,
        runtime_controller,
        &process_runner,
        std::filesystem::canonical(executable_path),
    };

    std::vector<std::string> arguments;
    arguments.reserve(static_cast<std::size_t>(argc > 0 ? argc - 1 : 0));
    for (int index = 1; index < argc; ++index) {
        arguments.emplace_back(argv[index]);
    }
    return awiline::cli::Run(arguments, context, std::cout, std::cerr);
}
