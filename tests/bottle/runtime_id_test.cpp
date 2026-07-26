#include "bottle/runtime_id.h"

#include <string>
#include <vector>

namespace {

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

}  // namespace

void RunRuntimeIdTests(std::vector<std::string>& failures)
{
    const std::vector<std::string> valid{
        "wine-11.0-rosetta-baseline",
        "awiline-arm64-future",
        "runtime_1",
    };
    for (const std::string& value : valid) {
        const auto parsed = awiline::bottle::RuntimeId::Parse(value);
        Expect(parsed.ok(), "RuntimeId accepts opaque id '" + value + "'", failures);
        if (parsed.ok()) {
            Expect(parsed.value().Value() == value, "RuntimeId retains opaque id", failures);
        }
    }

    const std::vector<std::string> invalid{
        "",
        "-leading",
        "has space",
        "line\nbreak",
        "contains=equals",
        std::string{"bad\0id", 6},
        std::string(129, 'r'),
    };
    for (const std::string& value : invalid) {
        const auto parsed = awiline::bottle::RuntimeId::Parse(value);
        Expect(!parsed.ok(), "RuntimeId rejects malformed persistence value", failures);
    }
}
