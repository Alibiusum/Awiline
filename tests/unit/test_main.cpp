#include <iostream>
#include <string>
#include <vector>

void RunStatusTests(std::vector<std::string>& failures);
void RunStandalonePathsTests(std::vector<std::string>& failures);
void RunPathsTests(std::vector<std::string>& failures);
void RunEnvironmentTests(std::vector<std::string>& failures);
void RunBottleIdTests(std::vector<std::string>& failures);
void RunRuntimeIdTests(std::vector<std::string>& failures);
void RunBottleMetadataTests(std::vector<std::string>& failures);
void RunBottleStateTests(std::vector<std::string>& failures);
void RunBottleStoreTests(std::vector<std::string>& failures);
void RunBottleManagerTests(std::vector<std::string>& failures);
void RunRuntimeCatalogTests(std::vector<std::string>& failures);
void RunRuntimeControllerTests(std::vector<std::string>& failures);
void RunProcessRunnerTests(std::vector<std::string>& failures);
void RunCliTests(std::vector<std::string>& failures);

int main()
{
    std::vector<std::string> failures;
    RunStatusTests(failures);
    RunPathsTests(failures);
    RunStandalonePathsTests(failures);
    RunEnvironmentTests(failures);
    RunBottleIdTests(failures);
    RunRuntimeIdTests(failures);
    RunBottleMetadataTests(failures);
    RunBottleStateTests(failures);
    RunBottleStoreTests(failures);
    RunBottleManagerTests(failures);
    RunRuntimeCatalogTests(failures);
    RunRuntimeControllerTests(failures);
    RunProcessRunnerTests(failures);
    RunCliTests(failures);

    if (failures.empty()) {
        std::cout << "All unit tests passed.\n";
        return 0;
    }

    for (const std::string& failure : failures) {
        std::cerr << "FAIL: " << failure << '\n';
    }
    return 1;
}
