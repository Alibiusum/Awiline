#include "bottle/bottle_metadata.h"

#include <string>
#include <vector>

namespace {

using awiline::bottle::BootstrapAddonPolicy;
using awiline::bottle::BottleId;
using awiline::bottle::BottleMetadata;
using awiline::bottle::PrefixMode;
using awiline::bottle::RuntimeId;

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

BottleMetadata ExampleMetadata()
{
    return BottleMetadata{
        BottleId::Parse("game-test").value(),
        RuntimeId::Parse("wine-11.0-rosetta-baseline").value(),
        PrefixMode::Wow64,
        BootstrapAddonPolicy::DisabledDuringBootstrap,
    };
}

void TestCanonicalSerialization(std::vector<std::string>& failures)
{
    const std::string expected =
        "schema_version=1\n"
        "id=game-test\n"
        "runtime_id=wine-11.0-rosetta-baseline\n"
        "prefix_mode=wow64\n"
        "bootstrap_addons=disabled_during_bootstrap\n";

    Expect(awiline::bottle::SerializeBottleMetadata(ExampleMetadata()) == expected,
           "metadata serialization is canonical and newline-terminated", failures);

    const auto parsed = awiline::bottle::ParseBottleMetadata(expected);
    Expect(parsed.ok(), "canonical metadata parses", failures);
    if (parsed.ok()) {
        Expect(parsed.value().id.Value() == "game-test", "parsed metadata retains id", failures);
        Expect(parsed.value().runtimeId.Value() == "wine-11.0-rosetta-baseline",
               "parsed metadata retains opaque runtime id", failures);
        Expect(parsed.value().prefixMode == PrefixMode::Wow64, "parsed metadata retains wow64 mode", failures);
        Expect(parsed.value().bootstrapAddonPolicy == BootstrapAddonPolicy::DisabledDuringBootstrap,
               "parsed metadata retains bootstrap policy", failures);
    }
}

void TestDefaultBootstrapPolicy(std::vector<std::string>& failures)
{
    BottleMetadata metadata = ExampleMetadata();
    metadata.bootstrapAddonPolicy = BootstrapAddonPolicy::Default;
    const std::string serialized = awiline::bottle::SerializeBottleMetadata(metadata);
    Expect(serialized.ends_with("bootstrap_addons=default\n"),
           "default bootstrap policy has canonical value", failures);
    const auto parsed = awiline::bottle::ParseBottleMetadata(serialized);
    Expect(parsed.ok() && parsed.value().bootstrapAddonPolicy == BootstrapAddonPolicy::Default,
           "default bootstrap policy round-trips", failures);
}

void TestCorruptMetadataRejected(std::vector<std::string>& failures)
{
    const std::vector<std::string> corrupt{
        "",
        "schema_version=2\nid=game-test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n",
        "schema_version=1\nid=game-test\nid=duplicate\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n",
        "schema_version=1\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n",
        "schema_version=1\nid=game-test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\nunknown=value\n",
        "schema_version=1\nid=game-test\nruntime_id=runtime\nprefix_mode=win64\nbootstrap_addons=default\n",
        "schema_version=1\nid=game-test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=disabled\n",
        "id=game-test\nschema_version=1\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n",
        "schema_version=1\nid=game-test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default",
        "schema_version=1\nid=game-test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n\n",
        std::string{"schema_version=1\nid=game\0test\nruntime_id=runtime\nprefix_mode=wow64\nbootstrap_addons=default\n", 91},
    };

    for (const std::string& text : corrupt) {
        const auto parsed = awiline::bottle::ParseBottleMetadata(text);
        Expect(!parsed.ok(), "corrupt metadata is rejected", failures);
        if (!parsed.ok()) {
            Expect(parsed.status().code() == awiline::core::ErrorCode::InvalidData,
                   "corrupt metadata uses InvalidData", failures);
        }
    }
}

}  // namespace

void RunBottleMetadataTests(std::vector<std::string>& failures)
{
    TestCanonicalSerialization(failures);
    TestDefaultBootstrapPolicy(failures);
    TestCorruptMetadataRejected(failures);
}
