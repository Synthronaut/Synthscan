#pragma once
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <tlhelp32.h>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>

namespace SynthPythonHost {

inline std::wstring quoteArg(const std::wstring& value) {
    std::wstring out = L"\"";
    size_t slashes = 0;
    for (wchar_t ch : value) {
        if (ch == L'\\') {
            ++slashes;
            continue;
        }
        if (ch == L'"') {
            out.append(slashes * 2 + 1, L'\\');
            out += ch;
        } else {
            out.append(slashes, L'\\');
            out += ch;
        }
        slashes = 0;
    }
    out.append(slashes * 2, L'\\');
    return out + L'"';
}

inline int runEmbeddedPython(int argc, wchar_t** argv) {
    if (argc < 1 || !argv || !argv[0]) return 1;
    const std::filesystem::path python(argv[0]);
    if (!python.is_absolute()) return 1;
    const auto dll = python.parent_path() / L"python314.dll";
    HMODULE runtime = LoadLibraryExW(
        dll.c_str(), nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (!runtime) return 1;
    using PythonMain = int (*)(int, wchar_t**);
    auto pythonMain = reinterpret_cast<PythonMain>(GetProcAddress(runtime, "Py_Main"));
    if (!pythonMain) return 1;
    return pythonMain(argc, argv);
}

inline std::optional<std::wstring> readJsonStringField(const std::filesystem::path& path, std::string_view key) {
    HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                              nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return std::nullopt;
    char buf[16384]{};
    DWORD got = 0;
    const BOOL ok = ReadFile(file, buf, sizeof(buf) - 1, &got, nullptr);
    CloseHandle(file);
    if (!ok || got == 0) return std::nullopt;
    std::string text(buf, got);
    const std::string needle = std::string("\"") + std::string(key) + "\"";
    size_t pos = text.find(needle);
    if (pos == std::string::npos) return std::nullopt;
    pos = text.find(':', pos + needle.size());
    if (pos == std::string::npos) return std::nullopt;
    pos = text.find('"', pos + 1);
    if (pos == std::string::npos) return std::nullopt;
    std::string raw;
    for (size_t i = pos + 1; i < text.size(); ++i) {
        if (text[i] == '\\' && i + 1 < text.size()) {
            const char next = text[++i];
            if (next == '\\' || next == '"' || next == '/') raw.push_back(next);
            else if (next == 'n') raw.push_back('\n');
            else if (next == 'r') raw.push_back('\r');
            else if (next == 't') raw.push_back('\t');
            else raw.push_back(next);
        } else if (text[i] == '"') {
            break;
        } else {
            raw.push_back(text[i]);
        }
    }
    if (raw.empty()) return std::nullopt;
    const int needed = MultiByteToWideChar(CP_UTF8, 0, raw.data(), int(raw.size()), nullptr, 0);
    if (needed <= 0) return std::nullopt;
    std::wstring wide(needed, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, raw.data(), int(raw.size()), wide.data(), needed);
    return wide;
}

inline bool resolveRuntimePaths(const std::filesystem::path& programDir,
                                std::filesystem::path& pythonOut,
                                std::filesystem::path& workspaceOut) {
    const auto runtimeJson = programDir / L"native_runtime.json";
    if (auto py = readJsonStringField(runtimeJson, "pythonw")) {
        std::filesystem::path candidate(*py);
        if (std::filesystem::is_regular_file(candidate)) pythonOut = std::move(candidate);
    }
    if (auto ws = readJsonStringField(runtimeJson, "workspace")) {
        std::filesystem::path candidate(*ws);
        if (std::filesystem::is_regular_file(candidate / L"native_control.py")) workspaceOut = std::move(candidate);
    }
    if (workspaceOut.empty()) {
        for (const auto& candidate : {programDir, programDir.parent_path().parent_path()}) {
            if (!candidate.empty() && std::filesystem::is_regular_file(candidate / L"native_control.py")) {
                workspaceOut = candidate;
                break;
            }
        }
    }
    if (pythonOut.empty() && !workspaceOut.empty()) {
        const auto bundled = workspaceOut / L"runtime" / L"pythonw.exe";
        if (std::filesystem::is_regular_file(bundled)) pythonOut = bundled;
    }
    if (pythonOut.empty()) {
        wchar_t found[32768]{};
        if (SearchPathW(nullptr, L"pythonw.exe", nullptr, 32768, found, nullptr) > 0) {
            pythonOut = found;
        }
    }
    return !pythonOut.empty() && !workspaceOut.empty();
}

inline std::optional<bool> launcherOrGameRunning() {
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

inline int watchGameLoop(wchar_t** args) {
    const std::filesystem::path python(args[5]), script(args[6]);
    if (!python.is_absolute() || !script.is_absolute()) return 1;
    wchar_t image[32768]{};
    const auto length = GetModuleFileNameW(nullptr, image, 32768);
    if (!length || length == 32768) return 1;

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
                    std::wstring command = quoteArg(image) + L" --py " + quoteArg(python.wstring()) +
                                           L" -B " + quoteArg(script.wstring()) + L" --watch-active";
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

}  // namespace SynthPythonHost
#endif
