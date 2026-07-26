#include "bottle/bottle_state.h"

#include <optional>
#include <string>
#include <vector>

namespace {

using awiline::bottle::BottleState;

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

}  // namespace

void RunBottleStateTests(std::vector<std::string>& failures)
{
    Expect(awiline::bottle::SerializeBottleState(BottleState::Creating) == "creating\n",
           "Creating has canonical persistent value", failures);
    Expect(awiline::bottle::SerializeBottleState(BottleState::Ready) == "ready\n",
           "Ready has canonical persistent value", failures);
    Expect(awiline::bottle::SerializeBottleState(BottleState::Broken) == "broken\n",
           "Broken has canonical persistent value", failures);

    for (const BottleState state : {BottleState::Creating, BottleState::Ready, BottleState::Broken}) {
        const auto parsed = awiline::bottle::ParseBottleState(awiline::bottle::SerializeBottleState(state));
        Expect(parsed.ok() && parsed.value() == state, "BottleState round-trips", failures);
    }

    const std::vector<std::string> corrupt_values{
        "",
        "unknown\n",
        "ready",
        "ready\n\n",
        std::string{"rea\0dy\n", 7},
    };
    for (const std::string& corrupt : corrupt_values) {
        const auto parsed = awiline::bottle::ParseBottleState(corrupt);
        Expect(!parsed.ok(), "corrupt bottle state is rejected", failures);
        if (!parsed.ok()) {
            Expect(parsed.status().code() == awiline::core::ErrorCode::InvalidData,
                   "corrupt bottle state uses InvalidData", failures);
        }
    }

    Expect(awiline::bottle::ValidateBottleStateTransition(std::nullopt, BottleState::Creating).ok(),
           "ABSENT to Creating is allowed", failures);
    Expect(awiline::bottle::ValidateBottleStateTransition(BottleState::Creating, BottleState::Ready).ok(),
           "Creating to Ready is allowed", failures);
    Expect(awiline::bottle::ValidateBottleStateTransition(BottleState::Creating, BottleState::Broken).ok(),
           "Creating to Broken is allowed", failures);
    Expect(awiline::bottle::ValidateBottleStateTransition(BottleState::Ready, BottleState::Ready).ok(),
           "same-state transition is idempotent", failures);

    Expect(!awiline::bottle::ValidateBottleStateTransition(std::nullopt, BottleState::Ready).ok(),
           "ABSENT to Ready is rejected", failures);
    Expect(!awiline::bottle::ValidateBottleStateTransition(BottleState::Ready, BottleState::Broken).ok(),
           "Ready to Broken is rejected", failures);
    Expect(!awiline::bottle::ValidateBottleStateTransition(BottleState::Broken, BottleState::Creating).ok(),
           "Broken to Creating is rejected", failures);
}
