#include "bottle/bottle_id.h"

#include <cctype>
#include <utility>

namespace awiline::bottle {
namespace {

bool IsAsciiAlphanumeric(char character)
{
    const unsigned char value = static_cast<unsigned char>(character);
    return std::isalnum(value) != 0 && value <= 0x7f;
}

bool IsRemainingCharacter(char character)
{
    return IsAsciiAlphanumeric(character)
        || character == '.'
        || character == '_'
        || character == '-';
}

}  // namespace

BottleId::BottleId(std::string value)
    : value_(std::move(value))
{
}

core::StatusOr<BottleId> BottleId::Parse(std::string_view value)
{
    if (value.empty()) {
        return core::Status{core::ErrorCode::InvalidArgument, "bottle id must not be empty"};
    }
    if (value.size() > 64) {
        return core::Status{core::ErrorCode::InvalidArgument, "bottle id must not exceed 64 characters"};
    }
    if (!IsAsciiAlphanumeric(value.front())) {
        return core::Status{core::ErrorCode::InvalidArgument, "bottle id must begin with an ASCII letter or digit"};
    }
    for (const char character : value.substr(1)) {
        if (!IsRemainingCharacter(character)) {
            return core::Status{
                core::ErrorCode::InvalidArgument,
                "bottle id may contain only ASCII letters, digits, '.', '_', and '-'",
            };
        }
    }
    return BottleId{std::string{value}};
}

const std::string& BottleId::Value() const noexcept
{
    return value_;
}

}  // namespace awiline::bottle
