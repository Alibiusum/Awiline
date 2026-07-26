#pragma once

#include "bottle/bottle_id.h"
#include "bottle/runtime_id.h"
#include "core/status_or.h"

#include <string>
#include <string_view>

namespace awiline::bottle {

enum class PrefixMode {
    Wow64,
};

enum class BootstrapAddonPolicy {
    Default,
    DisabledDuringBootstrap,
};

struct BottleMetadata {
    BottleId id;
    RuntimeId runtimeId;
    PrefixMode prefixMode;
    BootstrapAddonPolicy bootstrapAddonPolicy;

    bool operator==(const BottleMetadata&) const = default;
};

[[nodiscard]] std::string SerializeBottleMetadata(const BottleMetadata& metadata);
[[nodiscard]] core::StatusOr<BottleMetadata> ParseBottleMetadata(std::string_view text);

}  // namespace awiline::bottle
