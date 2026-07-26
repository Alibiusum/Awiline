#pragma once

#include <string>

namespace awiline::core {

enum class ErrorCode {
    Ok,
    InvalidArgument,
    InvalidData,
    NotFound,
    AlreadyExists,
    IoError,
    RuntimeUnavailable,
    RuntimeVersionMismatch,
    BottleNotFound,
    BottleNotReady,
    BottleBootstrapFailed,
    ProcessSpawnFailed,
    ProcessFailed,
    InternalInvariantViolation,
};

class Status {
public:
    Status(ErrorCode code, std::string message);

    static Status Ok();

    [[nodiscard]] bool ok() const noexcept;
    [[nodiscard]] ErrorCode code() const noexcept;
    [[nodiscard]] const std::string& message() const noexcept;

private:
    ErrorCode code_;
    std::string message_;
};

}  // namespace awiline::core
