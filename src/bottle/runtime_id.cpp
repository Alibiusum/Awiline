#include "bottle/runtime_id.h"

#include <cctype>
#include <utility>

namespace awiline::bottle {
namespace {

bool IsAsciiAlphanumeric(char character)
{
    const unsigned char value = static_cast<unsigned char>(character);
    return value <= 0x7f && std::isalnum(value) != 0;
}

bool IsRuntimeIdCharacter(char character)
{
    return IsAsciiAlphanumeric(character)
        || character == '.'
        || character == '_'
        || character == '-';
}

}  // namespace

RuntimeId::RuntimeId(std::string value)
    : value_(std::move(value))
{
}

core::StatusOr<RuntimeId> RuntimeId::Parse(std::string_view value)
{
    if (value.empty()) {
        return core::Status{core::ErrorCode::InvalidArgument, "runtime id must not be empty"};
    }
    if (value.size() > 128) {
        return core::Status{core::ErrorCode::InvalidArgument, "runtime id must not exceed 128 characters"};
    }
    if (!IsAsciiAlphanumeric(value.front())) {
        return core::Status{core::ErrorCode::InvalidArgument, "runtime id must begin with an ASCII letter or digit"};
    }
    for (const char character : value.substr(1)) {
        if (!IsRuntimeIdCharacter(character)) {
            return core::Status{
                core::ErrorCode::InvalidArgument,
                "runtime id may contain only ASCII letters, digits, '.', '_', and '-'",
            };
        }
    }
    return RuntimeId{std::string{value}};
}

const std::string& RuntimeId::Value() const noexcept
{
    return value_;
}

}  // namespace awiline::bottle
