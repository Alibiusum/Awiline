#include "bottle/bottle_metadata.h"

#include <array>
#include <optional>
#include <utility>

namespace awiline::bottle {
namespace {

core::Status Corrupt(std::string message)
{
    return core::Status{core::ErrorCode::InvalidData, std::move(message)};
}

std::optional<std::string_view> TakeLine(std::string_view& remaining)
{
    const std::size_t newline = remaining.find('\n');
    if (newline == std::string_view::npos) {
        return std::nullopt;
    }
    const std::string_view line = remaining.substr(0, newline);
    remaining.remove_prefix(newline + 1);
    return line;
}

std::optional<std::string_view> ValueAfter(
    std::string_view line,
    std::string_view expected_key)
{
    if (!line.starts_with(expected_key)) {
        return std::nullopt;
    }
    const std::string_view value = line.substr(expected_key.size());
    if (value.empty()) {
        return std::nullopt;
    }
    return value;
}

std::string_view PrefixModeValue(PrefixMode mode)
{
    switch (mode) {
    case PrefixMode::Wow64:
        return "wow64";
    }
    return {};
}

std::string_view BootstrapPolicyValue(BootstrapAddonPolicy policy)
{
    switch (policy) {
    case BootstrapAddonPolicy::Default:
        return "default";
    case BootstrapAddonPolicy::DisabledDuringBootstrap:
        return "disabled_during_bootstrap";
    }
    return {};
}

}  // namespace

std::string SerializeBottleMetadata(const BottleMetadata& metadata)
{
    return "schema_version=1\n"
        "id=" + metadata.id.Value() + "\n"
        "runtime_id=" + metadata.runtimeId.Value() + "\n"
        "prefix_mode=" + std::string{PrefixModeValue(metadata.prefixMode)} + "\n"
        "bootstrap_addons=" + std::string{BootstrapPolicyValue(metadata.bootstrapAddonPolicy)} + "\n";
}

core::StatusOr<BottleMetadata> ParseBottleMetadata(std::string_view text)
{
    if (text.find('\0') != std::string_view::npos) {
        return Corrupt("bottle metadata contains NUL");
    }

    std::string_view remaining = text;
    std::array<std::string_view, 5> lines;
    for (std::string_view& line : lines) {
        const std::optional<std::string_view> next = TakeLine(remaining);
        if (!next) {
            return Corrupt("bottle metadata must contain five newline-terminated fields");
        }
        line = *next;
    }
    if (!remaining.empty()) {
        return Corrupt("bottle metadata contains extra fields or blank lines");
    }
    if (lines[0] != "schema_version=1") {
        return Corrupt("bottle metadata has unsupported schema or field order");
    }

    const auto id_value = ValueAfter(lines[1], "id=");
    const auto runtime_value = ValueAfter(lines[2], "runtime_id=");
    const auto prefix_value = ValueAfter(lines[3], "prefix_mode=");
    const auto bootstrap_value = ValueAfter(lines[4], "bootstrap_addons=");
    if (!id_value || !runtime_value || !prefix_value || !bootstrap_value) {
        return Corrupt("bottle metadata has missing, malformed, or out-of-order fields");
    }

    const auto id = BottleId::Parse(*id_value);
    if (!id.ok()) {
        return Corrupt("bottle metadata contains an invalid bottle id");
    }
    const auto runtime_id = RuntimeId::Parse(*runtime_value);
    if (!runtime_id.ok()) {
        return Corrupt("bottle metadata contains an invalid runtime id");
    }
    if (*prefix_value != "wow64") {
        return Corrupt("bottle metadata contains an unknown prefix mode");
    }

    BootstrapAddonPolicy bootstrap_policy;
    if (*bootstrap_value == "default") {
        bootstrap_policy = BootstrapAddonPolicy::Default;
    } else if (*bootstrap_value == "disabled_during_bootstrap") {
        bootstrap_policy = BootstrapAddonPolicy::DisabledDuringBootstrap;
    } else {
        return Corrupt("bottle metadata contains an unknown bootstrap add-on policy");
    }

    return BottleMetadata{
        id.value(),
        runtime_id.value(),
        PrefixMode::Wow64,
        bootstrap_policy,
    };
}

}  // namespace awiline::bottle
