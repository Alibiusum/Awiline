#pragma once

#include "core/status.h"

#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace awiline::core {

class Environment {
public:
    Status Set(std::string key, std::string value);
    bool Remove(std::string_view key);
    [[nodiscard]] bool Contains(std::string_view key) const;
    [[nodiscard]] std::optional<std::string> Get(std::string_view key) const;
    [[nodiscard]] std::vector<std::string> ToEntries() const;

private:
    std::map<std::string, std::string, std::less<>> variables_;
};

}  // namespace awiline::core
