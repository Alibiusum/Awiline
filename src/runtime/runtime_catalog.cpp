#include "runtime/runtime_catalog.h"

#include <utility>

namespace awiline::runtime {
namespace {

bottle::RuntimeId LegacyRuntimeId()
{
    return bottle::RuntimeId::Parse("wine-11.0-rosetta-baseline").value();
}

bottle::RuntimeId TrackManiaRuntimeId()
{
    return bottle::RuntimeId::Parse("wine-11.0-freetype").value();
}

bottle::RuntimeId VulkanRuntimeId()
{
    return bottle::RuntimeId::Parse("wine-11.0-ft-vulkan").value();
}

}  // namespace

RuntimeCatalog::RuntimeCatalog(std::vector<RuntimeDescriptor> descriptors)
    : descriptors_(std::move(descriptors))
{
}

const bottle::RuntimeId& RuntimeCatalog::DefaultRuntimeId()
{
    static const bottle::RuntimeId id = bottle::RuntimeId::Parse("wine-11.0-rosetta").value();
    return id;
}

RuntimeCatalog RuntimeCatalog::Development(const core::Paths& paths)
{
    if (paths.IsStandalone()) {
        return RuntimeCatalog{{RuntimeDescriptor{DefaultRuntimeId(), paths.WineExecutable(), "arm64", "x86_64", true, true, "Rosetta"}}};
    }
    return RuntimeCatalog{{
        RuntimeDescriptor{
            DefaultRuntimeId(),
            paths.WineExecutable(),
            "arm64",
            "x86_64",
            true,
            true,
            "Rosetta",
        },
        RuntimeDescriptor{
            LegacyRuntimeId(),
            paths.LegacyWineExecutable(),
            "arm64",
            "x86_64",
            true,
            true,
            "Rosetta",
        },
        RuntimeDescriptor{
            TrackManiaRuntimeId(),
            paths.TrackManiaWineExecutable(),
            "arm64",
            "x86_64",
            true,
            true,
            "Rosetta",
        },
        RuntimeDescriptor{
            VulkanRuntimeId(),
            paths.VulkanWineExecutable(),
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
