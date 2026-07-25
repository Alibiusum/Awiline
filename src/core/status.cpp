#include "core/status.h"

#include <utility>

namespace awiline::core {

Status::Status(ErrorCode code, std::string message)
    : code_(code), message_(std::move(message))
{
}

Status Status::Ok()
{
    return Status{ErrorCode::Ok, {}};
}

bool Status::ok() const noexcept
{
    return code_ == ErrorCode::Ok;
}

ErrorCode Status::code() const noexcept
{
    return code_;
}

const std::string& Status::message() const noexcept
{
    return message_;
}

}  // namespace awiline::core
