#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <tlhelp32.h>
#include <filesystem>
#include <optional>
#include <string_view>

namespace {
std::optional<bool> launcherOrGameRunning() {
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) return std::nullopt;
    PROCESSENTRY32W entry{sizeof(entry)};
    bool found = false;
    for (BOOL more = Process32FirstW(snapshot, &entry); more; more = Process32NextW(snapshot, &entry)) {
        if (_wcsicmp(entry.szExeFile, L"StarCitizen.exe") == 0 ||
            _wcsicmp(entry.szExeFile, L"RSI Launcher.exe") == 0 ||
            _wcsicmp(entry.szExeFile, L"RSILauncher.exe") == 0) {
            found = true;
            break;
        }
    }
    const auto error = GetLastError();
    CloseHandle(snapshot);
    if (found || error == ERROR_NO_MORE_FILES) return found;
    return std::nullopt;
}

int watchGame(wchar_t** args) {
    const std::filesystem::path python(args[5]), script(args[6]);
    if (!python.is_absolute() || !script.is_absolute()) return 1;
    wchar_t image[32768]{};
    const auto length = GetModuleFileNameW(nullptr, image, 32768);
    if (!length || length == 32768) return 1;

    // Use the same events as the installer and updater. The worker gets its own
    // stop event so the native monitor can stay resident after it exits.
    HANDLE stop = CreateEventW(nullptr, FALSE, FALSE, args[3]);
    HANDLE stopWorker = CreateEventW(nullptr, FALSE, FALSE, args[4]);
    HANDLE mutex = CreateMutexW(nullptr, FALSE, args[2]);
    const auto mutexError = GetLastError();
    HANDLE worker = nullptr;
    if (stop && stopWorker && mutex && mutexError != ERROR_ALREADY_EXISTS) {
        ULONGLONG absentSince = 0;
        do {
            if (worker && WaitForSingleObject(worker, 0) == WAIT_OBJECT_0) {
                CloseHandle(worker);
                worker = nullptr;
            }
            const auto active = launcherOrGameRunning();
            if (active == true) {
                absentSince = 0;
                if (!worker) {
                    ResetEvent(stopWorker);
                    std::wstring command = std::wstring(L"\"") + image + L"\" \"" +
                        python.wstring() + L"\" -B \"" + script.wstring() + L"\" --watch-active";
                    STARTUPINFOW startup{sizeof(startup)};
                    PROCESS_INFORMATION process{};
                    if (CreateProcessW(image, command.data(), nullptr, nullptr, FALSE,
                                       CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS,
                                       nullptr, nullptr, &startup, &process)) {
                        CloseHandle(process.hThread);
                        worker = process.hProcess;
                    }
                }
            } else if (active == false && worker) {
                const auto now = GetTickCount64();
                if (!absentSince) absentSince = now;
                if (now - absentSince >= 8000) SetEvent(stopWorker);
            }
        } while (WaitForSingleObject(stop, 2000) == WAIT_TIMEOUT);
        if (worker) {
            SetEvent(stopWorker);
            WaitForSingleObject(worker, 3000);
            CloseHandle(worker);
        }
    }
    if (mutex) CloseHandle(mutex);
    if (stopWorker) CloseHandle(stopWorker);
    if (stop) CloseHandle(stop);
    return mutex && stopWorker && stop ? 0 : 1;
}
}

// Run CPython in this process only for script helpers. The idle watcher stays native.
int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    int count = 0;
    auto args = CommandLineToArgvW(GetCommandLineW(), &count);
    if (!args) return 1;

    int result = 1;
    if (count == 7 && std::wstring_view(args[1]) == L"--watch-game") {
        result = watchGame(args);
    } else if (count >= 3) {
        const std::filesystem::path python(args[1]);
        if (python.is_absolute()) {
            const auto dll = python.parent_path() / L"python314.dll";
            auto runtime = LoadLibraryExW(dll.c_str(), nullptr,
                LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
            if (runtime) {
                using PythonMain = int (*)(int, wchar_t**);
                auto pythonMain = reinterpret_cast<PythonMain>(GetProcAddress(runtime, "Py_Main"));
                if (pythonMain) result = pythonMain(count - 1, args + 1);
            }
        }
    }
    LocalFree(args);
    return result;
}
