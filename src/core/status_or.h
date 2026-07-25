#pragma once

#include "core/status.h"

#include <utility>
#include <variant>

namespace awiline::core {

template <typename T>
class StatusOr {
public:
    StatusOr(const T& value)
        : storage_(value)
    {
    }

    StatusOr(T&& value)
        : storage_(std::move(value))
    {
    }

    StatusOr(const Status& status)
        : storage_(NormalizeError(status))
    {
    }

    StatusOr(Status&& status)
        : storage_(NormalizeError(std::move(status)))
    {
    }

    [[nodiscard]] bool ok() const noexcept
    {
        return std::holds_alternative<T>(storage_);
    }

    [[nodiscard]] const Status& status() const noexcept
    {
        if (const Status* error = std::get_if<Status>(&storage_)) {
            return *error;
        }
        static const Status ok_status = Status::Ok();
        return ok_status;
    }

    [[nodiscard]] T& value()
    {
        return std::get<T>(storage_);
    }

    [[nodiscard]] const T& value() const
    {
        return std::get<T>(storage_);
    }

private:
    static Status NormalizeError(Status status)
    {
        if (status.ok()) {
            return Status{
                ErrorCode::InternalInvariantViolation,
                "StatusOr error state cannot contain Status::Ok",
            };
        }
        return status;
    }

    std::variant<T, Status> storage_;
};

}  // namespace awiline::core
