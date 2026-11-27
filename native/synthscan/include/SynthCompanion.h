#pragma once
#include <windows.h>
#include <filesystem>
#include <functional>
#include <string>
#include "MiniJson.h"
namespace SynthCompanion {
void prewarm(HWND parent,const std::filesystem::path& directory);
void show(HWND parent,const std::filesystem::path& directory,const std::string& page);
void close();
void nudgeRefresh();
void setBlueprintNavCallback(std::function<void(const std::string&, const std::string&)> cb);
void setWorkspaceStateProvider(std::function<SCMiner::JsonValue(const std::string&)> cb);
void setWorkspaceCommandHandler(std::function<bool(const SCMiner::JsonValue&, HWND)> cb);
int stylePreview(const std::filesystem::path& output);
int preview(const std::filesystem::path& directory);
}
