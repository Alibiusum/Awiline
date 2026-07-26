#pragma once

#include "bottle/bottle_metadata.h"
#include "bottle/bottle_state.h"
#include "core/paths.h"
#include "core/status_or.h"

#include <filesystem>
#include <vector>

namespace awiline::bottle {

struct BottleRecord {
    BottleMetadata metadata;
    BottleState state;
    std::filesystem::path root;
    std::filesystem::path prefix;
};

class BottleStore {
public:
    explicit BottleStore(core::Paths paths);

    [[nodiscard]] core::StatusOr<BottleRecord> CreateSkeleton(const BottleMetadata& metadata);
    [[nodiscard]] core::StatusOr<BottleRecord> Load(const BottleId& id) const;
    [[nodiscard]] core::StatusOr<std::vector<BottleRecord>> List() const;
    [[nodiscard]] core::Status TransitionState(const BottleId& id, BottleState next);

private:
    [[nodiscard]] core::Status EnsureBottlesRoot();
    [[nodiscard]] core::Status ValidateFinalRoot(
        const std::filesystem::path& root,
        bool missing_is_not_found) const;

    core::Paths paths_;
};

}  // namespace awiline::bottle
