#include "core/environment.h"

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

void RunEnvironmentTests(std::vector<std::string>& failures)
{
    awiline::core::Environment environment;
    Expect(environment.ToEntries().empty(), "Environment starts empty", failures);

    Expect(environment.Set("ALPHA", "one").ok(), "Environment accepts a valid variable", failures);
    Expect(environment.Contains("ALPHA"), "Environment contains a set key", failures);
    Expect(environment.Get("ALPHA") == "one", "Environment returns a set value", failures);

    Expect(environment.Set("ALPHA", "replacement").ok(), "Environment replaces an existing key", failures);
    Expect(environment.Get("ALPHA") == "replacement", "Environment retains replacement value", failures);
    Expect(environment.ToEntries().size() == 1, "Environment replacement does not duplicate a key", failures);

    Expect(environment.Set("EMPTY", "").ok(), "Environment accepts an empty value", failures);
    Expect(environment.Get("EMPTY") == "", "Environment retains an empty value", failures);
    Expect(environment.Set("EQUALS", "left=right").ok(), "Environment accepts equals in a value", failures);
    Expect(environment.Get("EQUALS") == "left=right", "Environment retains equals in a value", failures);

    Expect(environment.Remove("ALPHA"), "Environment removes an existing key", failures);
    Expect(!environment.Contains("ALPHA"), "Environment no longer contains a removed key", failures);
    Expect(!environment.Remove("MISSING"), "Environment reports a missing removal", failures);

    Expect(!environment.Set("", "value").ok(), "Environment rejects an empty key", failures);
    Expect(!environment.Set("BAD=KEY", "value").ok(), "Environment rejects equals in a key", failures);

    const std::string nul_key{"BAD\0KEY", 7};
    const awiline::core::Status nul_key_status = environment.Set(nul_key, "value");
    Expect(!nul_key_status.ok(), "Environment rejects NUL in a key", failures);
    Expect(nul_key_status.code() == awiline::core::ErrorCode::InvalidArgument,
           "invalid environment key uses InvalidArgument", failures);

    const std::string nul_value{"bad\0value", 9};
    const awiline::core::Status nul_value_status = environment.Set("VALID", nul_value);
    Expect(!nul_value_status.ok(), "Environment rejects NUL in a value", failures);
    Expect(nul_value_status.code() == awiline::core::ErrorCode::InvalidArgument,
           "invalid environment value uses InvalidArgument", failures);

    awiline::core::Environment ordered;
    Expect(ordered.Set("ZETA", "last").ok(), "Environment accepts ZETA", failures);
    Expect(ordered.Set("ALPHA", "first").ok(), "Environment accepts ALPHA", failures);
    Expect(ordered.Set("MIDDLE", "middle").ok(), "Environment accepts MIDDLE", failures);
    const std::vector<std::string> expected_entries{
        "ALPHA=first",
        "MIDDLE=middle",
        "ZETA=last",
    };
    Expect(ordered.ToEntries() == expected_entries, "Environment entries are deterministic", failures);
}
