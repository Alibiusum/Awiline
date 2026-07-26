#include "runtime/runtime_catalog.h"

#include <utility>

namespace awiline::runtime {
namespace {

bottle::RuntimeId CurrentRuntimeId()
{
    return bottle::RuntimeId::Parse("wine-11.0-rosetta-baseline").value();
}

}  // namespace

RuntimeCatalog::RuntimeCatalog(std::vector<RuntimeDescriptor> descriptors)
    : descriptors_(std::move(descriptors))
{
}

RuntimeCatalog RuntimeCatalog::Development(const core::Paths& paths)
{
    return RuntimeCatalog{{
        RuntimeDescriptor{
            CurrentRuntimeId(),
            paths.WineExecutable(),
            "arm64",
            "x86_64",
            true,
            true,
            "Rosetta",
        },
    }};
}

core::StatusOr<RuntimeDescriptor> RuntimeCatalog::Find(const bottle::RuntimeId& id) const
{
    for (const RuntimeDescriptor& descriptor : descriptors_) {
        if (descriptor.id == id) {
            return descriptor;
        }
    }
    return core::Status{
        core::ErrorCode::RuntimeUnavailable,
        "runtime is not available: '" + id.Value() + "'",
    };
}

}  // namespace awiline::runtime
