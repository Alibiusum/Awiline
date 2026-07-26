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
    const auto current =
        development.Find(RequireRuntimeId("wine-11.0-rosetta-baseline", failures));
    Expect(current.ok(), "development catalog exposes current runtime", failures);
    if (current.ok()) {
        Expect(
            current.value().wineExecutable
                == repository_root / ".awiline-dev/build/wine-11.0-minimal/wine",
            "development runtime path derives from Paths",
            failures);
        Expect(current.value().hostArchitecture == "arm64", "host architecture is arm64", failures);
        Expect(
            current.value().wineHostArchitecture == "x86_64",
            "Wine host architecture is x86_64",
            failures);
        Expect(current.value().guestX64Supported, "current runtime supports x64 guests", failures);
        Expect(current.value().guestX86Supported, "current runtime supports x86 guests", failures);
        Expect(current.value().cpuTranslation == "Rosetta", "current runtime records Rosetta", failures);
    }
}
