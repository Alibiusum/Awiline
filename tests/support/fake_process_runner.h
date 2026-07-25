#pragma once

#include "process/process_runner.h"

#include <utility>
#include <vector>

namespace awiline::test {

class FakeProcessRunner final : public process::IProcessRunner {
public:
    core::StatusOr<process::ProcessResult> Run(const process::ProcessSpec& spec) override
    {
        calls_.push_back(spec);
        return next_result_;
    }

    void SetResult(process::ProcessResult result)
    {
        next_result_ = core::StatusOr<process::ProcessResult>{std::move(result)};
    }

    void SetError(core::Status status)
    {
        next_result_ = core::StatusOr<process::ProcessResult>{std::move(status)};
    }

    [[nodiscard]] const std::vector<process::ProcessSpec>& Calls() const noexcept
    {
        return calls_;
    }

private:
    std::vector<process::ProcessSpec> calls_;
    core::StatusOr<process::ProcessResult> next_result_{
        process::ProcessResult{process::ProcessTerminationKind::Exited, 0, 0},
    };
};

}  // namespace awiline::test
