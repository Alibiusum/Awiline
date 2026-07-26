#include "bottle/bottle_state.h"

namespace awiline::bottle {

std::string SerializeBottleState(BottleState state)
{
    switch (state) {
    case BottleState::Creating:
        return "creating\n";
    case BottleState::Ready:
        return "ready\n";
    case BottleState::Broken:
        return "broken\n";
    }
    return {};
}

core::StatusOr<BottleState> ParseBottleState(std::string_view text)
{
    if (text.find('\0') != std::string_view::npos) {
        return core::Status{core::ErrorCode::InvalidData, "bottle state contains NUL"};
    }
    if (text == "creating\n") {
        return BottleState::Creating;
    }
    if (text == "ready\n") {
        return BottleState::Ready;
    }
    if (text == "broken\n") {
        return BottleState::Broken;
    }
    return core::Status{core::ErrorCode::InvalidData, "bottle state has an unknown or noncanonical value"};
}

core::Status ValidateBottleStateTransition(
    std::optional<BottleState> current,
    BottleState next)
{
    if (!current) {
        if (next == BottleState::Creating) {
            return core::Status::Ok();
        }
    } else if (*current == next) {
        return core::Status::Ok();
    } else if (*current == BottleState::Creating
               && (next == BottleState::Ready || next == BottleState::Broken)) {
        return core::Status::Ok();
    }

    return core::Status{core::ErrorCode::InvalidArgument, "invalid bottle state transition"};
}

}  // namespace awiline::bottle
