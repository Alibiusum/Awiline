#include <iostream>
#include <string>
#include <vector>

void RunStatusTests(std::vector<std::string>& failures);
void RunPathsTests(std::vector<std::string>& failures);
void RunEnvironmentTests(std::vector<std::string>& failures);
void RunProcessRunnerTests(std::vector<std::string>& failures);

int main()
{
    std::vector<std::string> failures;
    RunStatusTests(failures);
    RunPathsTests(failures);
    RunEnvironmentTests(failures);
    RunProcessRunnerTests(failures);

    if (failures.empty()) {
        std::cout << "All unit tests passed.\n";
        return 0;
    }

    for (const std::string& failure : failures) {
        std::cerr << "FAIL: " << failure << '\n';
    }
    return 1;
}
