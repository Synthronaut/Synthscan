#include "SynthSessionRail.h"
#include <gdiplus.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <sstream>
#include <windowsx.h>
#include <cwctype>

namespace SynthScan {
namespace {
using namespace Gdiplus;
constexpr wchar_t RAIL_CLASS[] = L"SynthScan.SessionRail.v1";
constexpr wchar_t PANEL_CLASS[] = L"SynthScan.SessionRailPanel.v1";
constexpr int RAIL_W = 1028, RAIL_H = 54;
constexpr int PANEL_W = 468, PANEL_H = 430;
const Color Ink(250, 230, 238, 240), Soft(235, 181, 198, 205), Dim(220, 145, 164, 173);
const Color Cyan(255, 91, 213, 219), Ice(255, 151, 226, 227), Brass(255, 218, 174, 108);
const Color Green(255, 135, 211, 174), Amber(255, 239, 185, 103), Red(255, 235, 117, 113);
const Color Surface(232, 9, 17, 24), Surface2(248, 13, 24, 31), Hair(115, 88, 123, 132);

std::wstring valueText(const Json& j, const char* key, const wchar_t* fallback = L"—") {
    const auto& v = field(j, key);
    if (v.kind == Json::Kind::String && !v.text.empty()) return wide(v.text);
    if (v.kind == Json::Kind::Number) {
        std::wostringstream s; s.precision(1); s << std::fixed << v.number; return s.str();
    }
    return fallback;
}
std::wstring numberText(const Json& j, const char* key, const wchar_t* suffix = L"", int precision = 0) {
    const auto& v = field(j, key);
    if (v.kind != Json::Kind::Number || !std::isfinite(v.number)) return L"—";
    std::wostringstream s; s.precision(precision); s << std::fixed << v.number << suffix; return s.str();
}
std::wstring integerText(const Json& j, const char* key, const wchar_t* suffix = L"") {
    const auto& v = field(j, key);
    if (v.kind != Json::Kind::Number || !std::isfinite(v.number)) return L"—";
    std::wostringstream s; s << std::llround(v.number) << suffix; return s.str();
}
std::wstring memoryText(const Json& j) {
    const auto& used = field(j, "ram_used_mb"); const auto& total = field(j, "ram_total_mb");
    if (used.kind != Json::Kind::Number) return L"—";
    std::wostringstream s; s.precision(1); s << std::fixed << used.number / 1024.0;
    if (total.kind == Json::Kind::Number) { s << L"/"; s.precision(0); s << std::fixed << total.number / 1024.0; }
    s << L"G"; return s.str();
}
void rounded(Graphics& g, const RectF& r, float radius, Color fill, Color edge = Color(0, 0, 0, 0)) {
    GraphicsPath p; const float d = std::min(radius * 2.0f, std::min(r.Width, r.Height));
    p.AddArc(r.X, r.Y, d, d, 180, 90); p.AddArc(r.GetRight()-d, r.Y, d, d, 270, 90);
    p.AddArc(r.GetRight()-d, r.GetBottom()-d, d, d, 0, 90); p.AddArc(r.X, r.GetBottom()-d, d, d, 90, 90); p.CloseFigure();
    SolidBrush b(fill); g.FillPath(&b, &p);
    if (edge.GetA()) { Pen pen(edge, 1.0f); g.DrawPath(&pen, &p); }
}
void drawText(Graphics& g, const std::wstring& s, RectF r, float size, Color color,
              bool bold = false, StringAlignment align = StringAlignmentNear,
              const wchar_t* family = L"Segoe UI") {
    Font f(family, size, bold ? FontStyleBold : FontStyleRegular, UnitPixel);
    SolidBrush b(color); StringFormat fmt; fmt.SetFormatFlags(StringFormatFlagsNoWrap);
    fmt.SetTrimming(StringTrimmingEllipsisCharacter); fmt.SetAlignment(align); fmt.SetLineAlignment(StringAlignmentCenter);
    g.DrawString(s.c_str(), -1, &f, r, &fmt, &b);
}
void line(Graphics& g, float x1, float y1, float x2, float y2, Color color, float width = 1.0f) {
    Pen p(color, width); p.SetStartCap(LineCapRound); p.SetEndCap(LineCapRound); g.DrawLine(&p, x1, y1, x2, y2);
}
void label(Graphics& g, const wchar_t* s, float x, float y, float w) {
    drawText(g, s, RectF(x, y, w, 12), 9.0f, Dim, true, StringAlignmentNear, L"Bahnschrift");
}
std::wstring compactRegion(std::wstring s) {
    for (auto& c : s) c = static_cast<wchar_t>(towupper(c));
    return s;
}
std::wstring regionTag(const Json& state) {
    std::wstring raw=valueText(state,"region_raw",L"");
    if(raw.empty()){
        auto id=valueText(state,"full_shard_id",L"");
        if(id.rfind(L"pub_",0)==0){auto end=id.find(L'_',4);if(end!=std::wstring::npos)raw=id.substr(4,end-4);}
    }
    if(raw.empty())raw=valueText(state,"region_display",L"—");
    return compactRegion(raw);
}
std::wstring shardNumber(const Json& state) {
    auto shard = valueText(state, "shard_id", L"");
    if (!shard.empty()) return shard;
    auto id = valueText(state, "full_shard_id", L"");
    if (id.rfind(L"pub_", 0) == 0) {
        const auto regionEnd = id.find(L'_', 4);
        const auto shardEnd = regionEnd == std::wstring::npos ? regionEnd : id.find(L'_', regionEnd + 1);
        if (regionEnd != std::wstring::npos && shardEnd != std::wstring::npos)
            return id.substr(regionEnd + 1, shardEnd - regionEnd - 1);
    }
    return L"—";
}
std::wstring compactLocation(std::wstring s) {
    // Curated abbreviations keep recognizable station and city names inside
    // the fixed location line; GDI+ applies an ellipsis to any remaining case.
    struct Alias { const wchar_t* from; const wchar_t* to; };
    static constexpr Alias aliases[] = {
        {L"PEOPLE'S SERVICE STATION", L"PSS:"}, {L"PEOPLES SERVICE STATION", L"PSS:"}, {L"PORT TRESSLER", L"Port Tressler"},
        {L"PORT OLISAR", L"Port Olisar"}, {L"PORT KAREAH", L"Port Kareah"},
        {L"NEW BABBAGE", L"New Babbage"}, {L"AREA18", L"Area18"},
        {L"ORISON", L"Orison"}, {L"GRIM HEX", L"Grim Hex"}
    };
    auto upper=s;for(auto& c:upper)c=static_cast<wchar_t>(towupper(c));
    for (const auto& a : aliases) {
        auto p = upper.find(a.from); if (p != std::wstring::npos) { s.replace(p, wcslen(a.from), a.to); break; }
    }
    return s;
}
Color healthColor(double value, double good, double warn) { return value >= good ? Green : value >= warn ? Amber : Red; }
void sectionRule(Graphics& g, float x) { line(g, x, 12, x, 42, Hair); line(g, x+1, 15, x+1, 39, Color(26, 220, 240, 240)); }
void metric(Graphics& g, const std::wstring& key, const std::wstring& value, float x, float width, Color color) {
    drawText(g, key, RectF(x, 20, width, 11), 8.3f, Dim, true, StringAlignmentNear, L"Bahnschrift");
    drawText(g, value, RectF(x, 30, width, 16), 13.5f, color, true, StringAlignmentNear, L"Bahnschrift");
}
}

void SessionRail::initialize(HWND owner, std::filesystem::path data, std::function<void()> toggleHud) {
    owner_ = owner; data_ = std::move(data); toggleHud_ = std::move(toggleHud);
    HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSEXW wc{sizeof(wc)}; wc.hInstance = instance; wc.lpfnWndProc = windowProc;
    wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)); wc.lpszClassName = RAIL_CLASS;
    wc.hbrBackground = CreateSolidBrush(RGB(15, 16, 19)); RegisterClassExW(&wc);
    wc.lpszClassName = PANEL_CLASS; RegisterClassExW(&wc);
    window_ = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW,
        RAIL_CLASS, L"SynthScan Session Rail", WS_POPUP, -32000, -32000, RAIL_W, RAIL_H,
        owner_, nullptr, instance, this);
    panelWindow_ = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
        PANEL_CLASS, L"SynthScan Session Panel", WS_POPUP, -32000, -32000, PANEL_W, PANEL_H,
        owner_, nullptr, instance, this);
}

