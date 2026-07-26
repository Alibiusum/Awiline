#pragma once

#include "core/status_or.h"

#include <string>
#include <string_view>

namespace awiline::bottle {

class RuntimeId {
public:
    [[nodiscard]] static core::StatusOr<RuntimeId> Parse(std::string_view value);

    [[nodiscard]] const std::string& Value() const noexcept;

    friend bool operator==(const RuntimeId&, const RuntimeId&) = default;

private:
    explicit RuntimeId(std::string value);

    std::string value_;
};

}  // namespace awiline::bottle
