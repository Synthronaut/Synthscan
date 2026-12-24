#pragma once

#include "SynthJson.h"
#include <filesystem>
#include <functional>

namespace SynthScan {

// Fixed-footprint, non-activating telemetry rail owned by the native shell.
// The Python services remain the source of observations; this class only
// presents their replace-safe snapshots and never polls hardware itself.
class SessionRail {
public:
    void initialize(HWND owner, std::filesystem::path data,
                    std::function<void()> toggleHud);
    void update(const Json& session, const Json& hardware, const Json& alerts,
                bool enabled, bool gameForeground, bool gameOnScreen, const RECT* gameRect);
    void focusChanged(bool gameForeground);
    void pollInput();
    void close();
    bool visible() const { return window_ && IsWindowVisible(window_); }
    HWND windowHandle() const { return window_; }
    HWND panelHandle() const { return panelWindow_; }
    Json status() const;

private:
    static LRESULT CALLBACK windowProc(HWND, UINT, WPARAM, LPARAM);
    LRESULT handle(HWND, UINT, WPARAM, LPARAM);
    void paint(HWND);
    void place(const RECT* gameRect);
    void setPanel(int panel);
    void refreshHitTesting();

    HWND owner_ = nullptr;
    HWND window_ = nullptr;
    HWND panelWindow_ = nullptr;
    std::filesystem::path data_;
    std::function<void()> toggleHud_;
    Json session_, hardware_, alerts_;
    std::wstring locationSessionToken_;
    std::wstring lastLocation_;
    bool enabled_ = false;
    bool focused_ = false;
    bool interactive_ = false;
    bool sessionFresh_ = false;
    bool hitTesting_ = false;
    bool alertSeeded_ = false;
    int panel_ = 0; // 0 closed, 1 hardware, 2 server visits, 3 alerts
    int scroll_ = 0;
    int scalePct_ = 100;
    double alertToastUntil_ = 0;
    double alertToastProgress_ = 0;
    std::wstring latestAlertKey_;
    std::wstring alertToastCategory_;
    std::wstring alertToastText_;
};

} // namespace SynthScan
