#include "runtime/runtime_catalog.h"

#include <filesystem>
#include <string>
#include <vector>

namespace {

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

awiline::bottle::RuntimeId RequireRuntimeId(
    const std::string& value,
    std::vector<std::string>& failures)
{
    const auto parsed = awiline::bottle::RuntimeId::Parse(value);
    if (!parsed.ok()) {
        failures.push_back("test runtime id must be valid: " + value);
        return awiline::bottle::RuntimeId::Parse("fallback").value();
    }
    return parsed.value();
}

}  // namespace

void RunRuntimeCatalogTests(std::vector<std::string>& failures)
{
    using awiline::runtime::RuntimeCatalog;
    using awiline::runtime::RuntimeDescriptor;

    const RuntimeDescriptor fake_descriptor{
        RequireRuntimeId("future-arm-runtime", failures),
        "/tmp/awiline fake runtime/wine",
        "arm64",
        "arm64",
        true,
        true,
        "native",
    };
    const RuntimeCatalog injected{{fake_descriptor}};

    const auto found = injected.Find(fake_descriptor.id);
    Expect(found.ok(), "runtime catalog finds injected descriptor", failures);
    if (found.ok()) {
        Expect(found.value() == fake_descriptor, "runtime catalog retains every descriptor field", failures);
    }

    const auto missing = injected.Find(RequireRuntimeId("missing-runtime", failures));
    Expect(!missing.ok(), "runtime catalog rejects unknown runtime", failures);
    if (!missing.ok()) {
        Expect(
            missing.status().code() == awiline::core::ErrorCode::RuntimeUnavailable,
            "unknown runtime reports RuntimeUnavailable",
            failures);
    }

    const std::filesystem::path repository_root{"/tmp/awiline-runtime-catalog-test"};
    const RuntimeCatalog development =
        RuntimeCatalog::Development(awiline::core::Paths{repository_root});
    const auto production =
        development.Find(RequireRuntimeId("wine-11.0-rosetta", failures));
    Expect(production.ok(), "development catalog exposes production runtime", failures);
    if (production.ok()) {
        Expect(
            production.value().wineExecutable
                == repository_root / ".awiline-dev/build/wine-11.0-rosetta/wine",
            "production runtime path derives from Paths",
            failures);
        Expect(production.value().hostArchitecture == "arm64", "host architecture is arm64", failures);
        Expect(
            production.value().wineHostArchitecture == "x86_64",
            "Wine host architecture is x86_64",
            failures);
        Expect(production.value().guestX64Supported, "production runtime supports x64 guests", failures);
        Expect(production.value().guestX86Supported, "production runtime supports x86 guests", failures);
        Expect(production.value().cpuTranslation == "Rosetta", "production runtime records Rosetta", failures);
    }

    const auto legacy =
        development.Find(RequireRuntimeId("wine-11.0-rosetta-baseline", failures));
    Expect(legacy.ok(), "development catalog retains legacy upstream runtime", failures);
    if (legacy.ok()) {
        Expect(
            legacy.value().wineExecutable
                == repository_root / ".awiline-dev/build/wine-11.0-minimal/wine",
            "legacy runtime retains upstream baseline path",
            failures);
    }

    const auto trackmania =
        development.Find(RequireRuntimeId("wine-11.0-freetype", failures));
    Expect(trackmania.ok(), "development catalog exposes isolated TrackMania runtime", failures);
    if (trackmania.ok()) {
        Expect(
            trackmania.value().wineExecutable
                == repository_root / ".awiline-dev/build/wine-11.0-freetype/wine",
            "TrackMania runtime uses its isolated Wine build",
            failures);
    }

    const auto vulkan = development.Find(RequireRuntimeId("wine-11.0-ft-vulkan", failures));
    Expect(vulkan.ok(), "development catalog exposes Vulkan-capable graphics retry runtime", failures);
    if (vulkan.ok()) {
        Expect(vulkan.value().wineExecutable
                   == repository_root / ".awiline-dev/build/wine-11.0-ft-vulkan/wine",
               "graphics retry runtime uses its isolated Wine build", failures);
        Expect(vulkan.value().guestX64Supported && vulkan.value().guestX86Supported,
               "graphics retry runtime supports both guest architectures", failures);
    }
}
