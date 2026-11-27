#pragma once
#include <Windows.h>
#include <filesystem>
#include <functional>
#include <string>
#include "SynthJson.h"

namespace SynthRoulette {
using NavigateFn = std::function<void(const std::string& kind, int bpIndex, const std::wstring& target)>;
void show(HWND parent, const std::filesystem::path& directory,
          std::function<bool(int)> isOwnedFn = {},
          std::function<bool(int)> isWantedFn = {},
          NavigateFn onNavigateFn = {});
SynthScan::Json snapshotState(const std::filesystem::path& directory,
                              std::function<bool(int)> isOwnedFn = {},
                              std::function<bool(int)> isWantedFn = {});
void setCategoryPrefs(const std::filesystem::path& directory, const SynthScan::Json& enabledMap);
void reshufflePools(const std::filesystem::path& directory,
                    std::function<bool(int)> isOwnedFn = {},
                    std::function<bool(int)> isWantedFn = {});
void close();
}
