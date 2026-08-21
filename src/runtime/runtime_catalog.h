#pragma once

#include "core/paths.h"
#include "core/status_or.h"
#include "runtime/runtime_descriptor.h"

#include <vector>

namespace awiline::runtime {

class RuntimeCatalog {
public:
    explicit RuntimeCatalog(std::vector<RuntimeDescriptor> descriptors);

    [[nodiscard]] static const bottle::RuntimeId& DefaultRuntimeId();
    [[nodiscard]] static RuntimeCatalog Development(const core::Paths& paths);
    [[nodiscard]] core::StatusOr<RuntimeDescriptor> Find(const bottle::RuntimeId& id) const;

private:
    std::vector<RuntimeDescriptor> descriptors_;
};

}  // namespace awiline::runtime
