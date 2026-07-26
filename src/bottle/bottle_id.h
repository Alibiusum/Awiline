#pragma once

#include "core/status_or.h"

#include <string>
#include <string_view>

namespace awiline::bottle {

class BottleId {
public:
    [[nodiscard]] static core::StatusOr<BottleId> Parse(std::string_view value);

    [[nodiscard]] const std::string& Value() const noexcept;

    friend bool operator==(const BottleId&, const BottleId&) = default;

private:
    explicit BottleId(std::string value);

    std::string value_;
};

}  // namespace awiline::bottle
