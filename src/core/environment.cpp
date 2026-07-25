#include "core/environment.h"

#include <utility>

namespace awiline::core {

Status Environment::Set(std::string key, std::string value)
{
    if (key.empty()) {
        return Status{ErrorCode::InvalidArgument, "environment variable key must not be empty"};
    }
    if (key.find('=') != std::string::npos) {
        return Status{ErrorCode::InvalidArgument, "environment variable key must not contain '='"};
    }
    if (key.find('\0') != std::string::npos) {
        return Status{ErrorCode::InvalidArgument, "environment variable key must not contain NUL"};
    }
    if (value.find('\0') != std::string::npos) {
        return Status{ErrorCode::InvalidArgument, "environment variable value must not contain NUL"};
    }

    variables_.insert_or_assign(std::move(key), std::move(value));
    return Status::Ok();
}

bool Environment::Remove(std::string_view key)
{
    const auto found = variables_.find(key);
    if (found == variables_.end()) {
        return false;
    }
    variables_.erase(found);
    return true;
}

bool Environment::Contains(std::string_view key) const
{
    return variables_.contains(key);
}

std::optional<std::string> Environment::Get(std::string_view key) const
{
    const auto found = variables_.find(key);
    if (found == variables_.end()) {
        return std::nullopt;
    }
    return found->second;
}

std::vector<std::string> Environment::ToEntries() const
{
    std::vector<std::string> entries;
    entries.reserve(variables_.size());
    for (const auto& [key, value] : variables_) {
        entries.push_back(key + '=' + value);
    }
    return entries;
}

}  // namespace awiline::core
