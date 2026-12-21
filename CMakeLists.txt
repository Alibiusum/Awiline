cmake_minimum_required(VERSION 3.20)

project(Awiline VERSION 0.0.3 LANGUAGES CXX)

include(CTest)
option(AWILINE_STANDALONE "Require bundled runtime resources; disable developer fallback" OFF)

add_library(awiline_core STATIC
    src/core/status.cpp
    src/core/paths.cpp
    src/core/environment.cpp
    src/bottle/bottle_id.cpp
    src/bottle/runtime_id.cpp
    src/bottle/bottle_metadata.cpp
    src/bottle/bottle_state.cpp
    src/bottle/bottle_store.cpp
    src/bottle/bottle_manager.cpp
    src/launcher/launch_plan.cpp
    src/runtime/runtime_descriptor.cpp
    src/runtime/runtime_catalog.cpp
    src/runtime/runtime_controller.cpp
    src/process/process_runner.cpp
    src/cli/cli.cpp
)
target_include_directories(awiline_core PUBLIC src)
target_compile_features(awiline_core PUBLIC cxx_std_20)
if(AWILINE_STANDALONE)
    target_compile_definitions(awiline_core PUBLIC AWILINE_STANDALONE=1)
else()
    target_compile_definitions(awiline_core PRIVATE AWILINE_DEVELOPMENT_ROOT="${CMAKE_CURRENT_SOURCE_DIR}")
endif()

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(awiline_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(awiline src/main.cpp)
target_link_libraries(awiline PRIVATE awiline_core)
target_compile_features(awiline PRIVATE cxx_std_20)

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(awiline PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_executable(awiline_unit_tests
    tests/unit/test_main.cpp
    tests/unit/status_test.cpp
    tests/unit/paths_test.cpp
    tests/unit/environment_test.cpp
    tests/bottle/bottle_id_test.cpp
    tests/bottle/runtime_id_test.cpp
    tests/bottle/bottle_metadata_test.cpp
    tests/bottle/bottle_state_test.cpp
    tests/bottle/bottle_store_test.cpp
    tests/bottle/bottle_manager_test.cpp
    tests/runtime/runtime_catalog_test.cpp
    tests/runtime/runtime_controller_test.cpp
    tests/process/process_runner_test.cpp
    tests/cli/cli_test.cpp
)
target_link_libraries(awiline_unit_tests PRIVATE awiline_core)
target_compile_features(awiline_unit_tests PRIVATE cxx_std_20)
target_include_directories(awiline_unit_tests PRIVATE tests)

add_executable(awiline_process_probe tests/process/process_probe.cpp)
target_compile_features(awiline_process_probe PRIVATE cxx_std_20)

target_compile_definitions(awiline_unit_tests PRIVATE
    AWILINE_PROCESS_PROBE_PATH="$<TARGET_FILE:awiline_process_probe>"
)
add_dependencies(awiline_unit_tests awiline_process_probe)

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(awiline_unit_tests PRIVATE -Wall -Wextra -Wpedantic)
    target_compile_options(awiline_process_probe PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_test(NAME awiline_unit_tests COMMAND awiline_unit_tests)
