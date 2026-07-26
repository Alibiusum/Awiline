#include "bottle/bottle_id.h"

#include <string>
#include <vector>

namespace {

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

void TestValidBottleIds(std::vector<std::string>& failures)
{
    const std::vector<std::string> valid{
        "a",
        "Game-1",
        "game_test",
        "game.test",
        std::string(64, 'x'),
    };

    for (const std::string& value : valid) {
        const auto parsed = awiline::bottle::BottleId::Parse(value);
        Expect(parsed.ok(), "BottleId accepts '" + value + "'", failures);
        if (parsed.ok()) {
            Expect(parsed.value().Value() == value, "BottleId retains '" + value + "'", failures);
        }
    }
}

void TestInvalidBottleIds(std::vector<std::string>& failures)
{
    const std::vector<std::string> invalid{
        "",
        ".",
        "..",
        "../evil",
        "foo/bar",
        "foo\\bar",
        "/absolute",
        "has space",
        "-leading",
        "_leading",
        ".leading",
        std::string(65, 'x'),
        std::string{"bad\0id", 6},
    };

    for (const std::string& value : invalid) {
        const auto parsed = awiline::bottle::BottleId::Parse(value);
        Expect(!parsed.ok(), "BottleId rejects invalid input", failures);
        if (!parsed.ok()) {
            Expect(parsed.status().code() == awiline::core::ErrorCode::InvalidArgument,
                   "invalid BottleId uses InvalidArgument", failures);
        }
    }
}

}  // namespace

void RunBottleIdTests(std::vector<std::string>& failures)
{
    TestValidBottleIds(failures);
    TestInvalidBottleIds(failures);
}
