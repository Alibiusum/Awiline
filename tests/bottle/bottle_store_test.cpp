#include "bottle/bottle_store.h"

#include "core/paths.h"

#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <vector>

namespace {

using awiline::bottle::BootstrapAddonPolicy;
using awiline::bottle::BottleId;
using awiline::bottle::BottleMetadata;
using awiline::bottle::BottleState;
using awiline::bottle::BottleStore;
using awiline::bottle::PrefixMode;
using awiline::bottle::RuntimeId;

void Expect(bool condition, const std::string& description, std::vector<std::string>& failures)
{
    if (!condition) {
        failures.push_back(description);
    }
}

class TemporaryRepository {
public:
    explicit TemporaryRepository(std::string_view label)
        : path_(std::filesystem::temp_directory_path()
                / ("awiline-bottle-store-" + std::string{label} + '-' + std::to_string(getpid())))
    {
        std::error_code error;
        std::filesystem::remove_all(path_, error);
        std::filesystem::create_directories(path_);
    }

    ~TemporaryRepository()
    {
        std::error_code error;
        std::filesystem::remove_all(path_, error);
    }

    [[nodiscard]] const std::filesystem::path& Path() const noexcept
    {
        return path_;
    }

private:
    std::filesystem::path path_;
};

BottleMetadata Metadata(std::string_view id)
{
    return BottleMetadata{
        BottleId::Parse(id).value(),
        RuntimeId::Parse("wine-11.0-rosetta-baseline").value(),
        PrefixMode::Wow64,
        BootstrapAddonPolicy::DisabledDuringBootstrap,
    };
}

std::string ReadFile(const std::filesystem::path& path)
{
    std::ifstream input(path, std::ios::binary);
    return std::string{std::istreambuf_iterator<char>{input}, std::istreambuf_iterator<char>{}};
}

void WriteFile(const std::filesystem::path& path, std::string_view content)
{
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    output.write(content.data(), static_cast<std::streamsize>(content.size()));
}

void TestCreateLoadAndTransition(std::vector<std::string>& failures)
{
    TemporaryRepository repository{"create"};
    const awiline::core::Paths paths{repository.Path()};
    BottleStore store{paths};
    const BottleMetadata metadata = Metadata("game-test");

    const auto created = store.CreateSkeleton(metadata);
    Expect(created.ok(), "BottleStore creates a bottle skeleton", failures);
    const std::filesystem::path root = paths.BottlesRoot() / "game-test";
    Expect(std::filesystem::is_directory(root), "created bottle has final root", failures);
    Expect(std::filesystem::is_directory(root / "prefix"), "created bottle has prefix directory", failures);
    Expect(ReadFile(root / "metadata.conf") == awiline::bottle::SerializeBottleMetadata(metadata),
           "created bottle has canonical metadata", failures);
    Expect(ReadFile(root / "state") == "creating\n", "created bottle starts Creating", failures);

    for (const auto& entry : std::filesystem::directory_iterator(paths.BottlesRoot())) {
        Expect(!entry.path().filename().string().starts_with(".creating-"),
               "successful create leaves no staging directory", failures);
    }

    const auto loaded = store.Load(metadata.id);
    Expect(loaded.ok(),
           "created bottle loads"
               + (loaded.ok() ? std::string{} : ": " + loaded.status().message()),
           failures);
    if (loaded.ok()) {
        Expect(loaded.value().metadata.id == metadata.id, "loaded bottle retains id", failures);
        Expect(loaded.value().metadata.runtimeId == metadata.runtimeId,
               "loaded bottle retains runtime id", failures);
        Expect(loaded.value().state == BottleState::Creating, "loaded bottle retains Creating state", failures);
        Expect(loaded.value().root == root, "loaded bottle reports final root", failures);
        Expect(loaded.value().prefix == root / "prefix", "loaded bottle reports prefix path", failures);
    }

    const awiline::core::Status ready = store.TransitionState(metadata.id, BottleState::Ready);
    Expect(ready.ok(), "BottleStore transitions Creating to Ready: " + ready.message(), failures);
    Expect(ReadFile(root / "state") == "ready\n", "state replacement persists Ready", failures);
    Expect(store.TransitionState(metadata.id, BottleState::Ready).ok(),
           "same Ready transition is idempotent", failures);
    Expect(!store.TransitionState(metadata.id, BottleState::Broken).ok(),
           "Ready to Broken transition is rejected", failures);

    for (const auto& entry : std::filesystem::directory_iterator(root)) {
        Expect(!entry.path().filename().string().starts_with(".state-"),
               "state replacement leaves no temporary file", failures);
    }

    const auto duplicate = store.CreateSkeleton(metadata);
    Expect(!duplicate.ok(), "duplicate bottle creation is rejected", failures);
    if (!duplicate.ok()) {
        Expect(duplicate.status().code() == awiline::core::ErrorCode::AlreadyExists,
               "duplicate bottle uses AlreadyExists", failures);
    }
}

void TestDeterministicListAndMissing(std::vector<std::string>& failures)
{
    TemporaryRepository repository{"list"};
    BottleStore store{awiline::core::Paths{repository.Path()}};
    Expect(store.CreateSkeleton(Metadata("zeta")).ok(), "creates zeta bottle", failures);
    Expect(store.CreateSkeleton(Metadata("Alpha")).ok(), "creates Alpha bottle", failures);

    const auto listed = store.List();
    Expect(listed.ok(),
           "BottleStore lists bottles"
               + (listed.ok() ? std::string{} : ": " + listed.status().message()),
           failures);
    if (listed.ok()) {
        Expect(listed.value().size() == 2, "BottleStore lists exactly two bottles", failures);
        if (listed.value().size() == 2) {
            Expect(listed.value()[0].metadata.id.Value() == "Alpha", "bottle list is lexically sorted first", failures);
            Expect(listed.value()[1].metadata.id.Value() == "zeta", "bottle list is lexically sorted second", failures);
        }
    }

    const BottleId missing = BottleId::Parse("missing").value();
    const auto missing_result = store.Load(missing);
    Expect(!missing_result.ok(), "missing bottle load fails", failures);
    if (!missing_result.ok()) {
        Expect(missing_result.status().code() == awiline::core::ErrorCode::BottleNotFound,
               "missing bottle uses BottleNotFound", failures);
    }
}

void TestCorruptionAndSymlinksRejected(std::vector<std::string>& failures)
{
    TemporaryRepository repository{"corrupt"};
    const awiline::core::Paths paths{repository.Path()};
    BottleStore store{paths};
    const BottleMetadata metadata = Metadata("corrupt");
    Expect(store.CreateSkeleton(metadata).ok(), "creates bottle for corruption test", failures);
    WriteFile(paths.BottlesRoot() / "corrupt" / "metadata.conf", "schema_version=99\n");

    const auto corrupt = store.Load(metadata.id);
    Expect(!corrupt.ok(),
           "corrupt persisted metadata is rejected"
               + (corrupt.ok() ? std::string{} : ": " + corrupt.status().message()),
           failures);
    if (!corrupt.ok()) {
        Expect(corrupt.status().code() == awiline::core::ErrorCode::InvalidData,
               "corrupt persisted metadata uses InvalidData", failures);
    }

    const std::filesystem::path target = repository.Path() / "symlink-target";
    std::filesystem::create_directories(target);
    const std::filesystem::path symlink_root = paths.BottlesRoot() / "linked";
    std::filesystem::create_directory_symlink(target, symlink_root);
    const BottleId linked = BottleId::Parse("linked").value();
    const auto linked_result = store.Load(linked);
    Expect(!linked_result.ok(), "symlink bottle root is rejected", failures);
    if (!linked_result.ok()) {
        Expect(linked_result.status().code() == awiline::core::ErrorCode::InvalidData,
               "symlink bottle root uses InvalidData", failures);
    }
    const auto listed = store.List();
    Expect(!listed.ok(), "list rejects a symlink bottle root", failures);
}

}  // namespace

void RunBottleStoreTests(std::vector<std::string>& failures)
{
    TestCreateLoadAndTransition(failures);
    TestDeterministicListAndMissing(failures);
    TestCorruptionAndSymlinksRejected(failures);
}