void SessionRail::close() {
    if (panelWindow_) { DestroyWindow(panelWindow_); panelWindow_ = nullptr; }
    if (window_) { DestroyWindow(window_); window_ = nullptr; }
}

void SessionRail::update(const Json& session, const Json& hardware, const Json& alerts,
                         bool enabled, bool gameForeground, const RECT* gameRect) {
    if (!window_) return;
    session_ = session; hardware_ = hardware; alerts_ = alerts;
    enabled_ = enabled; focused_ = gameForeground;
    const double stamp = session.numberOr("written_at");
    const double now=std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count();
    sessionFresh_=stamp>0&&now-stamp>=0&&now-stamp<4.0;
    const bool gameReady = sessionFresh_ && !flag(session_, "is_loading_screen", false);
    const bool show = enabled_ && focused_ && gameRect && gameReady && !IsIconic(GetAncestor(owner_, GA_ROOT));
    if (!show) {
        ShowWindow(window_, SW_HIDE); if (panelWindow_) ShowWindow(panelWindow_, SW_HIDE);
        panel_ = 0; hitTesting_ = false; return;
    }
    place(gameRect); refreshHitTesting();
    if (!IsWindowVisible(window_)) ShowWindow(window_, SW_SHOWNOACTIVATE);
    InvalidateRect(window_, nullptr, FALSE);
    if (panel_ && panelWindow_) {
        RECT r{}; GetWindowRect(window_, &r);
        const int anchor = panel_ == 1 ? 220 : panel_ == 2 ? 550 : 950;
        int x = std::clamp(r.left + int(anchor * scalePct_ / 100.0) - PANEL_W / 2,
                           gameRect->left + 12, gameRect->right - PANEL_W - 12);
        int y = std::min(r.bottom + 8, gameRect->bottom - PANEL_H - 12);
        SetWindowPos(panelWindow_, HWND_TOPMOST, x, y, PANEL_W, PANEL_H, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        InvalidateRect(panelWindow_, nullptr, FALSE);UpdateWindow(panelWindow_);
    }
}

void SessionRail::focusChanged(bool gameForeground) {
    focused_ = gameForeground;
    if (gameForeground) return;
    if (window_) ShowWindow(window_, SW_HIDE);
    if (panelWindow_) ShowWindow(panelWindow_, SW_HIDE);
    panel_ = 0; hitTesting_ = false;
}

void SessionRail::pollInput() { if (focused_ && visible()) refreshHitTesting(); }

void SessionRail::place(const RECT* gameRect) {
    const int gameW = gameRect->right - gameRect->left;
    const double scale = std::clamp(double(gameW - 32) / RAIL_W, 0.82, 1.0);
    scalePct_ = int(std::lround(scale * 100));
    const int w = int(RAIL_W * scale), h = int(RAIL_H * scale);
    const int x = gameRect->left + (gameW - w) / 2;
    const int y = gameRect->top + std::max(8, int(12 * scale));
    SetWindowPos(window_, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_NOOWNERZORDER);
}

void SessionRail::setPanel(int panel) {
    if (panel_ == panel) panel_ = 0; else panel_ = panel;
    if (!panel_ && panelWindow_) ShowWindow(panelWindow_, SW_HIDE);
    else if (panelWindow_ && window_ && IsWindowVisible(window_)) {
        RECT bar{}; GetWindowRect(window_, &bar); HMONITOR monitor=MonitorFromWindow(window_,MONITOR_DEFAULTTONEAREST);
        MONITORINFO info{sizeof(info)};GetMonitorInfoW(monitor,&info);
        int anchor=panel_==1?220:panel_==2?550:950;
        int x=std::clamp(bar.left+int(anchor*scalePct_/100.0)-PANEL_W/2,info.rcMonitor.left+8,info.rcMonitor.right-PANEL_W-8);
        int y=std::min(bar.bottom+8,info.rcMonitor.bottom-PANEL_H-8);
        SetWindowPos(panelWindow_,HWND_TOPMOST,x,y,PANEL_W,PANEL_H,SWP_NOACTIVATE|SWP_SHOWWINDOW);
        InvalidateRect(panelWindow_,nullptr,FALSE);UpdateWindow(panelWindow_);
    }
    if (window_) InvalidateRect(window_, nullptr, FALSE);
}

void SessionRail::refreshHitTesting() {
    if (!window_) return;
    POINT p{}; GetCursorPos(&p); RECT r{}; GetWindowRect(window_, &r);
    const bool in = p.x >= r.left && p.x < r.right && p.y >= r.top && p.y < r.bottom;
    const double sc = scalePct_ / 100.0; const int lx = int((p.x - r.left) / sc);
    // Only the three disclosure controls and the HUD expander intercept input.
    const bool wanted = in && ((lx >= 204 && lx < 248) || (lx >= 520 && lx < 566) ||
                               (lx >= 914 && lx < 970) || (lx >= 970 && lx < RAIL_W));
    if (wanted == hitTesting_) return;
    hitTesting_ = wanted;
    LONG_PTR ex = GetWindowLongPtrW(window_, GWL_EXSTYLE);
    ex = wanted ? (ex & ~WS_EX_TRANSPARENT) : (ex | WS_EX_TRANSPARENT);
    SetWindowLongPtrW(window_, GWL_EXSTYLE, ex);
    SetWindowPos(window_, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED);
}

LRESULT CALLBACK SessionRail::windowProc(HWND hwnd, UINT message, WPARAM w, LPARAM l) {
    auto self = reinterpret_cast<SessionRail*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        auto create = reinterpret_cast<CREATESTRUCTW*>(l); self = static_cast<SessionRail*>(create->lpCreateParams);
        SetWindowLongPtrW(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    return self ? self->handle(hwnd, message, w, l) : DefWindowProcW(hwnd, message, w, l);
}

LRESULT SessionRail::handle(HWND hwnd, UINT message, WPARAM w, LPARAM l) {
    if (message == WM_ERASEBKGND) { RECT r{}; GetClientRect(hwnd, &r); static HBRUSH bg = CreateSolidBrush(RGB(15,16,19)); FillRect(reinterpret_cast<HDC>(w), &r, bg); return 1; }
    if (message == WM_PAINT) { paint(hwnd); return 0; }
    if (message == WM_NCHITTEST) {
        if (hwnd == panelWindow_) return HTCLIENT;
        POINT p{GET_X_LPARAM(l), GET_Y_LPARAM(l)}; ScreenToClient(hwnd, &p);
        const int x = int(p.x * 100 / std::max(82, scalePct_));
        return ((x >= 204 && x < 248) || (x >= 520 && x < 566) || (x >= 914 && x < 1028)) ? HTCLIENT : HTTRANSPARENT;
    }
    if (hwnd == panelWindow_) {
        if (message == WM_MOUSEWHEEL) { scroll_ = std::max(0, scroll_ - GET_WHEEL_DELTA_WPARAM(w) / WHEEL_DELTA); InvalidateRect(hwnd, nullptr, FALSE); return 0; }
        if (message == WM_LBUTTONUP) { setPanel(0); return 0; }
        if (message == WM_KEYDOWN && w == VK_ESCAPE) { setPanel(0); return 0; }
    }
    if (message == WM_MOUSEMOVE) { refreshHitTesting(); return 0; }
    if (message == WM_LBUTTONUP) {
        const int x = int(GET_X_LPARAM(l) * 100 / std::max(82, scalePct_));
        if (x >= 204 && x < 248) setPanel(1);
        else if (x >= 520 && x < 566) setPanel(2);
        else if (x >= 914 && x < 970) setPanel(3);
        else if (x >= 970 && toggleHud_) toggleHud_();
        return 0;
    }
    if (message == WM_KEYDOWN && w == VK_ESCAPE) { setPanel(0); return 0; }
    if (message == WM_NCDESTROY) { SetWindowLongPtrW(hwnd, GWLP_USERDATA, 0); }
    return DefWindowProcW(hwnd, message, w, l);
}

void SessionRail::paint(HWND hwnd) {
    PAINTSTRUCT ps{}; HDC paintDc = BeginPaint(hwnd, &ps); RECT cr{}; GetClientRect(hwnd, &cr);
    const int clientW=std::max(1,int(cr.right)),clientH=std::max(1,int(cr.bottom));
    Bitmap bitmap(clientW,clientH,PixelFormat32bppPARGB);
    Graphics g(&bitmap); g.SetSmoothingMode(SmoothingModeAntiAlias); g.SetTextRenderingHint(TextRenderingHintClearTypeGridFit);
    const double scale = hwnd == window_ ? scalePct_ / 100.0 : 1.0; g.ScaleTransform(float(scale), float(scale));
    if (hwnd == window_) {
        GraphicsPath body; body.AddArc(0, 0, 14, 14, 180, 90); body.AddArc(RAIL_W-14, 0, 14, 14, 270, 90);
        body.AddArc(RAIL_W-14, RAIL_H-14, 14, 14, 0, 90); body.AddArc(0, RAIL_H-14, 14, 14, 90, 90); body.CloseFigure();
        LinearGradientBrush fill(PointF(0, 0), PointF(0, RAIL_H), Surface2, Surface); g.FillPath(&fill, &body);
        Pen edge(Color(132, 92, 141, 151), 1); g.DrawPath(&edge, &body);
        line(g, 18, 2, RAIL_W-18, 2, Color(22, 225, 243, 240));
        // A distinctive asymmetrical signal mark anchors the rail without turning
        // every field into a boxed chip.
        line(g, 13, 15, 13, 39, Cyan, 2.0f); line(g, 17, 15, 22, 15, Brass, 1.4f);
        label(g, L"SYSTEMS", 30, 7, 150);
        const Json& live = field(hardware_, "live");
        const double cpu = live.numberOr("cpu_pct", -1), gpu = live.numberOr("gpu_pct", -1);
        metric(g, L"CPU", numberText(live, "cpu_pct", L"%"), 30, 54, cpu < 0 ? Dim : cpu < 75 ? Green : cpu < 92 ? Amber : Red);
        metric(g, L"GPU", numberText(live, "gpu_pct", L"%"), 92, 54, gpu < 0 ? Dim : gpu < 82 ? Cyan : gpu < 95 ? Amber : Red);
        metric(g, L"RAM", memoryText(live), 154, 52, Ink);
        line(g,218,24,224,30,Soft,1.4f);line(g,224,30,230,24,Soft,1.4f);
        sectionRule(g, 244);

        const Json& rawState = field(session_, "hud_state");
        const Json emptyState=obj();const Json& hstate=sessionFresh_?rawState:emptyState;
        const Json& sessionState=sessionFresh_?session_:emptyState;
        label(g, sessionFresh_?L"PILOT  /  LIVE":L"PILOT  /  LINK STALE", 260, 7, 142);
        const double pfps = hstate.numberOr("client_fps", -1);
        drawText(g, pfps >= 0 ? numberText(hstate, "client_fps", L"", 0) : L"—", RectF(260, 20, 58, 22), 19, pfps >= 0 ? Ink : Dim, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, L"FPS", RectF(318, 25, 28, 14), 8, Dim, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, hstate.numberOr("ping_ms", -1) >= 0 ? numberText(hstate, "ping_ms", L" ms", 0) : L"— ms", RectF(350, 22, 56, 18), 11.5f, Cyan, true, StringAlignmentNear, L"Bahnschrift");
        sectionRule(g, 410);

        label(g, sessionFresh_?L"INSTANCE  /  SERVER":L"INSTANCE  /  LINK STALE", 426, 7, 130);
        const auto sfps = hstate.numberOr("server_fps", -1);
        drawText(g, sfps >= 0 ? numberText(hstate, "server_fps", L"", 1) : L"—", RectF(426, 20, 54, 22), 19, sfps >= 25 ? Green : sfps >= 0 ? Amber : Dim, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, L"FPS", RectF(481, 25, 26, 14), 8, Dim, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, hstate.numberOr("ping_ms", -1) >= 0 ? numberText(hstate, "ping_ms", L" ms", 0) : L"— ms", RectF(508, 22, 58, 18), 11.5f, Cyan, true, StringAlignmentNear, L"Bahnschrift");
        line(g,544,24,550,30,Soft,1.4f);line(g,550,30,556,24,Soft,1.4f);
        sectionRule(g, 566);

        label(g, L"SHARD  /  REGION", 582, 7, 150);
        auto shard = valueText(sessionState, "game_shard_name", L"");
        if (shard.empty()) shard = valueText(sessionState, "shard_name", L"");
        if (shard.empty() || shard == L"MAIN MENU") shard = L"SHARD " + shardNumber(sessionState);
        else if (shard.rfind(L"SHARD ", 0) != 0) shard = L"SHARD " + shardNumber(sessionState) + L"  ·  " + shard;
        auto region = regionTag(sessionState);
        drawText(g, shard, RectF(582, 19, 150, 22), 15, Ink, true, StringAlignmentNear, L"Bahnschrift");
        rounded(g, RectF(736, 21, 64, 18), 4, Color(50, 91, 213, 219), Color(86, 91, 213, 219));
        drawText(g, region, RectF(738, 22, 60, 15), 9.5f, Ice, true, StringAlignmentCenter, L"Bahnschrift");
        auto location = compactLocation(valueText(sessionState, "location", L"Awaiting location"));
        drawText(g, location, RectF(582, 39, 214, 11), 8.5f, Soft, false, StringAlignmentNear, L"Segoe UI");
        sectionRule(g, 802);

        const auto& events = field(alerts_, "items").items;
        const size_t alertCount = size_t(std::max(0,int(alerts_.numberOr("count",double(events.size())))));
        label(g, L"COMMS", 818, 7, 80);
        drawText(g, alertCount ? std::to_wstring(alertCount) : L"00", RectF(818, 21, 30, 22), 18, alertCount ? Amber : Dim, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, alertCount ? valueText(events.front(), "title", L"New alert") : L"NO ACTIVE ALERTS",
                 RectF(854, 22, 86, 16), 9.2f, alertCount ? Ink : Soft, true, StringAlignmentNear, L"Bahnschrift");
        line(g,944,24,950,30,Soft,1.4f);line(g,950,30,956,24,Soft,1.4f);
        sectionRule(g, 970);
        drawText(g, L"HUD", RectF(978, 19, 34, 20), 10, Ice, true, StringAlignmentCenter, L"Bahnschrift");
        drawText(g, L"+", RectF(1010, 18, 14, 21), 15, Brass, true, StringAlignmentCenter, L"Bahnschrift");
        // Small bottom registration marks make the rail read like a built-in
        // instrument, while keeping the data cells open and calm.
        line(g, 32, 51, 112, 51, Color(175, 91, 213, 219), 1.2f); line(g, 918, 51, 1004, 51, Color(120, 218, 174, 108), 1.0f);
    } else {
        rounded(g, RectF(0.5f, 0.5f, PANEL_W-1, PANEL_H-1), 10, Surface2, Color(150, 91, 151, 160));
        line(g, 18, 1, PANEL_W-18, 1, Color(25, 237, 250, 245));
        const wchar_t* title = panel_ == 1 ? L"SYSTEMS TELEMETRY" : panel_ == 2 ? L"SERVER HISTORY" : L"ALERT ARCHIVE";
        drawText(g, title, RectF(22, 15, PANEL_W-44, 20), 14, Ink, true, StringAlignmentNear, L"Bahnschrift");
        drawText(g, panel_ == 1 ? L"LOCAL SENSORS  ·  GAME DEBUG  ·  VALUES SHOWN WHEN OBSERVED" :
                    panel_ == 2 ? L"RECENT OBSERVED VISITS  ·  NO INFERRED UPTIME" : L"RECENT PLAYER AND SYSTEM NOTICES",
                 RectF(22, 37, PANEL_W-44, 14), 8, Dim, true, StringAlignmentNear, L"Bahnschrift");
        line(g, 20, 59, PANEL_W-20, 59, Hair);
        if (panel_ == 1) {
            const Json& hw = field(hardware_, "live"); const Json& gt = field(session_, "sc_telemetry");
            struct Row { const wchar_t* a; std::wstring b; const wchar_t* c; std::wstring d; };
            const Json emptyTelemetry=obj();const Json& liveGame=sessionFresh_?gt:emptyTelemetry;
            std::vector<Row> rows = {
                {L"CPU LOAD", numberText(hw,"cpu_pct",L"%",1), L"GAME RAM", memoryText(hw)},
                {L"GPU LOAD", numberText(hw,"gpu_pct",L"%",1), L"VRAM", numberText(hw,"vram_used_mb",L" MB",0)},
                {L"GPU TEMP", numberText(hw,"gpu_temp_c",L" °C",0), L"GPU POWER", numberText(hw,"gpu_power_w",L" W",0)},
                {L"FRAME TIME", numberText(liveGame,"client_frame_ms",L" ms",2), L"GPU TIME", numberText(liveGame,"gpu_ms",L" ms",2)},
                {L"MAIN THREAD", numberText(liveGame,"main_thread_ms",L" ms",2), L"RENDER THREAD", numberText(liveGame,"render_thread_ms",L" ms",2)},
                {L"SERVER HITCHES", integerText(liveGame,"server_hitch_count"), L"SERVER FRAME MAX", numberText(liveGame,"server_max_frame_ms",L" ms",2)},
                {L"SERVER FRAME MIN", numberText(liveGame,"server_min_frame_ms",L" ms",2), L"PACKET LOSS", numberText(liveGame,"loss_pct",L"%",2)},
                {L"INBOUND", numberText(liveGame,"bwin_kbps",L" kbps",0), L"OUTBOUND", numberText(liveGame,"bwout_kbps",L" kbps",0)},
            };
            int y = 70; for (const auto& r : rows) {
                label(g, r.a, 24, float(y), 190); drawText(g, r.b, RectF(24,y+11,190,19), 12, r.b==L"—"?Dim:Ice, true, StringAlignmentNear, L"Bahnschrift");
                label(g, r.c, 244, float(y), 190); drawText(g, r.d, RectF(244,y+11,190,19), 12, r.d==L"—"?Dim:Ink, true, StringAlignmentNear, L"Bahnschrift");
                y += 40;
            }
            drawText(g, L"Unavailable readings remain blank; nothing is estimated.", RectF(24, 407, 420, 12), 8.5f, Dim, false);
        } else if (panel_ == 2) {
            const auto& visits = field(session_, "sessions").items; int y = 69;
            if (visits.empty()) drawText(g, L"No server visits recorded yet.", RectF(24, 78, 410, 26), 12, Soft);
            for (int i = scroll_; i < int(visits.size()) && y < PANEL_H-22; ++i) {
                const Json& v = visits[visits.size()-1-i];
                auto name = valueText(v,"server_name",L"SHARD"); auto shard = valueText(v,"shard_id",L"—");
                auto region = compactRegion(valueText(v,"region_display",L"—"));
                drawText(g, name, RectF(24,float(y),235,18), 11.5f, Ink, true, StringAlignmentNear, L"Bahnschrift");
                drawText(g, L"SHARD " + shard + L"   /   " + region, RectF(270,float(y),168,18), 9, Cyan, true, StringAlignmentNear, L"Bahnschrift");
                auto joined = valueText(v,"joined_at_local",L"Observed visit");
                drawText(g, joined, RectF(24,float(y+18),414,14), 8.5f, Dim); line(g,24,float(y+37),PANEL_W-24,float(y+37),Color(55,120,148,154)); y += 44;
            }
        } else {
            const auto& items = field(alerts_, "items").items; int y = 69;
            if (items.empty()) drawText(g, L"No recent alerts.", RectF(24, 78, 410, 26), 12, Soft);
            for (int i = scroll_; i < int(items.size()) && y < PANEL_H-22; ++i) {
                const Json& item = items[i];
                drawText(g, valueText(item,"title",L"Notice"), RectF(24,float(y),414,18), 11, Ink, true, StringAlignmentNear, L"Bahnschrift");
                drawText(g, valueText(item,"detail",L""), RectF(24,float(y+17),414,24), 8.8f, Soft, false);
                line(g,24,float(y+43),PANEL_W-24,float(y+43),Color(55,120,148,154)); y += 50;
            }
        }
        drawText(g, L"ESC closes  ·  Scroll for older entries", RectF(22, PANEL_H-17, PANEL_W-44, 12), 8, Dim);
    }
    HBITMAP hb = nullptr; bitmap.GetHBITMAP(Color(0,0,0,0), &hb);
    if (hb) {
        HDC mem = CreateCompatibleDC(nullptr); HGDIOBJ old = SelectObject(mem, hb);
        RECT wr{}; GetWindowRect(hwnd, &wr); POINT dst{wr.left,wr.top}, src{0,0}; SIZE size{cr.right,cr.bottom};
        BLENDFUNCTION blend{AC_SRC_OVER,0,BYTE(hwnd == window_ ? 238 : 246),AC_SRC_ALPHA};
        HDC screen = GetDC(nullptr); UpdateLayeredWindow(hwnd,screen,&dst,&size,mem,&src,0,&blend,ULW_ALPHA); ReleaseDC(nullptr,screen);
        SelectObject(mem, old); DeleteObject(hb); DeleteDC(mem);
    }
    EndPaint(hwnd, &ps);
}

Json SessionRail::status() const {
    RECT r{}; if(window_)GetWindowRect(window_,&r);
    return obj({{"visible",boolean(visible())},{"focused",boolean(focused_)},{"panel",num(panel_)},{"scale_pct",num(scalePct_)},
                {"left",num(r.left)},{"top",num(r.top)},{"width",num(r.right-r.left)},{"height",num(r.bottom-r.top)}});
}

} // namespace SynthScan
