#include "core/status.h"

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

void RunStatusTests(std::vector<std::string>& failures)
{
    const awiline::core::Status ok = awiline::core::Status::Ok();
    Expect(ok.ok(), "Status::Ok reports success", failures);
    Expect(ok.code() == awiline::core::ErrorCode::Ok, "Status::Ok retains ErrorCode::Ok", failures);
    Expect(ok.message().empty(), "Status::Ok has an empty message", failures);

    const awiline::core::Status error{
        awiline::core::ErrorCode::InvalidArgument,
        "unknown command",
    };
    Expect(!error.ok(), "error status reports failure", failures);
    Expect(error.code() == awiline::core::ErrorCode::InvalidArgument,
           "error status retains ErrorCode", failures);
    Expect(error.message() == "unknown command", "error status retains message", failures);
}
