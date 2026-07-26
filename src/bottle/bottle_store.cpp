#include "bottle/bottle_store.h"

#include <algorithm>
#include <atomic>
#include <fstream>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <utility>

namespace awiline::bottle {
namespace {

std::atomic<unsigned long long> unique_counter;

core::Status IoError(std::string message)
{
    return core::Status{core::ErrorCode::IoError, std::move(message)};
}

core::Status InvalidData(std::string message)
{
    return core::Status{core::ErrorCode::InvalidData, std::move(message)};
}

std::string UniqueSuffix()
{
    return std::to_string(getpid()) + '-' + std::to_string(unique_counter.fetch_add(1));
}

core::Status WriteNewFile(const std::filesystem::path& path, std::string_view content)
{
    std::ofstream output(path, std::ios::binary | std::ios::out);
    if (!output) {
        return IoError("failed to create '" + path.string() + "'");
    }
    output.write(content.data(), static_cast<std::streamsize>(content.size()));
    output.close();
    if (!output) {
        return IoError("failed to write and close '" + path.string() + "'");
    }
    return core::Status::Ok();
}

core::StatusOr<std::string> ReadRegularFile(const std::filesystem::path& path)
{
    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(path, error);
    if (error) {
        return IoError("failed to inspect '" + path.string() + "': " + error.message());
    }
    if (std::filesystem::is_symlink(status) || !std::filesystem::is_regular_file(status)) {
        return InvalidData("expected a regular persisted file at '" + path.string() + "'");
    }

    std::ifstream input(path, std::ios::binary);
    if (!input) {
        return IoError("failed to open '" + path.string() + "'");
    }
    std::string content{
        std::istreambuf_iterator<char>{input},
        std::istreambuf_iterator<char>{},
    };
    if (input.bad()) {
        return IoError("failed while reading '" + path.string() + "'");
    }
    return content;
}

void RemoveStaging(const std::filesystem::path& path)
{
    std::error_code ignored;
    std::filesystem::remove_all(path, ignored);
}

}  // namespace

BottleStore::BottleStore(core::Paths paths)
    : paths_(std::move(paths))
{
}

core::Status BottleStore::EnsureBottlesRoot()
{
    const std::filesystem::path root = paths_.BottlesRoot();
    std::error_code error;
    std::filesystem::file_status status = std::filesystem::symlink_status(root, error);
    if (error && error != std::errc::no_such_file_or_directory) {
        return IoError("failed to inspect bottle storage root: " + error.message());
    }
    if (!error && std::filesystem::exists(status)) {
        if (std::filesystem::is_symlink(status)) {
            return InvalidData("bottle storage root must not be a symlink");
        }
        if (!std::filesystem::is_directory(status)) {
            return IoError("bottle storage root is not a directory");
        }
        return core::Status::Ok();
    }

    error.clear();
    std::filesystem::create_directories(root, error);
    if (error) {
        return IoError("failed to create bottle storage root: " + error.message());
    }
    status = std::filesystem::symlink_status(root, error);
    if (error || std::filesystem::is_symlink(status) || !std::filesystem::is_directory(status)) {
        return InvalidData("created bottle storage root is not a real directory");
    }
    return core::Status::Ok();
}

core::Status BottleStore::ValidateFinalRoot(
    const std::filesystem::path& root,
    bool missing_is_not_found) const
{
    std::error_code error;
    const std::filesystem::file_status status = std::filesystem::symlink_status(root, error);
    if (error && error != std::errc::no_such_file_or_directory) {
        return IoError("failed to inspect bottle root '" + root.string() + "': " + error.message());
    }
    if (error || !std::filesystem::exists(status)) {
        return core::Status{
            missing_is_not_found ? core::ErrorCode::BottleNotFound : core::ErrorCode::NotFound,
            "bottle root does not exist: '" + root.string() + "'",
        };
    }
    if (std::filesystem::is_symlink(status)) {
        return InvalidData("bottle root must not be a symlink: '" + root.string() + "'");
    }
    if (!std::filesystem::is_directory(status)) {
        return InvalidData("bottle root is not a directory: '" + root.string() + "'");
    }
    return core::Status::Ok();
}

core::StatusOr<BottleRecord> BottleStore::CreateSkeleton(const BottleMetadata& metadata)
{
    const core::Status root_status = EnsureBottlesRoot();
    if (!root_status.ok()) {
        return root_status;
    }

    const std::filesystem::path final_root = paths_.BottlesRoot() / metadata.id.Value();
    std::error_code error;
    const std::filesystem::file_status final_status = std::filesystem::symlink_status(final_root, error);
    if (!error && std::filesystem::exists(final_status)) {
        if (std::filesystem::is_symlink(final_status)) {
            return InvalidData("existing bottle root must not be a symlink");
        }
        return core::Status{core::ErrorCode::AlreadyExists, "bottle already exists: '" + metadata.id.Value() + "'"};
    }
    if (error && error != std::errc::no_such_file_or_directory) {
        return IoError("failed to inspect final bottle root: " + error.message());
    }

    const std::filesystem::path staging =
        paths_.BottlesRoot() / (".creating-" + metadata.id.Value() + '-' + UniqueSuffix());
    std::filesystem::create_directory(staging, error);
    if (error) {
        return IoError("failed to create bottle staging directory: " + error.message());
    }

    const auto fail = [&staging](core::Status status) -> core::StatusOr<BottleRecord> {
        RemoveStaging(staging);
        return status;
    };

    std::filesystem::create_directory(staging / "prefix", error);
    if (error) {
        return fail(IoError("failed to create staged prefix directory: " + error.message()));
    }
    core::Status status = WriteNewFile(staging / "metadata.conf", SerializeBottleMetadata(metadata));
    if (!status.ok()) {
        return fail(status);
    }
    status = WriteNewFile(staging / "state", SerializeBottleState(BottleState::Creating));
    if (!status.ok()) {
        return fail(status);
    }

    std::filesystem::rename(staging, final_root, error);
    if (error) {
        return fail(IoError("failed to publish bottle skeleton: " + error.message()));
    }
    return BottleRecord{
        metadata,
        BottleState::Creating,
        final_root,
        final_root / "prefix",
    };
}

core::StatusOr<BottleRecord> BottleStore::Load(const BottleId& id) const
{
    const std::filesystem::path root = paths_.BottlesRoot() / id.Value();
    const core::Status root_status = ValidateFinalRoot(root, true);
    if (!root_status.ok()) {
        return root_status;
    }

    const auto metadata_text = ReadRegularFile(root / "metadata.conf");
    if (!metadata_text.ok()) {
        return metadata_text.status();
    }
    const auto metadata = ParseBottleMetadata(metadata_text.value());
    if (!metadata.ok()) {
        return metadata.status();
    }
    if (!(metadata.value().id == id)) {
        return InvalidData("persisted bottle id does not match its directory");
    }

    const auto state_text = ReadRegularFile(root / "state");
    if (!state_text.ok()) {
        return state_text.status();
    }
    const auto state = ParseBottleState(state_text.value());
    if (!state.ok()) {
        return state.status();
    }

    std::error_code error;
    const std::filesystem::file_status prefix_status =
        std::filesystem::symlink_status(root / "prefix", error);
    if (error || std::filesystem::is_symlink(prefix_status)
        || !std::filesystem::is_directory(prefix_status)) {
        return InvalidData("bottle prefix must be a real directory");
    }

    return BottleRecord{
        metadata.value(),
        state.value(),
        root,
        root / "prefix",
    };
}

core::StatusOr<std::vector<BottleRecord>> BottleStore::List() const
{
    const std::filesystem::path storage_root = paths_.BottlesRoot();
    std::error_code error;
    const std::filesystem::file_status storage_status =
        std::filesystem::symlink_status(storage_root, error);
    if (error == std::errc::no_such_file_or_directory || !std::filesystem::exists(storage_status)) {
        return std::vector<BottleRecord>{};
    }
    if (error) {
        return IoError("failed to inspect bottle storage root: " + error.message());
    }
    if (std::filesystem::is_symlink(storage_status) || !std::filesystem::is_directory(storage_status)) {
        return InvalidData("bottle storage root must be a real directory");
    }

    std::vector<BottleRecord> bottles;
    std::filesystem::directory_iterator iterator{storage_root, error};
    const std::filesystem::directory_iterator end;
    while (!error && iterator != end) {
        const std::filesystem::path entry = iterator->path();
        const std::string name = entry.filename().string();
        ++iterator;
        if (name.starts_with(".creating-")) {
            continue;
        }
        const auto id = BottleId::Parse(name);
        if (!id.ok()) {
            return InvalidData("bottle storage contains an invalid entry name: '" + name + "'");
        }
        const auto loaded = Load(id.value());
        if (!loaded.ok()) {
            return loaded.status();
        }
        bottles.push_back(loaded.value());
    }
    if (error) {
        return IoError("failed while listing bottle storage: " + error.message());
    }

    std::sort(
        bottles.begin(),
        bottles.end(),
        [](const BottleRecord& left, const BottleRecord& right) {
            return left.metadata.id.Value() < right.metadata.id.Value();
        });
    return bottles;
}

core::Status BottleStore::TransitionState(const BottleId& id, BottleState next)
{
    const auto loaded = Load(id);
    if (!loaded.ok()) {
        return loaded.status();
    }
    const core::Status transition = ValidateBottleStateTransition(loaded.value().state, next);
    if (!transition.ok()) {
        return transition;
    }
    if (loaded.value().state == next) {
        return core::Status::Ok();
    }

    const std::filesystem::path temporary =
        loaded.value().root / (".state-" + UniqueSuffix() + ".tmp");
    core::Status write_status = WriteNewFile(temporary, SerializeBottleState(next));
    if (!write_status.ok()) {
        return write_status;
    }

    std::error_code error;
    std::filesystem::rename(temporary, loaded.value().root / "state", error);
    if (error) {
        const std::string rename_error = error.message();
        std::error_code cleanup_error;
        std::filesystem::remove(temporary, cleanup_error);
        return IoError("failed to atomically replace bottle state: " + rename_error);
    }
    return core::Status::Ok();
}

}  // namespace awiline::bottle
