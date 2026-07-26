#pragma once

#include "core/status.h"
#include "core/status_or.h"

#include <optional>
#include <string>
#include <string_view>

namespace awiline::bottle {

enum class BottleState {
    Creating,
    Ready,
    Broken,
};

[[nodiscard]] std::string SerializeBottleState(BottleState state);
[[nodiscard]] core::StatusOr<BottleState> ParseBottleState(std::string_view text);
[[nodiscard]] core::Status ValidateBottleStateTransition(
    std::optional<BottleState> current,
    BottleState next);

}  // namespace awiline::bottle
