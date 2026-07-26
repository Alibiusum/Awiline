#pragma once

#include "bottle/runtime_id.h"

#include <filesystem>
#include <string>

namespace awiline::runtime {

struct RuntimeDescriptor {
    bottle::RuntimeId id;
    std::filesystem::path wineExecutable;
    std::string hostArchitecture;
    std::string wineHostArchitecture;
    bool guestX64Supported;
    bool guestX86Supported;
    std::string cpuTranslation;

    bool operator==(const RuntimeDescriptor&) const = default;
};

}  // namespace awiline::runtime
