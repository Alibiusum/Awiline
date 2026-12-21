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
#include <cstdlib>
#include <pwd.h>
#include <unistd.h>

int main(int argc, char* argv[])
{
    char executable_path[PATH_MAX];
    uint32_t executable_size = sizeof(executable_path);
    if (_NSGetExecutablePath(executable_path, &executable_size) != 0) {
        std::cerr << "Could not resolve Awiline helper path.\n";
        return 1;
    }
    std::vector<std::string> arguments;
    for (int index = 1; index < argc; ++index) arguments.emplace_back(argv[index]);
#ifdef AWILINE_STANDALONE
    std::filesystem::path data_root;
    if (const char* override_root = std::getenv("AWILINE_DATA_ROOT")) {
        data_root = override_root;
    } else {
        const passwd* account = getpwuid(getuid());
        if (account == nullptr || account->pw_dir == nullptr) {
            std::cerr << "Could not resolve the current user's Awiline data directory.\n";
            return 1;
        }
        data_root = std::filesystem::path{account->pw_dir} / "Library/Application Support/Awiline";
    }
    if (arguments.size() >= 2 && arguments[0] == "--repository-root") {
        data_root = arguments[1];
        arguments.erase(arguments.begin(), arguments.begin() + 2);
    }
    const auto resolved_paths = awiline::core::Paths::FromExecutable(executable_path, data_root);
    if (!resolved_paths.ok()) {
        std::cerr << resolved_paths.status().message() << '\n';
        return 1;
    }
    const awiline::core::Paths paths = resolved_paths.value();
#else
    const awiline::core::Paths paths = [&arguments] {
        if (arguments.size() >= 2 && arguments[0] == "--repository-root") {
            const std::filesystem::path repository_root{arguments[1]};
            arguments.erase(arguments.begin(), arguments.begin() + 2);
            return awiline::core::Paths{repository_root};
        }
        return awiline::core::Paths::Development();
    }();
#endif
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

    return awiline::cli::Run(arguments, context, std::cout, std::cerr);
}
