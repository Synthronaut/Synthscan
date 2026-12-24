// SynthScan native lifecycle/workspace. Original mining application stays intact.
#define UNICODE
#define _UNICODE
#include "SynthScanShell.h"
#include "HudTheme.h"
#include "CompboardHudLayout.h"
#include "SynthExecutiveHangar.h"
#include "SynthFinderHUD.h"
#include "SynthHome.h"
#include "SynthMissionLog.h"
#include "SynthPrivacy.h"
#include "SynthRoulette.h"
#include "SynthCapturePrivacy.h"
#include "SynthCompanion.h"
#include "SynthWebView.h"
#include "SynthPages.h"
#include "NativeRedraw.h"
#include "SynthDirectoryCard.h"
#include "FinderLayout.h"
#include "WorkspaceLayout.h"
#include "SynthItemIcons.h"
#include "HudVisibility.h"
#include "SynthMenu.h"
#include "SynthJson.h"
#include "JurisdictionBadge.h"
#include "SynthDiaryUI.h"
#include "SynthNavUI.h"
#include "MiningAdvice.h"
#include "MinerGUI.h"
#include "UexReports.h"
#include "HudHotkeys.h"
#include "HudModules.h"
#include "SynthSessionRail.h"
#include "MissionHud.h"
#include "AppPaths.h"
#include "ScreenCapture.h"
#include "AfkNudge.h"
#include "resource.h"
#include <commctrl.h>
#include <tlhelp32.h>
#include <commdlg.h>
#include <uxtheme.h>
#include <shellapi.h>
#include <dwmapi.h>
#include <gdiplus.h>
#include <taskschd.h>
#include <comdef.h>
#include <opencv2/opencv.hpp>
#include <chrono>
#include <set>
#include <cwctype>
#include <algorithm>
#include <fstream>
#include <future>
#pragma comment(lib,"comctl32.lib")
#pragma comment(lib,"uxtheme.lib")
namespace SynthScan {
namespace {
SCMiner::MinerGUI* mining=nullptr;
std::function<bool(const std::string&)> confirmOwned;
HANDLE mutexHandle=nullptr,readyHandle=nullptr,showHandle=nullptr,bridgeProcess=nullptr,job=nullptr,controlProcess=nullptr;
double bridgeRestartAt=0;
int bridgeRestartAttempts=0;
HWND host=nullptr,panel=nullptr,listing=nullptr,detail=nullptr,search=nullptr,kind=nullptr,category=nullptr,status=nullptr;
HWND autoCheck=nullptr,scanCheck=nullptr,hudCheck=nullptr,sessionCheck=nullptr,hotkey=nullptr,editName=nullptr,editReminder=nullptr,editMinutes=nullptr;
HFONT font=nullptr,titleFont=nullptr;
HBRUSH background=nullptr,card=nullptr;
bool isAutomatic=false,testing=false,attached=false,hudVisible=true,scanOnLaunch=true,showSession=true,hotkeyOK=false,snareAlerts=true,hangars=false,finder=false;
bool pirateDetails=false,quest=false,pirate=false,miningResume=true,placementLocked=false,activityExpanded=true;
std::string activityCommandId;
std::string directoryRowId,directoryItemId,directoryRequestId,directoryText,libraryRevision,libraryLoadingRevision,relatedItemId;
std::filesystem::file_time_type knickKnacksStamp{};
bool knickKnacksLoaded=false, libraryLoadPending=false;
std::future<Json> libraryJob;
int currentTab=0,hotkeyChoice=0,selected=-1;
HudHotkeys::Config hudKeys;HudHotkeys::Gate hudKeyGate;HudHotkeys::Binding editedKeys[2];
HudHotkeys::Edge hudKeyEdges[2];HWND keyForeground=nullptr;
HWINEVENTHOOK foregroundHook=nullptr;bool keyEditing=false,keyScopeActive=false,toggleKeyOK=false,cycleKeyOK=false;
std::string keyError;unsigned togglePresses=0,cyclePresses=0,windowsKeyMessages=0,polledKeyEdges=0;double lastHudKeyAt=0;
SessionRail sessionRail;
int missionTab=0;Json missionHud;
bool hangarBoards=false;Json boardHud,hangarDesktop;
std::string boardPending,boardNote;double boardSentAt=0;
Json state,settings,library;std::vector<Json> visible;
Json directoryShops;
HIMAGELIST directoryIcons=nullptr;
int directorySortColumn=-1;bool directorySortDescending=false;
std::set<std::string> favorites;
std::set<std::string> manualShipOwned;
std::unique_ptr<Gdiplus::Bitmap> icon,hangarImage;
std::string lastState,summary="Session service starting",note,settingsWebNote;
std::string diaryPickedScreenshot,cachedPreviewPath,cachedPreviewUrl;
struct DirTabState {
    std::string query,kind="All",category="All categories",manufacturer="All manufacturers",selectedId;
    int sortCol=-1;bool sortDesc=false;
};
std::string dirTab="items";
DirTabState dirStates[2];
bool dirExternalSync=false;
DirTabState& activeDirState(const std::string& t){return dirStates[t=="vehicles"?1:0];}
unsigned diaryPickedSeq=0;
std::filesystem::file_time_type cachedPreviewMtime{};
std::string controlCompleted="Startup registration updated.";
std::string reputationNotice;
std::set<std::string> stringsNotices;
std::vector<std::string> stringsNoticeOrder;
bool stringsNoticesLoaded=false;
bool stringsBalloon=false;
NOTIFYICONDATAW tray{};
bool userExitRequested=false, automaticExitRequested=false;
AfkNudge afk;
AfkMousePulse afkPulse;
HWND afkGame=nullptr;
constexpr UINT_PTR AFK_PULSE_TIMER=3;
constexpr UINT_PTR AUTO_RUN_TIMER=6;
int autoRunMode=0; // 0 off, 1 W, 2 W+Shift
HWND autoRunGame=nullptr;
HWND autoRunCandidate=nullptr;
std::uint64_t autoRunCandidateAt=0;
DWORD autoRunInputStamp=0;
constexpr UINT HUD_FOCUS_CHANGED=WM_APP+43;
double lastAfkPulseAt=0;
std::uint64_t afkFeedbackUntil=0;
void updateAfkIndicator(){
    if(mining)SetWindowTextW(GetDlgItem(mining->windowHandle(),1017),mining->isOverlayMode()?L"More":L"Home");
    if(tray.hWnd){auto label=wide(std::string("SynthScan — AFK ")+(afk.armed?"ON: ":"")+afk.status);wcsncpy_s(tray.szTip,label.c_str(),_TRUNCATE);tray.uFlags=NIF_TIP;Shell_NotifyIconW(NIM_MODIFY,&tray);}
}
void toggleAfk(){if(host)KillTimer(host,AFK_PULSE_TIMER);afkPulse.cancel();afkGame=nullptr;afkFeedbackUntil=0;afk.toggle(GetTickCount64());updateAfkIndicator();}
void appendAfkMenu(HMENU menu,UINT id){
    auto label=wide(std::string("AFK mouse jiggler: ")+(afk.armed?"ON — ":"OFF — ")+afk.status);
    AppendMenuW(menu,MF_STRING|(afk.armed?MF_CHECKED:0),id,label.c_str());
}
void desktop();
const Json& releaseConfig(){
    static ULONGLONG checked=0;
    static Json cached;
    auto now=GetTickCount64();
    if(testing||!checked||now-checked>=5000||cached.kind!=Json::Kind::Object){
        cached=read(SCMiner::AppPaths::program().parent_path().parent_path()/L"release.json");
        checked=now?now:1;
    }
    return cached;
}
constexpr UINT PROFILE_FIRST=12000,PROFILE_MANAGE=12100,PROFILE_EDIT=12101;
void appendProfileMenu(HMENU menu){
    if(!HudModules::installed(releaseConfig(),"mining_tools",SynthEdition::screenReading))return;
    if(!mining)return;
    HMENU profiles=CreatePopupMenu();
    const auto names=mining->miningProfileNames();
    for(size_t i=0;i<names.size()&&i<100;i++){
        std::wstring label;for(auto c:names[i]){label+=c;if(c==L'&')label+=L'&';}
        AppendMenuW(profiles,MF_STRING|(int(i)==mining->selectedMiningProfile()?MF_CHECKED:0),PROFILE_FIRST+UINT(i),label.c_str());
    }
    if(!names.empty())AppendMenuW(profiles,MF_SEPARATOR,0,nullptr);
    AppendMenuW(profiles,MF_STRING,PROFILE_MANAGE,L"Add / manage ship profiles…");
    AppendMenuW(profiles,MF_STRING|(names.empty()?MF_GRAYED:0),PROFILE_EDIT,L"Heads, modules & crafting…");
    AppendMenuW(menu,MF_POPUP,reinterpret_cast<UINT_PTR>(profiles),L"Ship profiles");
}
bool handleProfileChoice(int choice){
    if(!mining)return false;
    if(choice>=PROFILE_FIRST&&choice<PROFILE_MANAGE){mining->selectMiningProfile(choice-PROFILE_FIRST);return true;}
    if(choice==PROFILE_MANAGE||choice==PROFILE_EDIT){
        desktop();
        if(choice==PROFILE_MANAGE)mining->manageMiningProfiles();else mining->editMiningLoadout();
        return true;
    }
    return false;
}
std::filesystem::path root,data;
double lastStateAt=0;
double uiScale=1;
int px(int value){return int(std::lround(value*uiScale));}
constexpr int HOTKEY=31001,HOTKEY_CYCLE=31002,TRAY=WM_APP+41;
constexpr UINT HOTKEY_REFRESH=WM_APP+43;
constexpr UINT_PTR HUD_KEY_TIMER=4,SESSION_RAIL_INPUT_TIMER=5;
constexpr COLORREF BG=RGB(20,23,29),CARD=RGB(29,33,41),TEXT=RGB(233,237,241),MUTED=RGB(149,160,173),GOLD=RGB(98,204,255);
double epoch(){return std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch()).count();}
bool sendAutoRunKey(WORD key,bool down){INPUT in{};in.type=INPUT_KEYBOARD;in.ki.wVk=key;if(!down)in.ki.dwFlags=KEYEVENTF_KEYUP;return SendInput(1,&in,sizeof(in))==1;}
double epoch();
extern double lastStateAt;
void stopAutoRun(const char* reason="off"){
    if(host)KillTimer(host,AUTO_RUN_TIMER);
    if(autoRunMode){sendAutoRunKey('W',false);if(autoRunMode==2)sendAutoRunKey(VK_LSHIFT,false);}
    autoRunMode=0;autoRunGame=nullptr;autoRunInputStamp=0;
    if(tray.hWnd){auto label=wide(std::string("SynthScan — Auto-run ")+reason);wcsncpy_s(tray.szTip,label.c_str(),_TRUNCATE);tray.uFlags=NIF_TIP;Shell_NotifyIconW(NIM_MODIFY,&tray);}
}
void toggleAutoRun(int mode){
    if(autoRunMode==mode){stopAutoRun();return;}
    stopAutoRun();if(testing)return;
    HWND game=GetForegroundWindow();DWORD pid=0;GetWindowThreadProcessId(game,&pid);
    bool isGame=false;for(const auto& candidate:field(state,"game_pids").items)if(pid&&candidate.number==pid)isGame=true;
    if(!isGame&&autoRunCandidate&&GetTickCount64()-autoRunCandidateAt<=3000){game=autoRunCandidate;SetForegroundWindow(game);if(GetForegroundWindow()!=game)return;GetWindowThreadProcessId(game,&pid);}
    bool connected=false;for(const auto& candidate:field(state,"game_pids").items)if(pid&&candidate.number==pid)connected=true;
    if(!game||!connected||epoch()-lastStateAt<0||epoch()-lastStateAt>=4||state.textOr("session_token").empty())return;
    autoRunMode=mode;autoRunGame=game;
    if((mode==2&&!sendAutoRunKey(VK_LSHIFT,true))||!sendAutoRunKey('W',true)){stopAutoRun("error");return;}
    LASTINPUTINFO input{sizeof(input)};if(GetLastInputInfo(&input))autoRunInputStamp=input.dwTime;
    if(!SetTimer(host,AUTO_RUN_TIMER,40,nullptr)){stopAutoRun("error");return;}
    if(tray.hWnd){auto label=wide(mode==2?"SynthScan — Auto-run W + Shift":"SynthScan — Auto-run W");wcsncpy_s(tray.szTip,label.c_str(),_TRUNCATE);tray.uFlags=NIF_TIP;Shell_NotifyIconW(NIM_MODIFY,&tray);}
}
void pollAutoRun(){
    if(!autoRunMode)return;
    DWORD pid=0;GetWindowThreadProcessId(GetForegroundWindow(),&pid);bool connected=false;
    for(const auto& candidate:field(state,"game_pids").items)if(pid&&candidate.number==pid)connected=true;
    LASTINPUTINFO input{sizeof(input)};
    bool unexpectedHeld=false;
    for(int key=1;key<255;key++){
        const bool autoKey=key=='W'||(autoRunMode==2&&(key==VK_SHIFT||key==VK_LSHIFT||key==VK_RSHIFT));
        if(!autoKey&&(GetAsyncKeyState(key)&0x8000)){unexpectedHeld=true;break;}
    }
    if(GetForegroundWindow()!=autoRunGame||!connected||epoch()-lastStateAt<0||epoch()-lastStateAt>=4||
       state.textOr("session_token").empty()||unexpectedHeld||!GetLastInputInfo(&input)||
       (autoRunInputStamp&&input.dwTime!=autoRunInputStamp)){stopAutoRun("paused");return;}
}
void appendAutoRunMenu(HMENU menu,UINT id){
    AppendMenuW(menu,MF_STRING|(autoRunMode==1?MF_CHECKED:0),id,autoRunMode==1?L"Auto-run: W (ON)":L"Auto-run: W");
    AppendMenuW(menu,MF_STRING|(autoRunMode==2?MF_CHECKED:0),id+1,autoRunMode==2?L"Auto-run: W + Shift (ON)":L"Auto-run: W + Shift");
}

bool boardReady(){
    if(boardHud.numberOr("owner_pid")!=GetCurrentProcessId()||epoch()-boardHud.numberOr("at")<0||epoch()-boardHud.numberOr("at")>=3||flag(boardHud,"unavailable"))return false;
    const auto& counts=field(boardHud,"counts").items;
    if(counts.size()!=7||field(boardHud,"revision").kind!=Json::Kind::Number)return false;
    for(const auto& count:counts)if(count.kind!=Json::Kind::Number||count.number<0||count.number>9999||count.number!=std::floor(count.number))return false;
    return true;
}
void updateBoardHud(){
    boardHud=read(data/L"compboard_hud.json",16384);
    if(field(boardHud,"exec_ships").items.size()<8){
        auto kk=read(data/L"knick_knacks_state.json",16*1024*1024);
        if(kk.kind==Json::Kind::Object){
            std::map<uint32_t,int> ownedQty;
            for(const auto& r:field(kk,"account_items").items){
                uint32_t c=uint32_t(std::llround(r.numberOr("crc",0.0)));
                if(c)ownedQty[c]=std::max(ownedQty[c],std::max(1,int(r.numberOr("quantity",1.0))));
            }
            for(const auto& s:field(kk,"ships").items){
                if(!flag(s,"owned"))continue;
                uint32_t c=uint32_t(std::llround(s.numberOr("crc",0.0)));
                if(c)ownedQty[c]=std::max(ownedQty[c],std::max(1,int(s.numberOr("quantity",1.0))));
            }
            if(!ownedQty.empty()||kk.textOr("status")=="ok"){
                struct Spec { uint32_t crc; const char* name; const char* role; };
                static const Spec specs[8]={
                    {2651921316u,"Anvil F7A Hornet Mk II (PYAM Exec)","Fighter"},
                    {981430424u,"Anvil F8C Lightning (PYAM Exec)","Fighter"},
                    {3494349459u,"Drake Corsair (PYAM Exec)","Exploration"},
                    {4155388182u,"Drake Cutlass Black (PYAM Exec)","Multi-Role"},
                    {1054717367u,"Gatac Syulen (PYAM Exec)","Starter / Cargo"},
                    {3428858608u,"Mirai Guardian MX Wikelo War Special","Combat"},
                    {2002062392u,"RSI Meteor PYAM Exec","Combat"},
                    {1109514387u,"RSI Scorpius Stealth (PYAM Exec)","Fighter"},
                };
                Json arrShips=arr();
                for(const auto& sp:specs){
                    auto it=ownedQty.find(sp.crc);
                    bool own=it!=ownedQty.end();
                    arrShips.items.push_back(obj({
                        {"crc",num(double(sp.crc))},
                        {"name",str(sp.name)},
                        {"role",str(sp.role)},
                        {"owned",boolean(own)},
                        {"quantity",num(own?it->second:0)},
                    }));
                }
                for(auto& m:boardHud.members)if(m.first=="exec_ships"){m.second=arrShips;arrShips.items.clear();break;}
                if(!arrShips.items.empty())boardHud.members.push_back({"exec_ships",arrShips});
            }
        }
    }
    if(!boardPending.empty()&&field(boardHud,"result").textOr("id")==boardPending){boardPending.clear();boardNote=field(boardHud,"result").textOr("message");}
    if(!boardPending.empty()&&epoch()-boardSentAt>=15){boardPending.clear();boardNote="No confirmation received. Review the counts before trying again.";}
}
bool queueBoardEdit(Json command){
    if(!boardReady()||!boardPending.empty())return false;
    static unsigned sequence=0;
    auto identifier=std::to_string(GetCurrentProcessId())+"-"+std::to_string(GetTickCount64())+"-"+std::to_string(++sequence);
    command.members.push_back({"id",str(identifier)});command.members.push_back({"owner_pid",num(GetCurrentProcessId())});command.members.push_back({"at",num(epoch())});
    if(!command.find("revision"))command.members.push_back({"revision",field(boardHud,"revision")});
    bool saved=write(data/L"compboard_hud_command.json",command);
    if(saved){boardPending=identifier;boardSentAt=epoch();boardNote="Saving counts…";}
    else boardNote="Could not save the edit. Counts have not changed.";
    SynthExecutiveHangar::update(boardHud,hangarDesktop,!boardPending.empty(),boardNote);
    if(mining){mining->placeOreRowsButton();InvalidateRect(mining->windowHandle(),nullptr,FALSE);}
    return saved;
}
void editBoard(int id){
    if(!compboardActionEnabled(id))return;
    std::string action=id==31945?"add_set":id==31946?"use_set":id==31947?"undo_set":"adjust";
    auto command=obj({{"action",str(action)}});
    if(action=="adjust"){command.members.push_back({"index",num((id-31931)/2)});command.members.push_back({"delta",num((id-31931)%2?1:-1)});}
    queueBoardEdit(command);
}
std::wstring lower(std::wstring value){for(auto& c:value)c=std::towlower(c);return value;}
std::string normalizeManufacturer(const std::string& raw){
    std::string clean=raw;
    for(size_t p=0;(p=clean.find("&apos;",p))!=std::string::npos;)clean.replace(p,6,"'");
    auto lw=lower(wide(clean));
    if(lw.empty()||lw==L"unknown manufacturer"||lw==L"wikelo emporium exclusive")return "";
    if(lw==L"aegis"||lw==L"aegis dynamics")return "Aegis Dynamics";
    if(lw==L"anvil"||lw==L"anvil aerospace")return "Anvil Aerospace";
    if(lw==L"aopoa")return "Aopoa";
    if(lw==L"argo"||lw==L"argo astronautics")return "Argo Astronautics";
    if(lw==L"banu"||lw==L"banu souli")return "Banu Souli";
    if(lw==L"c.o."||lw==L"consolidated outland")return "Consolidated Outland";
    if(lw==L"crusader"||lw==L"crusader industries")return "Crusader Industries";
    if(lw==L"drake"||lw==L"drake interplanetary")return "Drake Interplanetary";
    if(lw==L"esperia"||lw==L"esperia incorporation")return "Esperia";
    if(lw==L"gatac"||lw==L"gatac manufacture")return "Gatac Manufacture";
    if(lw==L"greycat"||lw==L"greycat industrial")return "Greycat Industrial";
    if(lw==L"grey's market")return "Grey's Market";
    if(lw==L"kruger"||lw==L"kruger intergalactic")return "Kruger Intergalactic";
    if(lw==L"mirai")return "Mirai";
    if(lw==L"misc"||lw==L"musashi industrial and starflight concern")return "MISC";
    if(lw==L"origin"||lw==L"origin jumpworks")return "Origin Jumpworks";
    if(lw==L"rsi"||lw==L"roberts space industries")return "Roberts Space Industries";
    if(lw==L"tumbril"||lw==L"tumbril land systems")return "Tumbril Land Systems";
    if(lw==L"vanduul")return "Vanduul";
    return clean;
}
std::string vehicleManufacturer(const Json& row){
    auto m=normalizeManufacturer(row.textOr("manufacturer"));
    if(!m.empty())return m;
    m=normalizeManufacturer(field(row,"ship_overview").textOr("manufacturer"));
    if(!m.empty())return m;
    const std::string detail=row.textOr("detail");
    auto nl=detail.find('\n');
    if(nl!=std::string::npos){
        auto nl2=detail.find('\n',nl+1);
        std::string line2=detail.substr(nl+1,nl2==std::string::npos?std::string::npos:nl2-(nl+1));
        const std::string sep=" \xC2\xB7 ";
        auto dot=line2.find(sep);
        if(dot!=std::string::npos){
            std::string lead=line2.substr(0,dot);
            if(lead=="Ship"||lead=="Vehicle"){
                m=normalizeManufacturer(line2.substr(dot+sep.size()));
                if(!m.empty())return m;
            }
        }
    }
    const auto nlName=lower(wide(row.textOr("name")));
    static constexpr std::pair<const wchar_t*,const char*> prefixMap[]={
        {L"aegis","Aegis Dynamics"},{L"anvil","Anvil Aerospace"},{L"aopoa","Aopoa"},{L"argo","Argo Astronautics"},
        {L"banu","Banu Souli"},{L"consolidated outland","Consolidated Outland"},{L"crusader","Crusader Industries"},
        {L"drake","Drake Interplanetary"},{L"esperia","Esperia"},{L"gatac","Gatac Manufacture"},
        {L"greycat","Greycat Industrial"},{L"kruger","Kruger Intergalactic"},{L"mirai","Mirai"},
        {L"misc","MISC"},{L"origin","Origin Jumpworks"},{L"rsi","Roberts Space Industries"},
        {L"roberts space","Roberts Space Industries"},{L"tumbril","Tumbril Land Systems"},
    };
    for(const auto& [tok,canon]:prefixMap){
        if(nlName.find(tok)!=std::wstring::npos)return canon;
    }
    static constexpr std::pair<const wchar_t*,const char*> chassisMap[]={
        {L"atls","Argo Astronautics"},{L"asgard","Anvil Aerospace"},{L"f8","Anvil Aerospace"},
        {L"firebird","Aegis Dynamics"},{L"fortune","MISC"},{L"starlancer","MISC"},
        {L"golem","Drake Interplanetary"},{L"clipper","Drake Interplanetary"},
        {L"guardian","Mirai"},{L"scorpius","Roberts Space Industries"},
        {L"ursa","Roberts Space Industries"},{L"wolf","Kruger Intergalactic"},
    };
    for(const auto& [tok,canon]:chassisMap){
        if(nlName.find(tok)!=std::wstring::npos)return canon;
    }
    return "";
}
std::wstring text(HWND h){int n=GetWindowTextLengthW(h);std::wstring s(n+1,0);GetWindowTextW(h,s.data(),n+1);s.resize(n);return s;}
std::wstring quoteArg(const std::wstring& s){std::wstring out=L"\"";size_t slash=0;for(auto c:s){if(c==L'\\'){slash++;continue;}if(c==L'"'){out.append(slash*2+1,L'\\');out+=c;}else{out.append(slash,L'\\');out+=c;}slash=0;}out.append(slash*2,L'\\');return out+L'"';}
std::filesystem::path startupLink(){wchar_t appdata[32768];DWORD n=GetEnvironmentVariableW(L"APPDATA",appdata,32768);return n?std::filesystem::path(appdata)/L"Microsoft/Windows/Start Menu/Programs/Startup/SynthScan Game Watcher.lnk":std::filesystem::path();}
bool launchTriggerInstalled(){
    HRESULT com=CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    const bool uninit=SUCCEEDED(com);
    if(FAILED(com)&&com!=RPC_E_CHANGED_MODE)return false;
    bool found=false;
    ITaskService* service=nullptr;
    if(SUCCEEDED(CoCreateInstance(CLSID_TaskScheduler,nullptr,CLSCTX_INPROC_SERVER,IID_ITaskService,reinterpret_cast<void**>(&service)))&&service){
        if(SUCCEEDED(service->Connect(_variant_t(),_variant_t(),_variant_t(),_variant_t()))){
            ITaskFolder* rootFolder=nullptr;
            BSTR slash=SysAllocString(L"\\");
            if(slash&&SUCCEEDED(service->GetFolder(slash,&rootFolder))&&rootFolder){
                IRegisteredTask* task=nullptr;
                BSTR taskName=SysAllocString(L"SynthScanGameTrigger");
                if(taskName&&SUCCEEDED(rootFolder->GetTask(taskName,&task))&&task){
                    found=true;
                    task->Release();
                }
                if(taskName)SysFreeString(taskName);
                rootFolder->Release();
            }
            if(slash)SysFreeString(slash);
        }
        service->Release();
    }
    if(uninit)CoUninitialize();
    return found;
}
bool autoStartEnabled(){return launchTriggerInstalled()||std::filesystem::exists(startupLink());}
std::string autoLaunchMode(){
    const auto saved=read(data/L"auto_launch_mode.json",4096);
    const auto mode=saved.textOr("mode");
    if(mode=="launcher"||mode=="game"||mode=="off")return mode;
    return autoStartEnabled()?"launcher":"off";
}
bool spawnPython(const wchar_t* script,const std::vector<std::wstring>& args,HANDLE* result=nullptr){
    Json runtime=read(SCMiner::AppPaths::program()/L"native_runtime.json");
    auto py=wide(runtime.textOr("pythonw"));if(py.empty())return false;
    auto selfExe = SCMiner::AppPaths::program()/L"SynthScan.exe";
    std::wstring command=quoteArg(selfExe.wstring())+L" --py "+quoteArg(py);
    command += L" -B " + quoteArg((root/script).wstring());
    for (const auto& arg : args) command += L" " + quoteArg(arg);
    STARTUPINFOW si{sizeof(si)};PROCESS_INFORMATION pi{};
    if(!CreateProcessW(selfExe.c_str(),command.data(),nullptr,nullptr,FALSE,CREATE_NO_WINDOW|BELOW_NORMAL_PRIORITY_CLASS,nullptr,root.c_str(),&si,&pi))return false;
    if (job && (std::wstring(script)==L"native_bridge.py" || std::wstring(script)==L"daylight_planner.py" || std::wstring(script)==L"daylight_service.py"))
        AssignProcessToJobObject(job,pi.hProcess);
    CloseHandle(pi.hThread);
    if(result)*result=pi.hProcess;else CloseHandle(pi.hProcess);return true;
}
void saveSettings(){settings=obj({{"scan_on_launch",boolean(scanOnLaunch)},{"show_hud",boolean(hudVisible)},{"session_strip",boolean(showSession)},{"snare_alerts",boolean(snareAlerts)},{"piracy_details",boolean(pirateDetails)},{"hud_mode",str(finder?"finder":hangars?"hangars":quest?"questing":pirate?"piracy":"mining")},{"mining_resume",boolean(miningResume)},{"mission_hud_tab",num(missionTab)},{"hud_locked",boolean(placementLocked)},{"activity_expanded",boolean(activityExpanded)},{"hotkey",num(hotkeyChoice)}});if(!write(data/L"native_settings.json",settings))note="Could not save HUD settings.";}
void togglePlacement(){placementLocked=!placementLocked;if(mining){mining->updateClickThrough();if(!placementLocked&&!testing)SetForegroundWindow(mining->windowHandle());}saveSettings();}
bool setControlTextIfChanged(HWND item,const wchar_t* value){if(!item||text(item)==value)return false;SetWindowTextW(item,value);return true;}
void modeControls(){
    if(!mining)return;
    const auto hwnd=mining->windowHandle();
    bool changed=setControlTextIfChanged(GetDlgItem(hwnd,1017),mining->isOverlayMode()?L"More":L"Home");
    if(pirate)changed|=setControlTextIfChanged(GetDlgItem(hwnd,31814),flag(field(state,"piracy_watch"),"waiting_active")?L"Pause wait":L"Start wait");
    if(pirate){changed|=setControlTextIfChanged(GetDlgItem(hwnd,1002),pirateDetails?L"Details -":L"Details +");changed|=setControlTextIfChanged(GetDlgItem(hwnd,31817),snareAlerts?L"Alerts on":L"Muted");}
    if(quest)changed|=setControlTextIfChanged(GetDlgItem(hwnd,1002),missionTab==0?L"Next":L"Log");
    if(!SynthEdition::screenReading){EnableWindow(GetDlgItem(hwnd,1002),activityMode());if(!activityMode())changed|=setControlTextIfChanged(GetDlgItem(hwnd,1002),L"No screen reader");}
    static int lastMode=-1;const int current=finder?4:hangars?3:quest?2:pirate?1:0;
    if(changed||current!=lastMode){lastMode=current;mining->placeOreRowsButton();for(int id:{31810,31811,31813,31818,31819})InvalidateRect(GetDlgItem(hwnd,id),nullptr,FALSE);InvalidateRect(hwnd,nullptr,FALSE);}
}
void pruneHudMenu(HMENU menu,bool tray=false){
    const auto& release=releaseConfig();
    auto feature=[&](const char* name){return HudModules::installed(release,name,SynthEdition::screenReading);};
    if(!feature("daylight"))DeleteMenu(menu,tray?11:16,MF_BYCOMMAND);
    if(!feature("acceptance"))DeleteMenu(menu,tray?13:18,MF_BYCOMMAND);
    if(!tray){
        if(!feature("item_finder"))DeleteMenu(menu,2,MF_BYCOMMAND);
        if(!feature("mining_tools"))for(int id:{3,8,9})DeleteMenu(menu,id,MF_BYCOMMAND);
        if(!feature("server_history"))DeleteMenu(menu,4,MF_BYCOMMAND);
        if(!feature("blueprints"))DeleteMenu(menu,5,MF_BYCOMMAND);
    }
    const int ids[]={tray?5:10,tray?6:11,tray?8:13,tray?9:15,19};auto modes=availableHudModes();
    for(int mode=0;mode<5;++mode)if(std::find(modes.begin(),modes.end(),mode)==modes.end())DeleteMenu(menu,ids[mode],MF_BYCOMMAND);
    if(modes.empty()){DeleteMenu(menu,tray?2:20,MF_BYCOMMAND);DeleteMenu(menu,tray?7:12,MF_BYCOMMAND);DeleteMenu(menu,20,MF_BYCOMMAND);}
}
void setMode(int value){
    auto modes=availableHudModes();if(std::find(modes.begin(),modes.end(),value)==modes.end())return;
    const int current=finder?4:hangars?3:quest?2:pirate?1:0;
    if(current==value||!mining)return;
    if(current==0){miningResume=text(GetDlgItem(mining->windowHandle(),1002))==L"Live on";if(miningResume)SendMessageW(mining->windowHandle(),WM_COMMAND,MAKEWPARAM(1002,BN_CLICKED),0);endMiningRock();}
    SynthFinder::sync(false);pirate=value==1;quest=value==2;hangars=value==3;finder=value==4;
    if(value==0){mining->setLiveModeActive(false);if(miningResume)SendMessageW(mining->windowHandle(),WM_COMMAND,MAKEWPARAM(1002,BN_CLICKED),0);}
    mining->updateClickThrough();saveSettings();modeControls();mining->refreshActivityLayout();
}
bool hotkeyContext(){
    if(!hudKeys.gameOnly)return true;auto game=SCMiner::ScreenCapture::gameWindow();if(!game)return false;
    auto foreground=GetForegroundWindow();return foreground==game||(mining&&GetAncestor(foreground,GA_ROOT)==mining->windowHandle());
}
std::wstring hotkeyStatus(){
    if(!hudKeys.enabled)return L"HUD shortcuts are disabled.";
    if(!keyError.empty())return wide(keyError);
    return std::wstring(hotkeyOK?L"Ready · ":L"Waiting for game/HUD focus · ")+L"Toggle: "+HudHotkeys::label(hudKeys.toggle)+L" · Cycle: "+HudHotkeys::label(hudKeys.cycle);
}
void applyHotkey(){
    bool wanted=!availableHudModes().empty()&&!testing&&hudKeys.enabled&&!keyEditing&&hotkeyContext();
    keyForeground=wanted?GetForegroundWindow():nullptr;
    if(wanted!=keyScopeActive){
        KillTimer(host,HUD_KEY_TIMER);for(auto& edge:hudKeyEdges)edge.reset();
        UnregisterHotKey(host,HOTKEY);UnregisterHotKey(host,HOTKEY_CYCLE);toggleKeyOK=cycleKeyOK=hotkeyOK=false;keyScopeActive=wanted;
        if(wanted){
            keyError.clear();toggleKeyOK=hudKeys.toggle.key&&RegisterHotKey(host,HOTKEY,hudKeys.toggle.modifiers|MOD_NOREPEAT,hudKeys.toggle.key);
            cycleKeyOK=hudKeys.cycle.key&&RegisterHotKey(host,HOTKEY_CYCLE,hudKeys.cycle.modifiers|MOD_NOREPEAT,hudKeys.cycle.key);
            hotkeyOK=(!hudKeys.toggle.key||toggleKeyOK)&&(!hudKeys.cycle.key||cycleKeyOK);
            if(!hotkeyOK){keyError="Shortcut unavailable: "+utf8(HudHotkeys::label((!hudKeys.toggle.key||toggleKeyOK)?hudKeys.cycle:hudKeys.toggle))+" may already be used by another application. Choose another key or save to retry.";UnregisterHotKey(host,HOTKEY);UnregisterHotKey(host,HOTKEY_CYCLE);toggleKeyOK=cycleKeyOK=false;}
            if(hotkeyOK)SetTimer(host,HUD_KEY_TIMER,10,nullptr);
        }
    }
    if(panel&&currentTab==7&&status&&IsWindow(status))SetWindowTextW(status,hotkeyStatus().c_str());
}
void resetHotkeyRegistration(){KillTimer(host,HUD_KEY_TIMER);for(auto& edge:hudKeyEdges)edge.reset();UnregisterHotKey(host,HOTKEY);UnregisterHotKey(host,HOTKEY_CYCLE);keyScopeActive=hotkeyOK=toggleKeyOK=cycleKeyOK=false;applyHotkey();}
bool gameIsForeground(){
    HWND game=SCMiner::ScreenCapture::gameWindow();HWND fg=GetForegroundWindow();
    return game&&fg&&(fg==game||GetAncestor(fg,GA_ROOT)==game)&&!IsIconic(game);
}
bool gameHudReady(){
    const double age=epoch()-lastStateAt;
    const bool fresh=lastStateAt>0&&age>=0&&age<12&&state.numberOr("owner_pid")==GetCurrentProcessId();
    return gameIsForeground()&&fresh&&!flag(state,"is_loading_screen",false);
}
void CALLBACK foregroundChanged(HWINEVENTHOOK,DWORD,HWND,LONG,LONG,DWORD,DWORD){
    HWND foreground=GetForegroundWindow();DWORD pid=0;GetWindowThreadProcessId(foreground,&pid);
    for(const auto& candidate:field(state,"game_pids").items)if(pid&&candidate.number==pid){autoRunCandidate=foreground;autoRunCandidateAt=GetTickCount64();break;}
    sessionRail.focusChanged(gameIsForeground());
    if(host){PostMessageW(host,HOTKEY_REFRESH,0,0);PostMessageW(host,HUD_FOCUS_CHANGED,0,0);}
}
LRESULT CALLBACK shortcutEdit(HWND hwnd,UINT message,WPARAM w,LPARAM l,UINT_PTR,DWORD_PTR which){
    if(message==WM_GETDLGCODE)return DLGC_WANTALLKEYS|DLGC_WANTARROWS|DLGC_WANTCHARS;
    if(message==WM_SETFOCUS){keyEditing=true;applyHotkey();SetWindowTextW(hwnd,L"Press a shortcut…");return 0;}
    if(message==WM_KILLFOCUS){keyEditing=false;hudKeyGate.suppressedUntil=GetTickCount64()+250;SetWindowTextW(hwnd,HudHotkeys::label(editedKeys[which]).c_str());applyHotkey();return 0;}
    if(message==WM_KEYDOWN||message==WM_SYSKEYDOWN){
        if(w==VK_ESCAPE){SetFocus(GetDlgItem(panel,354));return 0;}
        if(w==VK_CONTROL||w==VK_SHIFT||w==VK_MENU||w==VK_LWIN||w==VK_RWIN)return 0;
        HudHotkeys::Binding candidate{unsigned(w),unsigned(((GetKeyState(VK_CONTROL)&0x8000)?MOD_CONTROL:0)|((GetKeyState(VK_MENU)&0x8000)?MOD_ALT:0)|((GetKeyState(VK_SHIFT)&0x8000)?MOD_SHIFT:0))};
        if(w==VK_BACK||w==VK_DELETE)candidate={};
        if(!HudHotkeys::valid(candidate)){SetWindowTextW(status,L"Use a function key (except F12), or add Ctrl/Alt. Esc cancels; Backspace clears.");return 0;}
        editedKeys[which]=candidate;SetFocus(GetDlgItem(panel,354));return 0;
    }
    if(message==WM_CHAR||message==WM_SYSCHAR||message==WM_KEYUP||message==WM_SYSKEYUP)return 0;
    return DefSubclassProc(hwnd,message,w,l);
}

void syncHudOverlay(bool persist){
    if(mining&&!SynthPages::contains(mining->windowHandle())){
        if(HudVisibility::shouldShow(hudVisible,activityExpanded,gameHudReady())){
            if(!mining->isOverlayMode()){
                auto window=mining->windowHandle();
                bool hadNoActivate=(GetWindowLongPtrW(window,GWL_EXSTYLE)&WS_EX_NOACTIVATE)!=0;
                SetWindowLongPtrW(window,GWL_EXSTYLE,GetWindowLongPtrW(window,GWL_EXSTYLE)|WS_EX_NOACTIVATE);
                mining->toggleOverlayMode(false);
                if(!hadNoActivate)SetWindowLongPtrW(window,GWL_EXSTYLE,GetWindowLongPtrW(window,GWL_EXSTYLE)&~WS_EX_NOACTIVATE);
            }
            if(mining->isOverlayMode()){
                ShowWindow(mining->windowHandle(),SW_SHOWNOACTIVATE);
                UpdateWindow(mining->windowHandle());
                mining->keepOverlayAboveGame(true);
            }else{
                ShowWindow(mining->windowHandle(),SW_HIDE);
            }
        }else mining->hide();
    }
    if(persist)saveSettings();
}
void showHud(bool value){if(value&&availableHudModes().empty())return;if(!value)SynthFinder::sync(false);hudVisible=value;syncHudOverlay(true);}
bool popoutExpanded(){return mining&&mining->isOverlayMode()&&!SynthPages::contains(mining->windowHandle())&&IsWindowVisible(mining->windowHandle())&&activityExpanded;}
void setActivityExpanded(bool value){
    if(value&&availableHudModes().empty())return;
    if(value){
        hudVisible=true;
        if(mining&&SynthPages::contains(mining->windowHandle())){SynthHome::selectPage("home");SynthPages::release(mining->windowHandle());}
    }
    activityExpanded=value;if(!value)SynthFinder::sync(false);
    syncHudOverlay(true);
}
void handleHudHotkey(int id,LPARAM packed,bool polled=false){
    int action=id==HOTKEY?0:id==HOTKEY_CYCLE?1:-1;auto binding=action==0?hudKeys.toggle:hudKeys.cycle;
    if(action>=0){if(polled)++polledKeyEdges;else ++windowsKeyMessages;}
    if(testing||!mining||!hudKeyGate.accept(action,GetTickCount64(),hudKeys.enabled,hotkeyOK,hotkeyContext(),keyEditing,binding,HIWORD(packed),LOWORD(packed)))return;
    if(action==0)++togglePresses;else ++cyclePresses;lastHudKeyAt=epoch();
    auto window=mining->windowHandle();bool shown=popoutExpanded();
    if(action==1){setMode(HudModules::next(availableHudModes(),finder?4:hangars?3:quest?2:pirate?1:0));if(!shown&&!SynthPages::contains(window))mining->hide();if(shown&&finder)SynthFinder::sync(true);return;}
    if(shown){setActivityExpanded(false);return;}
    if(SynthPages::contains(window)){SynthHome::selectPage("home");SynthPages::release(window);}
    if(!mining->isOverlayMode())mining->toggleOverlayMode(false);
    hudVisible=true;activityExpanded=true;syncHudOverlay(true);if(finder)SynthFinder::sync(true);
}
void pollHudKeys(){
    // Poll only the two configured keys, on the UI thread, while in scope.
    // Using hotkeyContext() keeps edges alive when focus moves between the game and HUD.
    if(testing||!hudKeys.enabled||!hotkeyOK||keyEditing||!hotkeyContext()){for(auto& edge:hudKeyEdges)edge.reset();return;}
    SHORT ctrl=GetAsyncKeyState(VK_CONTROL),alt=GetAsyncKeyState(VK_MENU),shift=GetAsyncKeyState(VK_SHIFT);
    SHORT win=GetAsyncKeyState(VK_LWIN)|GetAsyncKeyState(VK_RWIN);
    unsigned heldMods=((ctrl&0x8000)?MOD_CONTROL:0)|((alt&0x8000)?MOD_ALT:0)|((shift&0x8000)?MOD_SHIFT:0)|((win&0x8000)?MOD_WIN:0);
    unsigned seenMods=((ctrl&0x8001)?MOD_CONTROL:0)|((alt&0x8001)?MOD_ALT:0)|((shift&0x8001)?MOD_SHIFT:0)|((win&0x8001)?MOD_WIN:0);
    HudHotkeys::Binding bindings[]{hudKeys.toggle,hudKeys.cycle};
    for(int action=0;action<2;++action){
        if(!bindings[action].key)continue;
        SHORT state=GetAsyncKeyState(bindings[action].key);
        if(hudKeyEdges[action].sample(unsigned(state))){
            unsigned mods=(state&0x8000)?heldMods:seenMods;
            handleHudHotkey(action?HOTKEY_CYCLE:HOTKEY,MAKELPARAM(mods,bindings[action].key),true);
        }
    }
}
void dockHud(){if(!mining)return;setActivityExpanded(true);showHud(true);mining->dockOverlayTopRight();}
void activityControl(){
    auto request=read(data/L"activity_hud_command.json");auto id=request.textOr("id");double age=epoch()-request.numberOr("at");
    if(!id.empty()&&id!=activityCommandId&&request.numberOr("owner_pid")==GetCurrentProcessId()&&age>=-.25&&age<5){
        auto action=request.textOr("action");
        if(action=="dock_hud_top_right"){activityCommandId=id;dockHud();}
        else if(action=="set_activity_expanded"||action=="toggle_activity_expanded"){
            activityCommandId=id;setActivityExpanded(action=="toggle_activity_expanded"?!popoutExpanded():flag(request,"expanded",activityExpanded));
        }else if(action=="set_afk_armed"&&field(request,"armed").kind==Json::Kind::Bool){
            activityCommandId=id;if(flag(request,"armed")!=afk.armed)toggleAfk();
        }
    }
}
void miningDesktop(){if(!mining)return;SynthHome::show();SynthHome::navigate("mining");modeControls();saveSettings();}
void desktop(){
    static bool prewarmed=false;
    SynthHome::show();
    if(!testing&&!prewarmed){
        prewarmed=true;
        SynthCompanion::prewarm(SynthHome::pageHost(),data);
        const auto& release=releaseConfig();
        if(HudModules::actionAvailable(release,"daylight",SynthEdition::screenReading)){
            spawnPython(L"daylight_service.py",{L"--owner",std::to_wstring(GetCurrentProcessId())});
            if(!SynthWebView::available()){
                write(data/L"daylight_embed_request.json",obj({{"owner_pid",num(GetCurrentProcessId())},{"parent",num(double(reinterpret_cast<UINT_PTR>(SynthHome::pageHost())))},{"generation",num(1)},{"at",num(epoch())}}));
                spawnPython(L"daylight_planner.py",{L"--embedded",L"--owner",std::to_wstring(GetCurrentProcessId())});
            }
        }
    }
}
void command(Json value){
    static unsigned sequence=0;char id[80];sprintf_s(id,"%020llu-%010u-%010u",GetTickCount64(),GetCurrentProcessId(),++sequence);
    value.members.push_back({"id",str(id)});value.members.push_back({"session_token",field(state,"session_token")});
    auto destination=data/L"workspace_command.json";
    if(!testing&&(value.textOr("action").find("diary_")==0||value.textOr("action").find("nav_")==0||value.textOr("action").find("session_")==0)){auto folder=data/L"diary_commands";std::error_code error;std::filesystem::create_directories(folder,error);destination=folder/std::filesystem::u8path(std::string(id)+".json");}
    if(!write(destination,value))note="Could not queue workspace action.";else note="Working…";
}
void openInDirectory(const std::wstring& queryText, const std::wstring& kindFilter);
void homeAction(const std::string& value){
    if(!mining)return;
    const auto& release=releaseConfig();
    if(!HudModules::actionAvailable(release,value,SynthEdition::screenReading))return;
    if(value=="cockpit"){
        if(testing)return;
        static HANDLE instrument=nullptr;
        if(instrument&&WaitForSingleObject(instrument,0)==WAIT_TIMEOUT){
            if(HWND view=FindWindowW(nullptr,L"SynthScan — Cockpit MFD")){
                ShowWindow(view,SW_RESTORE);
                SetForegroundWindow(view);
            }
            return;
        }
        if(instrument){CloseHandle(instrument);instrument=nullptr;}
        if(!spawnPython(L"cockpit_mfd.py",{data.wstring(),std::to_wstring(GetCurrentProcessId())},&instrument))
            note="Unable to open the cockpit display.";
        return;
    }
    if(value=="modules"){
        if(!testing)spawnPython(L"module_ui.py",{});
        return;
    }
    if(value=="exit"){markUserExit();PostMessageW(mining->windowHandle(),WM_CLOSE,0,0);return;}
    SynthHome::pageHost();
    if(value=="mining"){
        ShowWindow(mining->windowHandle(),SW_HIDE);
        if(mining->isOverlayMode())mining->toggleOverlayMode(false);
        modeControls();SynthPages::mount(mining->windowHandle());
    }else if(value=="strings_settings"){
        if(testing)command(obj({{"action",str("strings_settings")}}));
        else if(SynthWebView::available())SynthCompanion::show(SynthHome::pageHost(),data,"strings_settings");
        else workspace(4);
    }else if(value=="privacy"){SynthPrivacy::show(SynthHome::pageHost(),data);
    }else if(value=="roulette"){
        if(SynthWebView::available()){
            SynthCompanion::show(SynthHome::pageHost(),data,value);
        }else{
            SynthRoulette::show(SynthHome::pageHost(),data,
                [](int bp){return mining&&mining->isBlueprintOwned(bp);},
                [](int bp){return mining&&mining->isBlueprintWanted(bp);},
                [](const std::string& navKind, int bpIndex, const std::wstring& target){
                    if(navKind=="blueprint"&&bpIndex>=0&&mining){
                        SynthHome::navigate("blueprints");
                        mining->openBlueprintRecipe(bpIndex);
                    }else if(navKind=="ship_finder"){
                        openInDirectory(target, L"Ship");
                    }else if(navKind=="item_finder"){
                        openInDirectory(target, L"All");
                    }else if(navKind=="planner_ore"&&mining){
                        SynthHome::navigate("mining_tools");
                        mining->openOreInPlanner(utf8(target));
                    }else if(!navKind.empty()){
                        SynthHome::navigate(navKind);
                    }
                });
        }
    }else if(value=="executive_hangar"){
        updateBoardHud();hangarDesktop=read(data/L"hangar_desktop.json",32768);
        if(SynthWebView::available()){
            SynthCompanion::show(SynthHome::pageHost(),data,value);
        }else{
            SynthExecutiveHangar::update(boardHud,hangarDesktop,!boardPending.empty(),boardNote);
            SynthExecutiveHangar::show(SynthHome::pageHost(),[](Json command){
                auto action=command.textOr("action");
                if(action=="open_hud"){SynthPages::release(mining->windowHandle());setMode(3);if(!mining->isOverlayMode())mining->toggleOverlayMode();setActivityExpanded(true);showHud(true);modeControls();return true;}
                if(action=="refresh_timing"){return write(data/L"hangar_update_command.json",obj({{"id",str(std::to_string(GetTickCount64()))},{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())}}));}
                return queueBoardEdit(command);
            });
        }
    }else if(value=="mission_log"){
        if(SynthWebView::available())SynthCompanion::show(SynthHome::pageHost(),data,value);
        else SynthMissionLog::show(SynthHome::pageHost(),data);
    }else if(value=="people"||value=="knick_knacks"||value=="buyer_alerts"||value=="telemetry"){
        SynthCompanion::show(SynthHome::pageHost(),data,value);
    }else if(value=="servers"||value=="settings"||value=="acceptance"||value=="directory"){
        if(SynthWebView::available())SynthCompanion::show(SynthHome::pageHost(),data,value);
        else{workspace(value=="directory"?0:value=="servers"?2:value=="acceptance"?5:4);SynthPages::mount(panel,px(100));}
    }else if(value=="blueprints"){mining->openBlueprintLibrary();SynthPages::mount(mining->craftingHandle());}
    else if(value=="refinery"){mining->openRefineryOrders();HWND refWin=mining->refineryHandle();SynthPages::mount(refWin);if(refWin)InvalidateRect(refWin,nullptr,TRUE);}
    else if(value=="diary"){
        if(SynthWebView::available()){
            SynthCompanion::show(SynthHome::pageHost(),data,"diary");
        }else{
            mining->setPlannerStandalone(false);
            mining->openMiningPlanner();
            HWND plannerWin=mining->plannerHandle();
            SynthScanDiary::open();
            HWND diaryWin=SynthScanDiary::window();
            if(diaryWin&&plannerWin){
                if(GetParent(diaryWin)!=plannerWin){
                    SetWindowLongPtrW(diaryWin,GWL_STYLE,(GetWindowLongPtrW(diaryWin,GWL_STYLE)&~(WS_POPUP|WS_CAPTION|WS_THICKFRAME|WS_SYSMENU|WS_MINIMIZEBOX|WS_MAXIMIZEBOX))|WS_CHILD|WS_CLIPCHILDREN|WS_CLIPSIBLINGS);
                    SetWindowLongPtrW(diaryWin,GWL_EXSTYLE,(GetWindowLongPtrW(diaryWin,GWL_EXSTYLE)&~(WS_EX_APPWINDOW|WS_EX_TOOLWINDOW|WS_EX_TOPMOST|WS_EX_NOACTIVATE))|WS_EX_CONTROLPARENT);
                    SetParent(diaryWin,plannerWin);
                }
                RECT rc{};GetClientRect(plannerWin,&rc);
                float s=GetDpiForWindow(plannerWin)/96.0f;
                SetWindowPos(diaryWin,nullptr,0,int((880+70)*s),rc.right,int(810*s),SWP_NOZORDER|SWP_NOACTIVATE|SWP_SHOWWINDOW);
                ShowWindow(diaryWin,SW_SHOW);
            }
            SynthPages::mount(plannerWin);
            float s=GetDpiForWindow(plannerWin)/96.0f;
            SynthPages::scrollTo(int((880+70)*s));
        }
    }else if(value=="planner"||value=="mining_tools"){
        const bool web=SynthWebView::available();
        mining->setPlannerStandalone(web);
        mining->openMiningPlanner();
        HWND plannerWin=mining->plannerHandle();
        if(!web){
            SynthScanDiary::open();
            HWND diaryWin=SynthScanDiary::window();
            if(diaryWin&&plannerWin){
                if(GetParent(diaryWin)!=plannerWin){
                    SetWindowLongPtrW(diaryWin,GWL_STYLE,(GetWindowLongPtrW(diaryWin,GWL_STYLE)&~(WS_POPUP|WS_CAPTION|WS_THICKFRAME|WS_SYSMENU|WS_MINIMIZEBOX|WS_MAXIMIZEBOX))|WS_CHILD|WS_CLIPCHILDREN|WS_CLIPSIBLINGS);
                    SetWindowLongPtrW(diaryWin,GWL_EXSTYLE,(GetWindowLongPtrW(diaryWin,GWL_EXSTYLE)&~(WS_EX_APPWINDOW|WS_EX_TOOLWINDOW|WS_EX_TOPMOST|WS_EX_NOACTIVATE))|WS_EX_CONTROLPARENT);
                    SetParent(diaryWin,plannerWin);
                }
                RECT rc{};GetClientRect(plannerWin,&rc);
                float s=GetDpiForWindow(plannerWin)/96.0f;
                SetWindowPos(diaryWin,nullptr,0,int((880+70)*s),rc.right,int(810*s),SWP_NOZORDER|SWP_NOACTIVATE|SWP_SHOWWINDOW);
                ShowWindow(diaryWin,SW_SHOW);
            }
        }else if(HWND diaryWin=SynthScanDiary::window()){
            ShowWindow(diaryWin,SW_HIDE);
        }
        SynthPages::mount(plannerWin);
        SynthPages::scrollTo(0);
    }
    else if(value=="bookmarks"){
        if(SynthWebView::available())SynthCompanion::show(SynthHome::pageHost(),data,"bookmarks");
        else{SynthScanNav::open();SynthPages::mount(SynthScanNav::window());}
    }
    else if(value=="daylight"){
        if(SynthWebView::available()){
            SynthCompanion::show(SynthHome::pageHost(),data,value);
        }else if(IsWindow(SynthPages::daylightPage())){
            SynthPages::mount(SynthPages::daylightPage());
        }else{
            write(data/L"daylight_embed_request.json",obj({{"owner_pid",num(GetCurrentProcessId())},{"parent",num(double(reinterpret_cast<UINT_PTR>(SynthHome::pageHost())))},{"generation",num(SynthPages::generation())},{"at",num(epoch())}}));
            spawnPython(L"daylight_planner.py",{L"--embedded",L"--owner",std::to_wstring(GetCurrentProcessId())});
        }
    }else if(value=="hud_piracy"){
        if(SynthWebView::available()){
            SynthCompanion::show(SynthHome::pageHost(),data,value);
        }else{
            workspace(6);SynthPages::mount(panel,px(100));
        }
    }
    else if(value=="dismiss_refinery")command(obj({{"action",str("dismiss_refinery_notices")}}));
    else if(value=="toggle_hide_negative_rep")command(obj({{"action",str("toggle_hide_negative_rep")}}));
    else if(value=="clear_rep_filters")command(obj({{"action",str("clear_rep_filters")}}));
    else if(value.rfind("mute_rep:",0)==0)command(obj({{"action",str("mute_rep_entry")},{"rep_key",str(value.substr(9))}}));
    else if(value.rfind("hud_",0)==0){
        SynthPages::release(mining->windowHandle());
        setMode(value=="hud_finder"?4:value=="hud_missions"?2:value=="hud_hangars"?3:0);
        if(!mining->isOverlayMode())mining->toggleOverlayMode();
        setActivityExpanded(true);showHud(true);modeControls();
    }
}
HWND control(const wchar_t* cls,const wchar_t* label,DWORD style,int x,int y,int w,int h,int id){
    if(cls==std::wstring(L"BUTTON")&&(style&0xf)==BS_PUSHBUTTON)style|=BS_OWNERDRAW;
    HWND hwnd=CreateWindowExW(cls==std::wstring(L"EDIT")?WS_EX_CLIENTEDGE:0,cls,label,WS_CHILD|WS_VISIBLE|style,px(x),px(y),px(w),px(h),panel,reinterpret_cast<HMENU>(INT_PTR(id)),GetModuleHandleW(nullptr),nullptr);
    SetWindowTheme(hwnd,L"DarkMode_Explorer",nullptr);
    SendMessageW(hwnd,WM_SETFONT,reinterpret_cast<WPARAM>(font),TRUE);return hwnd;
}
void addRow(const Json& row){
    int index=int(visible.size());visible.push_back(row);
    auto name=wide(row.textOr("name"));LVITEMW item{};item.mask=LVIF_TEXT;item.iItem=index;item.pszText=name.data();
    if(currentTab==0){
        auto type=row.textOr("item_type");
        if(type.empty()){auto notes=row.textOr("detail");auto first=notes.find('\n');if(first!=std::string::npos){auto line=notes.substr(first+1,notes.find('\n',first+1)-first-1);auto separator=line.find(" · ");if(separator!=std::string::npos)type=line.substr(separator+4);}}
        item.mask|=LVIF_IMAGE;item.iImage=int(FinderItems::classify(row.textOr("kind"),row.textOr("category"),type,row.textOr("name"),row.textOr("item_record")));
    }
    ListView_InsertItem(listing,&item);
    auto k=wide(row.textOr("kind")),c=wide(row.textOr("category"));ListView_SetItemText(listing,index,1,k.data());ListView_SetItemText(listing,index,2,c.data());
    if(currentTab==2){const char* keys[]={"joined_local","left_local","kind","shard_id","name","duration","visit"};for(int col=0;col<7;col++){auto value=wide(row.textOr(keys[col]));ListView_SetItemText(listing,index,col,value.data());}}
}
void updateDirectoryCategories(){
    if(currentTab!=0||!category||!kind)return;
    auto prior=text(category),type=text(kind);std::set<std::string> cats;
    for(const auto& row:field(library,"rows").items){
        if(type!=L"All"&&type!=L"Favorites"&&wide(row.textOr("kind"))!=type)continue;
        if(type==L"Favorites"&&!favorites.count(row.textOr("id")))continue;
        cats.insert(row.textOr("category"));
    }
    SendMessageW(category,CB_RESETCONTENT,0,0);SendMessageW(category,CB_ADDSTRING,0,(LPARAM)L"All categories");
    for(auto& c:cats){auto value=wide(c);SendMessageW(category,CB_ADDSTRING,0,(LPARAM)value.c_str());}
    int found=int(SendMessageW(category,CB_FINDSTRINGEXACT,-1,(LPARAM)prior.c_str()));SendMessageW(category,CB_SETCURSEL,found>=0?found:0,0);
}
void listRows(){
    if(!listing)return;
    std::string prior=selected>=0&&selected<int(visible.size())?visible[selected].textOr("id"):"";
    // Save scroll position so a background state refresh doesn't snap the user
    // back to the top while they are reading further down the list.
    const int savedTop=ListView_GetTopIndex(listing);
    const int savedHoriz=GetScrollPos(listing,SB_HORZ);
    SendMessageW(listing,WM_SETREDRAW,FALSE,0);ListView_DeleteAllItems(listing);visible.clear();selected=-1;icon.reset();if(currentTab==0)EnableWindow(GetDlgItem(panel,210),FALSE);
    std::wstring query=lower(text(search)),type=text(kind),cat=text(category);
    size_t matched=0;
    std::vector<const Json*> candidates;
    auto append=[&](const Json& row){
        if(currentTab==0){auto name=wide(row.textOr("name"));if(name.empty()||std::all_of(name.begin(),name.end(),[](wchar_t c){return std::iswspace(c)!=0;}))return;}
        if(currentTab==0&&!relatedItemId.empty()&&row.textOr("item_id")!=relatedItemId)return;
        if(!query.empty()&&relatedItemId.empty()){auto hay=lower(wide(row.textOr("search",row.textOr("name")+" "+row.textOr("detail"))));std::wistringstream terms(query);std::wstring term;while(terms>>term)if(hay.find(term)==std::wstring::npos)return;}
        if(currentTab==0&&type==L"Favorites"&&!favorites.count(row.textOr("id")))return;
        if(currentTab==0&&type!=L"All"&&type!=L"Favorites"&&wide(row.textOr("kind"))!=type&&!(type==L"Item"&&row.textOr("kind")=="Component"))return;
        if(currentTab==0&&cat!=L"All categories"&&wide(row.textOr("category"))!=cat)return;
        ++matched;if(currentTab==0)candidates.push_back(&row);else addRow(row);
    };
    if(currentTab==0)for(auto& row:field(library,"rows").items)append(row);
    if(currentTab==1)for(auto& row:field(state,"plans").items)append(row);
    if(currentTab==2)for(auto& row:field(state,"session_rows").items)append(row);
    if(currentTab==3){
        Json legacy=read(data/L"legacy/blueprints_library.json");
        for(auto& item:legacy.members)append(obj({{"id",str(item.first)},{"name",str(item.second.textOr("name",item.first))},{"kind",str("Legacy ownership")},{"category",str("Needs review")},{"detail",str("Imported ownership record. Verify it still applies after game wipes before confirming.\n\n"+encode(item.second))}}));
        Json inbox=read(data/L"fabricator_scan_inbox.json");
        for(auto& item:inbox.members)append(obj({{"id",str(item.first)},{"name",str(item.second.textOr("name"))},{"kind",str("Screen observation")},{"category",str("Unconfirmed")},{"detail",str(encode(item.second))}}));
        Json inv=read(data/L"legacy/inventory.json");
        for(auto& item:field(inv,"totals").members)append(obj({{"id",str(item.first)},{"name",str(item.first)},{"kind",str("Legacy cargo")},{"category",str("Imported snapshot")},{"detail",str("Preserved legacy inventory total: "+encode(item.second)+" SCU. This is a saved record, not a current cargo scan.\n\n"+encode(inv))}}));
    }
    if(currentTab==0){
        if(directorySortColumn>=0){
            struct Entry {const Json* row;std::wstring key,name;};std::vector<Entry> ordered;
            const char* key=directorySortColumn==0?"name":directorySortColumn==1?"kind":"category";
            for(auto row:candidates)ordered.push_back({row,lower(wide(row->textOr(key))),lower(wide(row->textOr("name")))});
            std::stable_sort(ordered.begin(),ordered.end(),[](const Entry& a,const Entry& b){if(a.key!=b.key)return directorySortDescending?a.key>b.key:a.key<b.key;if(a.name!=b.name)return a.name<b.name;return a.row->textOr("id")<b.row->textOr("id");});
            candidates.clear();for(auto& entry:ordered)candidates.push_back(entry.row);
        }
        for(size_t i=0;i<std::min(size_t(300),candidates.size());++i)addRow(*candidates[i]);
    }
    SendMessageW(listing,WM_SETREDRAW,TRUE,0);InvalidateRect(listing,nullptr,TRUE);
    if(!visible.empty()){
        int index=0;bool foundPrior=false;for(int i=0;i<int(visible.size());i++)if(visible[i].textOr("id")==prior){index=i;foundPrior=true;break;}
        if(foundPrior){
            ListView_SetItemState(listing,index,LVIS_SELECTED|LVIS_FOCUSED,LVIS_SELECTED|LVIS_FOCUSED);ListView_EnsureVisible(listing,index,FALSE);
        } else {
            // No prior selection to anchor on. Restore the scroll position the
            // user had so a periodic state update doesn't snap them to the top.
            if(savedTop>0){
                const int newCount=ListView_GetItemCount(listing);
                const int clampedTop=std::min(savedTop,std::max(0,newCount-1));
                ListView_EnsureVisible(listing,std::min(clampedTop+ListView_GetCountPerPage(listing)-1,newCount-1),FALSE);
                ListView_EnsureVisible(listing,clampedTop,FALSE);
            }
        }
        if(savedHoriz!=0)ListView_Scroll(listing,savedHoriz-GetScrollPos(listing,SB_HORZ),0);
    }else{
        if(currentTab==0)SynthDirectoryCard::update(detail,obj({}),obj({}),false);else SetWindowTextW(detail,L"No matches. Change the search or filters.");directoryRowId.clear();directoryItemId.clear();directoryRequestId.clear();directoryText.clear();
    }
    if(currentTab==2){auto count=int(field(state,"session_log").numberOr("count"));auto offset=int(field(state,"session_log").numberOr("offset"));auto label=std::to_string(visible.empty()?0:offset+1)+"–"+std::to_string(offset+int(visible.size()))+" of "+std::to_string(count)+" visits · times UTC+08:00";SetDlgItemTextW(panel,227,wide(label).c_str());EnableWindow(GetDlgItem(panel,225),offset>0);EnableWindow(GetDlgItem(panel,226),offset+100<count);}
    SetWindowTextW(status,wide(std::to_string(visible.size())+" of "+std::to_string(matched)+" matches"+(matched>visible.size()?" · Narrow your search":"")+(currentTab==0?"":" · "+note)).c_str());
}
void renderDirectoryDetail(const Json& row){
    if(currentTab==0){SynthDirectoryCard::update(detail,row,directoryShops,favorites.count(row.textOr("id"))!=0);return;}
    std::string body=row.textOr("detail");
    if(currentTab==0&&row.textOr("kind")!="Blueprint"&&!row.textOr("item_id").empty())body=row.textOr("name")+"\n\n"+directoryText+"\n\n"+body;
    if(favorites.count(row.textOr("id")))body="★ Favorite\n\n"+body;
    std::wstring rendered=wide(body);for(size_t p=0;(p=rendered.find(L'\n',p))!=std::wstring::npos;p+=2)rendered.replace(p,1,L"\r\n");
    // Preserve the info-box scroll position when refreshing the same row in
    // the background so the user is not snapped back to the top while reading.
    const int savedLine=(detail&&row.textOr("id")==(selected>=0&&selected<int(visible.size())?visible[selected].textOr("id"):""))?
        int(SendMessageW(detail,EM_GETFIRSTVISIBLELINE,0,0)):0;
    SetWindowTextW(detail,rendered.c_str());
    if(savedLine>0)SendMessageW(detail,EM_LINESCROLL,0,savedLine);
}
void selection(){
    int i=ListView_GetNextItem(listing,-1,LVNI_SELECTED);if(i<0||i>=int(visible.size()))return;selected=i;
    const auto& row=visible[i];
    if(currentTab==0&&row.textOr("kind")!="Blueprint"&&!row.textOr("item_id").empty()){
        if(directoryRowId!=row.textOr("id")||directoryItemId!=row.textOr("item_id")){
            directoryRowId=row.textOr("id");directoryItemId=row.textOr("item_id");directoryRequestId=std::to_string(GetTickCount64())+":"+directoryRowId;
            directoryText="IN-GAME PURCHASE LOCATIONS — UEX Corp\nChecking shops in the background…";
            directoryShops=obj({{"loading",boolean(true)}});
            if(!testing)write(data/L"item_directory_request.json",obj({{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())},{"request_id",str(directoryRequestId)},{"row_id",str(directoryRowId)},{"item_id",field(row,"item_id")},{"item_name",field(row,"name")}}));
        }
    }else{directoryRowId.clear();directoryItemId.clear();directoryRequestId.clear();directoryText.clear();directoryShops=obj({});}
    renderDirectoryDetail(row);icon.reset();
    if(currentTab==0){EnableWindow(GetDlgItem(panel,210),TRUE);SetDlgItemTextW(panel,210,favorites.count(row.textOr("id"))?L"★ Remove favorite":L"☆ Add favorite");}
    if(currentTab==2&&editReminder&&GetFocus()!=editReminder)SetWindowTextW(editReminder,wide(row.textOr("notes")).c_str());
    auto path=row.textOr("icon");if(!path.empty())icon=std::make_unique<Gdiplus::Bitmap>(wide(path).c_str());
    InvalidateRect(panel,nullptr,FALSE);
}
void requestDirectoryShops(const Json& row){
    if(row.textOr("kind")!="Blueprint"&&!row.textOr("item_id").empty()){
        if(directoryRowId!=row.textOr("id")||directoryItemId!=row.textOr("item_id")){
            directoryRowId=row.textOr("id");directoryItemId=row.textOr("item_id");directoryRequestId=std::to_string(GetTickCount64())+":"+directoryRowId;
            directoryText="IN-GAME PURCHASE LOCATIONS — UEX Corp\nChecking shops in the background…";
            directoryShops=obj({{"loading",boolean(true)}});
            if(!testing)write(data/L"item_directory_request.json",obj({{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())},{"request_id",str(directoryRequestId)},{"row_id",str(directoryRowId)},{"item_id",field(row,"item_id")},{"item_name",field(row,"name")}}));
        }
    }else{directoryRowId.clear();directoryItemId.clear();directoryRequestId.clear();directoryText.clear();directoryShops=obj({});}
}
void openInDirectory(const std::wstring& queryText, const std::wstring& kindFilter){
    if(SynthWebView::available()){
        dirTab=(kindFilter==L"Ship"||kindFilter==L"Vehicle")?"vehicles":"items";
        auto& st=activeDirState(dirTab);
        st.query=utf8(queryText);
        st.kind=kindFilter.empty()?"All":utf8(kindFilter);
        st.category="All categories";
        st.manufacturer="All manufacturers";
        st.selectedId.clear();
        dirExternalSync=true;
        SynthHome::navigate("directory");
        SynthCompanion::nudgeRefresh();
        return;
    }
    SynthHome::navigate("directory");
    if(!search||!listing)return;
    relatedItemId.clear();
    if(kind){
        int kIdx=kindFilter.empty()?0:int(SendMessageW(kind,CB_FINDSTRINGEXACT,-1,(LPARAM)kindFilter.c_str()));
        SendMessageW(kind,CB_SETCURSEL,kIdx>=0?kIdx:0,0);
        updateDirectoryCategories();
    }
    if(category)SendMessageW(category,CB_SETCURSEL,0,0);
    SetWindowTextW(search,queryText.c_str());
    listRows();
    if(visible.empty()&&!queryText.empty()){
        if(kind)SendMessageW(kind,CB_SETCURSEL,0,0);
        updateDirectoryCategories();
        if(category)SendMessageW(category,CB_SETCURSEL,0,0);
        std::wstring clean=queryText;
        for(const wchar_t* tag:{L" (PYAM Exec)",L" PYAM Exec",L" Wikelo",L" Teach's Special"}){
            auto pos=clean.find(tag);
            if(pos!=std::wstring::npos){clean=clean.substr(0,pos);break;}
        }
        SetWindowTextW(search,clean.c_str());
        listRows();
    }
    if(!visible.empty()){
        ListView_SetItemState(listing,0,LVIS_SELECTED|LVIS_FOCUSED,LVIS_SELECTED|LVIS_FOCUSED);
        ListView_EnsureVisible(listing,0,FALSE);
        selection();
    }
}
LRESULT CALLBACK headerPaint(HWND hwnd,UINT message,WPARAM w,LPARAM l,UINT_PTR,DWORD_PTR){
    if(message==WM_ERASEBKGND)return TRUE;
    if(message==WM_PAINT||message==WM_PRINTCLIENT){
        PAINTSTRUCT ps{};HDC dc=message==WM_PAINT?BeginPaint(hwnd,&ps):reinterpret_cast<HDC>(w);
        RECT rc;GetClientRect(hwnd,&rc);FillRect(dc,&rc,card);SetBkMode(dc,TRANSPARENT);SetTextColor(dc,MUTED);SelectObject(dc,font);
        for(int i=0;i<Header_GetItemCount(hwnd);i++){
            RECT cell;Header_GetItemRect(hwnd,i,&cell);wchar_t label[200]{};HDITEMW item{};item.mask=HDI_TEXT;item.pszText=label;item.cchTextMax=200;Header_GetItem(hwnd,i,&item);
            int x=cell.right-px(13),y=(cell.top+cell.bottom)/2;cell.left+=px(8);if(currentTab==0)cell.right-=px(24);DrawTextW(dc,label,-1,&cell,DT_SINGLELINE|DT_VCENTER|DT_NOPREFIX|DT_END_ELLIPSIS);
            if(currentTab==0){HPEN pen=CreatePen(PS_SOLID,px(1),i==directorySortColumn?GOLD:MUTED);auto old=SelectObject(dc,pen);
                auto arrow=[&](int cy,bool down){MoveToEx(dc,x-px(4),cy+(down?-px(2):px(2)),nullptr);LineTo(dc,x,cy+(down?px(2):-px(2)));LineTo(dc,x+px(4),cy+(down?-px(2):px(2)));};
                if(i==directorySortColumn)arrow(y,directorySortDescending);else{arrow(y-px(4),false);arrow(y+px(4),true);}SelectObject(dc,old);DeleteObject(pen);
            }
        }
        if(message==WM_PAINT)EndPaint(hwnd,&ps);return 0;
    }
    return DefSubclassProc(hwnd,message,w,l);
}
void layoutDirectory(){
    if(!panel||!listing||!detail||!search||!kind||!category)return;
    RECT rect{};GetClientRect(panel,&rect);float scale=GetDpiForWindow(panel)/96.f;
    NativeRedraw::Layout pending(panel);
    if(currentTab==2){
        auto layout=WorkspaceLayout::history(int(rect.right/scale),int(rect.bottom/scale));
        auto move=[&](int id,const WorkspaceLayout::Box& b){if(HWND h=GetDlgItem(panel,id))pending.place(h,int(b.x*scale),int(b.y*scale),int(b.width*scale),int(b.height*scale));};
        int filters[]{201,202,203,221,222};for(int i=0;i<5;i++){move(filters[i],layout.filters[i]);move(228+i,layout.labels[i]);}
        move(204,layout.results);move(225,layout.previous);move(226,layout.next);move(227,layout.count);move(205,layout.detail);
        move(223,layout.csv);move(224,layout.json);move(233,layout.timezone);move(220,layout.notes);move(219,layout.saveNote);
        move(215,layout.name);move(216,layout.nameButton);move(217,layout.minutes);move(218,layout.cooldown);move(200,layout.status);
        pending.apply();
        int base[]{160,160,85,65,140,90,150},weights[]{18,18,10,6,22,10,16};int total=0;for(int w:base)total+=w;
        int extra=std::max(0,int(layout.results.width*scale)-GetSystemMetrics(SM_CXVSCROLL)-int(total*scale));
        for(int i=0;i<7;i++)ListView_SetColumnWidth(listing,i,int(base[i]*scale)+extra*weights[i]/100);
        return;
    }
    if(currentTab!=0&&currentTab!=1&&currentTab!=3)return;
    auto layout=FinderLayout::calculate(int(rect.right/scale),int(rect.bottom/scale));
    auto move=[&](HWND child,const FinderLayout::Box& box){if(child)pending.place(child,int(box.x*scale),int(box.y*scale),int(box.width*scale),int(box.height*scale));};
    move(search,layout.query);move(kind,layout.type);move(category,layout.category);move(listing,layout.results);move(detail,layout.details);
    int available=int(layout.results.width*scale)-GetSystemMetrics(SM_CXVSCROLL);
    ListView_SetColumnWidth(listing,0,available*54/100);ListView_SetColumnWidth(listing,1,available*18/100);ListView_SetColumnWidth(listing,2,available*28/100);
    move(GetDlgItem(panel,210),{20,layout.actions,196,32});
    move(GetDlgItem(panel,212),{20,layout.actions,260,32});
    move(GetDlgItem(panel,213),{20,layout.actions,300,32});move(GetDlgItem(panel,214),{340,layout.actions,250,32});
    move(status,{20,layout.footer,int(rect.right/scale)-40,22});
    pending.apply();
}
void rebuild(int tab){
    const auto& release=releaseConfig();
    if(!HudModules::workspaceAvailable(release,tab,SynthEdition::screenReading))return;
    struct RedrawScope {
        HWND hwnd;bool active;
        RedrawScope(HWND h):hwnd(h),active(h&&IsWindowVisible(h)){if(active)SendMessageW(hwnd,WM_SETREDRAW,FALSE,0);}
        ~RedrawScope(){if(active){SendMessageW(hwnd,WM_SETREDRAW,TRUE,0);RedrawWindow(hwnd,nullptr,nullptr,RDW_INVALIDATE|RDW_NOERASE|RDW_ALLCHILDREN);}}
    } redrawScope(panel);
    currentTab=tab;selected=-1;icon.reset();relatedItemId.clear();
    HWND child=GetWindow(panel,GW_CHILD);while(child){HWND next=GetWindow(child,GW_HWNDNEXT);SetWindowLongPtrW(child,GWL_STYLE,GetWindowLongPtrW(child,GWL_STYLE)&~WS_VISIBLE);DestroyWindow(child);child=next;}
    if(directoryIcons){ImageList_Destroy(directoryIcons);directoryIcons=nullptr;}
    listing=detail=search=kind=category=nullptr;keyEditing=false;applyHotkey();
    const wchar_t* names[]={L"Item directory",L"Material picker",L"Server log",L"Review & imports",L"Startup & HUD"};
    std::vector<int> tabs;for(int i=0;i<5;i++)if(HudModules::workspaceAvailable(release,i,SynthEdition::screenReading))tabs.push_back(i);
    int tabWidth=(824-8*std::max(0,int(tabs.size())-1))/std::max(1,int(tabs.size()));
    for(size_t at=0;at<tabs.size();++at)control(L"BUTTON",names[tabs[at]],BS_PUSHBUTTON,18+int(at)*(tabWidth+8),62,tabWidth,30,100+tabs[at]);
    status=control(L"STATIC",L"",SS_LEFT,20,596,816,45,200);
    if(tab==7){
        control(L"BUTTON",L"‹ Settings",BS_PUSHBUTTON|WS_TABSTOP,28,110,132,30,356);
        control(L"STATIC",L"HUD shortcuts",SS_LEFT,180,114,640,30,0);
        control(L"BUTTON",L"Enable HUD shortcuts",BS_AUTOCHECKBOX|WS_TABSTOP,28,166,370,30,350);SendDlgItemMessageW(panel,350,BM_SETCHECK,hudKeys.enabled?BST_CHECKED:BST_UNCHECKED,0);
        control(L"BUTTON",L"Only while game / HUD is focused",BS_AUTOCHECKBOX|WS_TABSTOP,430,166,400,30,351);SendDlgItemMessageW(panel,351,BM_SETCHECK,hudKeys.gameOnly?BST_CHECKED:BST_UNCHECKED,0);
        control(L"STATIC",L"Show / hide HUD",SS_LEFT,28,225,340,24,0);control(L"STATIC",L"Next HUD tab",SS_LEFT,430,225,340,24,0);
        editedKeys[0]=hudKeys.toggle;editedKeys[1]=hudKeys.cycle;
        for(int i=0;i<2;++i){auto edit=control(L"EDIT",HudHotkeys::label(editedKeys[i]).c_str(),ES_READONLY|WS_TABSTOP,28+i*402,254,340,32,352+i);SetWindowSubclass(edit,shortcutEdit,1,i);}
        control(L"STATIC",L"Click a field, then press your shortcut. Esc cancels; Backspace clears.\r\nUse a spare function key, or a combination with Ctrl/Alt.",SS_LEFT,28,303,790,48,0);
        control(L"BUTTON",L"Save shortcuts",BS_PUSHBUTTON|WS_TABSTOP,28,370,220,34,354);control(L"BUTTON",L"Use F23 / F24",BS_PUSHBUTTON|WS_TABSTOP,268,370,220,34,355);
        control(L"STATIC",L"G502 X in G HUB: G8 → F23 (toggle), G7 → F24 (next tab).\r\nAssociate the profile with StarCitizen.exe, not just the launcher.\r\nCycle: Mining → Piracy → Missions → Hangars → Finder.\r\nCycling a hidden HUD keeps it hidden. No game input is sent.",SS_LEFT,28,433,790,120,0);
        SetWindowTextW(status,hotkeyStatus().c_str());return;
    }
    if(tab==5){
        SetWindowTextW(status,L"Settings are saved immediately.");
        auto prefs=read(data/L"contract_share_preferences.json");
        const wchar_t* labels[]={L"Automatically accept shared contracts",L"Automatically accept party invitations",L"Automatically accept friend requests",L"Hide global chat after joining (F12)",L"Hide alerts on the status HUD (remove ALERTS & popups)"};
        const char* keys[]={"enabled","party_enabled","friend_enabled","hide_global_chat","hide_hud_alerts"};
        const int ids[]={330,331,332,333,337};
        control(L"STATIC",L"AUTOMATIC SYNTHSCAN LAUNCH",SS_LEFT,28,116,770,22,0);
        const auto launchMode=autoLaunchMode();
        const wchar_t* launchLabels[]={L"With RSI Launcher",L"With Star Citizen",L"Never"};
        const int launchIds[]={370,371,372};
        for(int i=0;i<3;++i){
            const DWORD style=BS_AUTORADIOBUTTON|WS_TABSTOP|(i==0?WS_GROUP:0);
            control(L"BUTTON",launchLabels[i],style,28+i*260,143,250,28,launchIds[i]);
            SendDlgItemMessageW(panel,launchIds[i],BM_SETCHECK,
                ((i==0&&launchMode=="launcher")||(i==1&&launchMode=="game")||(i==2&&launchMode=="off"))?BST_CHECKED:BST_UNCHECKED,0);
        }
        control(L"STATIC",L"Launcher mode runs a small helper while the launcher is open, waits for the game, then exits after the game closes.",SS_LEFT,28,172,790,22,0);
        control(L"STATIC",L"Choose automatic request acceptance, on-join actions, and status HUD alerts.",SS_LEFT,28,202,770,26,0);
        for(int i=0;i<5;++i){control(L"BUTTON",labels[i],BS_AUTOCHECKBOX|WS_TABSTOP,28,238+i*38,760,30,ids[i]);SendDlgItemMessageW(panel,ids[i],BM_SETCHECK,flag(prefs,keys[i],false)?BST_CHECKED:BST_UNCHECKED,0);}
        control(L"STATIC",L"Keep Star Citizen focused. Game menus can block the accept key; SynthScan retries while the request is still active.\r\nGlobal chat: presses F12 once after loading finishes, only with the game focused. Applies to future joins; keep the chat toggle bound to F12.\r\nStatus HUD alerts: removes the ALERTS counter and sliding toast banners from the top game overlay.",SS_LEFT,28,438,770,112,0);
        return;
    }
    if(tab==6){
        SetWindowTextW(status,L"Manual wait timer. Population observations do not confirm an interdiction.");
        control(L"BUTTON",L"Start / pause wait",BS_PUSHBUTTON,28,532,200,34,334);
        control(L"BUTTON",L"Clear wait",BS_PUSHBUTTON,248,532,170,34,335);
        return;
    }
    if(tab==4){
        const auto& release=releaseConfig();
        auto feature=[&](const char* name){return HudModules::installed(release,name,SynthEdition::screenReading);};
        const bool activity=!availableHudModes().empty();
        int y=122;
        auto check=[&](const wchar_t* label,int id,bool value){auto h=control(L"BUTTON",label,BS_AUTOCHECKBOX,28,y,790,28,id);SendMessageW(h,BM_SETCHECK,value?BST_CHECKED:BST_UNCHECKED,0);y+=36;return h;};
        autoCheck=control(L"BUTTON",L"Choose automatic launch in Automations",BS_PUSHBUTTON,28,y,390,30,301);y+=38;
        scanCheck=feature("mining_recognition")&&feature("mining_tools")?check(L"Start mining scans automatically with the game",302,scanOnLaunch):nullptr;
        hudCheck=activity?check(L"Show activity HUD",303,hudVisible):nullptr;
        sessionCheck=feature("server_hud")?check(L"Show the in-game session rail",304,showSession):nullptr;
        if(feature("piracy"))check(L"Snare Watch: sound + banner for logged interdiction reports",311,snareAlerts);
        if(activity)control(L"BUTTON",L"HUD keyboard / mouse shortcuts",BS_PUSHBUTTON,28,y,390,28,340);
        control(L"BUTTON",L"Privacy & capture",BS_PUSHBUTTON,activity?432:28,y,396,28,341);y+=40;
        control(L"BUTTON",L"Save startup & HUD settings",BS_PUSHBUTTON,28,y,300,34,306);
        control(L"BUTTON",L"Feature modules",BS_PUSHBUTTON|WS_TABSTOP,344,y,300,34,342);
        y+=46;
        if(feature("server_hud")){
            control(L"BUTTON",L"Enable auto FPS & Net RTT (1-time setup)",BS_PUSHBUTTON,28,y,390,30,309);
            control(L"BUTTON",L"Start telemetry helper · this session",BS_PUSHBUTTON,432,y,396,30,310);y+=42;
        }
        {
            std::string existingKey=SCMiner::UexKey::load();
            std::wstring uexStatus=L"UEX Corp Account (Server HUD alerts, market & refinery): ";
            if(!existingKey.empty()&&existingKey.size()>=4){
                uexStatus+=L"Connected (\u2026"+wide(existingKey.substr(existingKey.size()-4))+L")";
            }else{
                uexStatus+=L"Not connected";
            }
            control(L"STATIC",uexStatus.c_str(),SS_LEFT,28,y,790,22,360);y+=24;
            HWND uexEdit=control(L"EDIT",L"",ES_AUTOHSCROLL|ES_PASSWORD|WS_TABSTOP,28,y,452,30,361);
            SendMessageW(uexEdit,EM_SETCUEBANNER,TRUE,reinterpret_cast<LPARAM>(L"Paste 40-char UEX Secret Key (uexcorp.space/api/my-apps)"));
            control(L"BUTTON",L"Connect UEX",BS_PUSHBUTTON|WS_TABSTOP,492,y,162,30,362);
            control(L"BUTTON",L"Disconnect",BS_PUSHBUTTON|WS_TABSTOP,666,y,162,30,363);
            y+=40;
        }
        auto watcher=read(data/L"watcher_status.json");
        std::wstring explanation=L"Startup changes apply when you save. ";
        if(activity)explanation+=L"HUD shortcuts can be customized above. ";
        explanation+=wide(watcher.textOr("error"));
        if(feature("piracy"))explanation+=L"\r\nSnare Watch uses crime reports; unmonitored or friendly catches may be silent.";
        if(feature("server_hud"))explanation+=L"\r\nPlayer FPS and network timing use the permission buttons above. Timing helpers stop when SynthScan closes.";
        control(L"STATIC",explanation.c_str(),SS_LEFT,28,y,790,88,0);
        return;
    }
    search=control(L"EDIT",L"",ES_AUTOHSCROLL,20,112,tab==2?260:370,28,201);
    SendMessageW(search,EM_SETCUEBANNER,TRUE,reinterpret_cast<LPARAM>(tab==2?L"Search time, shard, name or notes":L"Search items, blueprints or mission rewards"));
    kind=control(L"COMBOBOX",L"",CBS_DROPDOWNLIST|WS_VSCROLL,tab==2?295:405,112,tab==2?170:160,200,202);
    if(tab==2){control(L"STATIC",L"Search name, shard, time or notes",SS_LEFT,20,112,260,20,228);control(L"STATIC",L"Region",SS_LEFT,295,112,170,20,229);category=control(L"EDIT",L"",ES_AUTOHSCROLL,480,134,145,30,203);control(L"EDIT",L"",ES_AUTOHSCROLL,640,134,145,30,221);control(L"BUTTON",L"Filter",BS_PUSHBUTTON,795,134,64,30,222);control(L"STATIC",L"From date",SS_LEFT,480,112,145,20,230);control(L"STATIC",L"Through date",SS_LEFT,640,112,145,20,231);SendMessageW(category,EM_SETCUEBANNER,TRUE,(LPARAM)L"YYYY-MM-DD");SendDlgItemMessageW(panel,221,EM_SETCUEBANNER,TRUE,(LPARAM)L"YYYY-MM-DD");}
    else category=control(L"COMBOBOX",L"",CBS_DROPDOWNLIST|WS_VSCROLL,580,112,260,250,203);
    if(tab==0){
        for(auto value:{L"All",L"Blueprint",L"Item",L"Material",L"Component",L"Ship",L"Vehicle",L"Favorites"})SendMessageW(kind,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(value));
        std::set<std::string> cats;for(auto& row:field(library,"rows").items)cats.insert(row.textOr("category"));
        SendMessageW(category,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(L"All categories"));
        for(auto& value:cats){auto w=wide(value);SendMessageW(category,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(w.c_str()));}
    }else if(tab==1){
        for(auto value:{L"Ship",L"ROC",L"Hand",L"All"})SendMessageW(kind,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(value));
        for(auto value:{L"All",L"Stanton",L"Pyro",L"Nyx"})SendMessageW(category,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(value));
        SetWindowTextW(search,L"Taranite");
    }else if(tab==2){SendMessageW(kind,CB_ADDSTRING,0,(LPARAM)L"All regions");for(auto& value:field(field(state,"session_log"),"regions").items){auto region=wide(value.text);SendMessageW(kind,CB_ADDSTRING,0,(LPARAM)region.c_str());}}else{
        SendMessageW(kind,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(L"All"));
        SendMessageW(category,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(L"All categories"));
    }
    SendMessageW(kind,CB_SETCURSEL,0,0);if(tab!=2)SendMessageW(category,CB_SETCURSEL,0,0);else{const auto& f=field(field(state,"session_log"),"filters");SetWindowTextW(search,wide(f.textOr("query")).c_str());SetWindowTextW(category,wide(f.textOr("date_from")).c_str());SetDlgItemTextW(panel,221,wide(f.textOr("date_to")).c_str());auto region=wide(f.textOr("region"));int found=int(SendMessageW(kind,CB_FINDSTRINGEXACT,-1,(LPARAM)region.c_str()));if(found>=0)SendMessageW(kind,CB_SETCURSEL,found,0);}
    listing=control(WC_LISTVIEWW,L"",LVS_REPORT|LVS_SINGLESEL|LVS_SHOWSELALWAYS|LVS_SHAREIMAGELISTS|WS_TABSTOP,20,155,820,tab==2?155:188,204);
    if(tab==0){directoryIcons=SynthItemIcons::create(GetDpiForWindow(panel));ListView_SetImageList(listing,directoryIcons,LVSIL_SMALL);}
    ListView_SetExtendedListViewStyle(listing,LVS_EX_FULLROWSELECT|LVS_EX_DOUBLEBUFFER);ListView_SetBkColor(listing,CARD);ListView_SetTextBkColor(listing,CARD);ListView_SetTextColor(listing,TEXT);
    SetWindowSubclass(ListView_GetHeader(listing),headerPaint,1,0);
    const wchar_t* columns[]={L"Name",L"Type / weight",L"Category / region"};
    const wchar_t* sessionColumns[]={L"Joined",L"Left / observed",L"Region",L"Shard",L"Shard label",L"Duration",L"Visit"};int sessionWidths[]={160,160,85,65,130,85,100};
    for(int i=0;i<(tab==2?7:3);i++){LVCOLUMNW c{};c.mask=LVCF_TEXT|LVCF_WIDTH;c.pszText=const_cast<wchar_t*>(tab==2?sessionColumns[i]:columns[i]);c.cx=px(tab==2?sessionWidths[i]:(i==0?390:200));ListView_InsertColumn(listing,i,&c);}
    detail=tab==0?SynthDirectoryCard::create(panel,205,px(20),px(355),px(820),px(184)):control(L"EDIT",L"Select an entry",ES_MULTILINE|ES_READONLY|ES_AUTOVSCROLL|WS_VSCROLL,100,355,740,184,205);
    if(tab==0){control(L"BUTTON",L"☆ Add favorite",BS_PUSHBUTTON,20,551,190,30,210);EnableWindow(GetDlgItem(panel,210),FALSE);}
    if(tab==1)control(L"BUTTON",L"Find mining destinations",BS_PUSHBUTTON,20,551,240,30,212);
    if(tab==2){
        control(L"BUTTON",L"Previous visits",BS_PUSHBUTTON,20,319,130,26,225);control(L"BUTTON",L"Next visits",BS_PUSHBUTTON,160,319,130,26,226);control(L"STATIC",L"",SS_LEFT,310,323,530,22,227);
        control(L"BUTTON",L"CSV…",BS_PUSHBUTTON,20,355,70,30,223);control(L"BUTTON",L"JSON…",BS_PUSHBUTTON,20,395,70,30,224);control(L"STATIC",L"Times:\r\nUTC+08",SS_LEFT,20,435,75,45,233);
        MoveWindow(detail,px(100),px(355),px(740),px(102),TRUE);
        editReminder=control(L"EDIT",L"",ES_MULTILINE|ES_AUTOVSCROLL|WS_VSCROLL,100,468,550,65,220);
        control(L"BUTTON",L"Save session note",BS_PUSHBUTTON,660,468,180,30,219);
        editName=control(L"EDIT",L"",ES_AUTOHSCROLL,20,551,300,28,215);
        SendMessageW(editName,EM_SETCUEBANNER,TRUE,reinterpret_cast<LPARAM>(L"Shard name or reminder label"));
        control(L"BUTTON",L"Name current shard",BS_PUSHBUTTON,332,551,170,28,216);
        editMinutes=control(L"EDIT",L"60",ES_NUMBER|ES_AUTOHSCROLL,514,551,60,28,217);
        control(L"BUTTON",L"Current shard cooldown (min)",BS_PUSHBUTTON,586,551,250,28,218);
    }
    if(tab==3){control(L"BUTTON",L"Confirm selected blueprint owned",BS_PUSHBUTTON,20,551,300,30,213);}
    listRows();layoutDirectory();
}
void saveOptions(){
    if(scanCheck)scanOnLaunch=SendMessageW(scanCheck,BM_GETCHECK,0,0)==BST_CHECKED;
    if(sessionCheck)showSession=SendMessageW(sessionCheck,BM_GETCHECK,0,0)==BST_CHECKED;
    if(GetDlgItem(panel,311))snareAlerts=SendDlgItemMessageW(panel,311,BM_GETCHECK,0,0)==BST_CHECKED;
    bool wantHud=hudCheck?SendMessageW(hudCheck,BM_GETCHECK,0,0)==BST_CHECKED:hudVisible;
    showHud(wantHud);applyHotkey();saveSettings();
    note="Startup & HUD settings saved.";
    InvalidateRect(mining->windowHandle(),nullptr,FALSE);SetWindowTextW(status,wide(note).c_str());
}
void handleAction(int id){
    if(!SynthEdition::screenReading&&id==214){note="Screen reading is not installed in Standard.";return;}
    if(currentTab==4&&id==301){rebuild(5);return;}
    if(currentTab==4&&id==342){if(testing)command(obj({{"action",str("modules")}}));else spawnPython(L"module_ui.py",{});return;}
    if(currentTab==4&&(id==362||id==363)){
        if(id==362){
            std::string key=utf8(text(GetDlgItem(panel,361)));
            key.erase(std::remove_if(key.begin(),key.end(),[](unsigned char c){return std::isspace(c)!=0;}),key.end());
            if(!SCMiner::UexReports::keyLooksRight(key)){
                SetWindowTextW(status,L"Enter a valid 40-character UEX Secret Key from uexcorp.space/api/my-apps.");
                return;
            }
            if(mining)mining->triggerUexAccount(1,key);
            else SCMiner::UexKey::save(key);
            SetDlgItemTextW(panel,361,L"");
            std::wstring lbl=L"UEX Corp Account (Server HUD alerts, market & refinery): Connected (\u2026"+wide(key.substr(key.size()-4))+L")";
            SetDlgItemTextW(panel,360,lbl.c_str());
            SetWindowTextW(status,L"UEX account connected and encrypted locally. Server HUD UEX alerts are now active.");
        }else{
            if(mining)mining->triggerUexAccount(2,"");
            else SCMiner::UexKey::forget();
            SetDlgItemTextW(panel,361,L"");
            SetDlgItemTextW(panel,360,L"UEX Corp Account (Server HUD alerts, market & refinery): Not connected");
            SetWindowTextW(status,L"UEX account disconnected.");
        }
        return;
    }
    if(id==341){SynthPrivacy::show(SynthHome::pageHost(),data);return;}
    if(id==340){rebuild(7);return;}
    if(currentTab==7&&id==356){rebuild(4);return;}
    if(currentTab==7&&id==355){editedKeys[0]={VK_F23,0};editedKeys[1]={VK_F24,0};SetDlgItemTextW(panel,352,L"F23");SetDlgItemTextW(panel,353,L"F24");SendDlgItemMessageW(panel,351,BM_SETCHECK,BST_CHECKED,0);SetWindowTextW(status,L"Recommended keys loaded. Save to apply.");return;}
    if(currentTab==7&&id==354){
        auto candidate=hudKeys;candidate.enabled=SendDlgItemMessageW(panel,350,BM_GETCHECK,0,0)==BST_CHECKED;candidate.gameOnly=SendDlgItemMessageW(panel,351,BM_GETCHECK,0,0)==BST_CHECKED;candidate.toggle=editedKeys[0];candidate.cycle=editedKeys[1];auto error=HudHotkeys::error(candidate);
        if(!error.empty()){SetWindowTextW(status,wide(error).c_str());return;}
        if(!write(data/L"hud_hotkeys.json",HudHotkeys::encodeConfig(candidate))){SetWindowTextW(status,L"Could not save shortcuts; previous settings retained.");return;}
        hudKeys=candidate;keyError.clear();hudKeyGate=HudHotkeys::Gate{};hudKeyGate.suppressedUntil=GetTickCount64()+250;resetHotkeyRegistration();SetWindowTextW(status,hotkeyStatus().c_str());return;
    }

    if(currentTab==5&&((id>=330&&id<=333)||id==337)){
        const char* keys[]={"enabled","party_enabled","friend_enabled","hide_global_chat","hide_hud_alerts"};
        const int ids[]={330,331,332,333,337};
        Json changed=obj({});
        for(int i=0;i<5;++i)changed.members.push_back({keys[i],boolean(SendDlgItemMessageW(panel,ids[i],BM_GETCHECK,0,0)==BST_CHECKED)});
        if(!write(data/L"contract_share_preferences.json",changed))SetWindowTextW(status,L"Could not save automations settings.");
        else SetWindowTextW(status,L"Saved. The background watcher applies this setting immediately.");
        return;
    }
    if(currentTab==5&&id>=370&&id<=372){
        const wchar_t* mode=id==370?L"launcher":id==371?L"game":L"off";
        if(testing){SetWindowTextW(status,L"Automatic launch choice selected for this test session.");return;}
        if(controlProcess){SetWindowTextW(status,L"A Windows setup action is already running.");return;}
        if(!spawnPython(L"native_control.py",{L"--auto-launch-mode",mode},&controlProcess)){
            SetWindowTextW(status,L"Could not start the automatic launch setup helper.");return;
        }
        controlCompleted="Automatic launch setting updated.";
        SetWindowTextW(status,L"Updating the Windows process trigger…");return;
    }
    if(currentTab==6&&(id==334||id==335)){
        write(data/L"piracy_command.json",obj({{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())},{"action",str(id==335?"reset_wait":"toggle_wait")}}));return;
    }

    if(id==222||id==223||id==224||id==225||id==226){Json c=obj({{"action",str(id==223||id==224?"session_export":"session_view")},{"query",str(utf8(text(search)))},{"region",str(SendMessageW(kind,CB_GETCURSEL,0,0)>0?utf8(text(kind)):"")},{"date_from",str(utf8(text(category)))},{"date_to",str(utf8(text(GetDlgItem(panel,221))))}});if(id==225||id==226)c.members.push_back({"offset",num(std::max(0.,field(state,"session_log").numberOr("offset")+(id==225?-100:100)))});if(id==223||id==224){if(testing)return;wchar_t path[32768]{};wcscpy_s(path,id==223?L"SynthScan server history.csv":L"SynthScan server history.json");OPENFILENAMEW f{sizeof(f)};f.hwndOwner=panel;f.lpstrFile=path;f.nMaxFile=32768;f.lpstrDefExt=id==223?L"csv":L"json";f.lpstrFilter=id==223?L"CSV file\0*.csv\0":L"JSON file\0*.json\0";f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST;if(!GetSaveFileNameW(&f))return;c.members.push_back({"path",str(utf8(path))});c.members.push_back({"format",str(id==223?"csv":"json")});}command(c);return;}
    if(id>=100&&id<105){rebuild(id-100);return;}
    if(id==306){saveOptions();return;}
    if(id==309){
        if(testing)return;
        if(controlProcess){SetWindowTextW(status,L"A helper action is already running.");return;}
        controlCompleted="Automatic FPS & Network RTT setup requested.";
        if(!spawnPython(L"native_control.py",{L"--setup-telemetry",std::to_wstring(GetCurrentProcessId())},&controlProcess))note="Could not start the automatic telemetry setup helper.";
        else note="Windows will ask once to enable automatic FPS & Network RTT telemetry.";
        SetWindowTextW(status,wide(note).c_str());return;
    }
    if(id==310){
        if(testing)return;
        if(controlProcess){SetWindowTextW(status,L"A helper action is already running.");return;}
        controlCompleted="Telemetry helper requested. FPS & Net RTT appear when Star Citizen is active.";
        if(!spawnPython(L"native_control.py",{L"--telemetry",std::to_wstring(GetCurrentProcessId())},&controlProcess))note="Could not start the telemetry helper.";
        else note="Starting Windows FPS & Network RTT telemetry helper…";
        SetWindowTextW(status,wide(note).c_str());return;
    }
    if(id==210&&selected>=0){auto key=visible[selected].textOr("id");if(favorites.count(key))favorites.erase(key);else favorites.insert(key);Json list=arr();for(auto& key:favorites)list.items.push_back(str(key));write(data/L"workspace_favorites.json",list);selection();return;}

    if(id==212){command(obj({{"action",str("plan")},{"targets",str(utf8(text(search)))},{"family",str(utf8(text(kind)))},{"system",str(utf8(text(category)))}}));return;}
    if(id==213&&selected>=0){auto row=visible[selected];if(row.textOr("kind")=="Legacy cargo"){note="Cargo is a saved snapshot; this button confirms blueprints only.";}
        else if(confirmOwned&&confirmOwned(row.textOr("name")))note="Blueprint confirmed in the native library.";else note="No unambiguous native blueprint match; original record kept for review.";
        SetWindowTextW(status,wide(note).c_str());return;}
    if(id==216){command(obj({{"action",str("name")},{"name",str(utf8(text(editName)))}}));return;}
    if(id==218){double minutes=std::wcstod(text(editMinutes).c_str(),nullptr);command(obj({{"action",str("cooldown")},{"label",str(utf8(text(editName)))},{"minutes",num(minutes)}}));return;}
    if(id==219&&selected>=0){command(obj({{"action",str("session_note")},{"session_id",field(visible[selected],"id")},{"text",str(utf8(text(editReminder)))}}));return;}
}
void paintPanel(HWND hwnd,HDC dc){RECT rc;GetClientRect(hwnd,&rc);FillRect(dc,&rc,background);SetBkMode(dc,TRANSPARENT);SelectObject(dc,titleFont);SetTextColor(dc,GOLD);TextOutW(dc,px(20),px(20),L"SynthScan workspace",19);if(currentTab==6){Gdiplus::Graphics g(dc);g.TranslateTransform(float(px(20)),float(px(112)));drawPiracy(g,float(px(816)),float(px(400)),float(px(100))/100.f);}if(icon&&icon->GetLastStatus()==Gdiplus::Ok){Gdiplus::Graphics g(dc);g.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBicubic);g.DrawImage(icon.get(),px(20),px(365),px(64),px(64));}}
LRESULT CALLBACK panelProc(HWND hwnd,UINT message,WPARAM w,LPARAM l){
    switch(message){
    case WM_SIZE:layoutDirectory();return 0;
    case WM_COMMAND:{int id=LOWORD(w),code=HIWORD(w);if((id==201&&code==EN_CHANGE)||(id==202&&code==CBN_SELCHANGE)||(id==203&&code==CBN_SELCHANGE)){relatedItemId.clear();if(currentTab==0&&id==202)updateDirectoryCategories();if(currentTab==0||currentTab==2||currentTab==3)SetTimer(hwnd,2,180,nullptr);return 0;}handleAction(id);return 0;}
    case WM_TIMER:if(w==2){KillTimer(hwnd,2);listRows();}return 0;
    case WM_NOTIFY:{
        auto header=reinterpret_cast<NMHDR*>(l);
        if(currentTab==0&&header->hwndFrom==listing&&header->code==LVN_COLUMNCLICK){auto column=reinterpret_cast<NMLISTVIEW*>(l)->iSubItem;if(column>=0&&column<3){directorySortDescending=column==directorySortColumn?!directorySortDescending:false;directorySortColumn=column;listRows();InvalidateRect(ListView_GetHeader(listing),nullptr,FALSE);}return 0;}
        if(header->hwndFrom==listing&&header->code==LVN_ITEMCHANGED)selection();
        if(header->hwndFrom==listing&&header->code==NM_CUSTOMDRAW){auto draw=reinterpret_cast<NMLVCUSTOMDRAW*>(l);if(draw->nmcd.dwDrawStage==CDDS_PREPAINT)return CDRF_NOTIFYITEMDRAW;if(draw->nmcd.dwDrawStage==CDDS_ITEMPREPAINT){bool chosen=(ListView_GetItemState(listing,int(draw->nmcd.dwItemSpec),LVIS_SELECTED)&LVIS_SELECTED)!=0;draw->clrText=TEXT;draw->clrTextBk=chosen?RGB(25,58,82):CARD;draw->nmcd.uItemState&=~CDIS_SELECTED;return CDRF_NEWFONT;}}
        return 0;
    }
    case WM_CLOSE:ShowWindow(hwnd,SW_HIDE);return 0;
    case WM_DRAWITEM:{
        auto item=reinterpret_cast<DRAWITEMSTRUCT*>(l);
        if(item->CtlType!=ODT_BUTTON)break;
        HDC dc=item->hDC;RECT rc=item->rcItem;FillRect(dc,&rc,card);
        HPEN pen=CreatePen(PS_SOLID,1,(item->itemState&ODS_SELECTED)?GOLD:RGB(65,74,88));auto oldPen=SelectObject(dc,pen);auto oldBrush=SelectObject(dc,GetStockObject(NULL_BRUSH));
        RoundRect(dc,rc.left,rc.top,rc.right,rc.bottom,px(6),px(6));SelectObject(dc,oldBrush);SelectObject(dc,oldPen);DeleteObject(pen);
        SetBkMode(dc,TRANSPARENT);SetTextColor(dc,TEXT);SelectObject(dc,font);auto label=text(item->hwndItem);DrawTextW(dc,label.c_str(),-1,&rc,DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX);
        if(item->itemState&ODS_FOCUS){InflateRect(&rc,-4,-4);DrawFocusRect(dc,&rc);}return TRUE;
    }
    case WM_CTLCOLORBTN:case WM_CTLCOLORLISTBOX:case WM_CTLCOLORSTATIC:case WM_CTLCOLOREDIT:{HDC dc=reinterpret_cast<HDC>(w);SetTextColor(dc,TEXT);SetBkColor(dc,message==WM_CTLCOLOREDIT?CARD:BG);return reinterpret_cast<LRESULT>(message==WM_CTLCOLOREDIT?card:background);}
    case WM_ERASEBKGND:return 1;
    case WM_PAINT:{PAINTSTRUCT ps;HDC dc=BeginPaint(hwnd,&ps);paintPanel(hwnd,dc);EndPaint(hwnd,&ps);return 0;}
    case WM_PRINTCLIENT:paintPanel(hwnd,reinterpret_cast<HDC>(w));return 0;
    }
    return DefWindowProcW(hwnd,message,w,l);
}
bool needsItemCatalog() {
    return SynthHome::visible() || finder || (panel && IsWindowVisible(panel) && currentTab == 0);
}
void publishNativeStatus(){
    if(!testing)missionHud=read(data/L"mission_hud.json",128*1024);
    RECT overlayRect{};if(mining)GetWindowRect(mining->windowHandle(),&overlayRect);
    Json scan=obj({});
    if(mining){
        const auto& rock=mining->displayedRock();const auto& contents=mining->displayedContents();
        Json parts=arr();for(const auto& part:contents.parts)parts.items.push_back(obj({{"ore",str(part.ore)},{"percent",num(part.percent)},{"quality",num(part.quality)},{"inert",boolean(part.inert)}}));
        Json values=arr();if(mining->rockOnView())for(const auto& line:mining->displayedRockValueLines())values.items.push_back(str(utf8(line)));
        scan=obj({{"signature",num(mining->displayedSignature())},{"value_lines",values},{"read_age_seconds",num(mining->rockReadAgeSeconds())},{"on_view",boolean(mining->rockOnView())},{"mass",num(rock.mass)},{"scu",num(rock.scu)},{"ore",str(rock.ore)},
            {"whole",boolean(contents.whole)},{"partial",boolean(contents.partial)},{"sum",num(contents.sum)},{"parts",parts},
            {"reader_note",str(mining->contentsReadNote())}});
    }

    if(!testing&&mining)write(data/L"native_status.json",obj({{"window_handle",num(double(reinterpret_cast<UINT_PTR>(mining->windowHandle())))},{"at",num(epoch())},{"pid",num(GetCurrentProcessId())},{"item_catalog_needed",boolean(needsItemCatalog())},{"afk_jiggler",obj({{"armed",boolean(afk.armed)},{"status",str(afk.status)},{"nudges",num(afk.nudges)},{"interval_seconds",num(afk.intervalMilliseconds()/1000.0)},{"interval_min_seconds",num(AfkNudge::minInterval/1000)},{"interval_max_seconds",num(AfkNudge::maxInterval/1000)},{"next_in_seconds",num(afk.nextInSeconds)},{"first_pulse",boolean(afk.firstPulse())},{"pulse_active",boolean(afkPulse.active)},{"last_pulse_at",num(lastAfkPulseAt)},{"pulse_counts",num(15)}})},{"mining_scan",scan},{"scanner_active",boolean(!pirate&&!quest&&!hangars&&!finder&&text(GetDlgItem(mining->windowHandle(),1002))==L"Live on")},{"piracy_details",boolean(pirateDetails)},{"hud_mode",str(finder?"finder":hangars?"hangars":quest?"questing":pirate?"piracy":"mining")},{"mission_hud_tab",num(missionTab)},{"mission_hud_data_at",field(missionHud,"written_at")},{"mission_hud_last_completed_id",field(field(missionHud,"latest_completion"),"id")},{"hud_locked",boolean(placementLocked)},{"activity_expanded",boolean(activityExpanded)},{"activity_available",boolean(!availableHudModes().empty())},{"activity_command_id",str(activityCommandId)},{"hud_visible",boolean(IsWindowVisible(mining->windowHandle())!=FALSE)},{"overlay_mode",boolean(mining->isOverlayMode())},{"hud_topmost",boolean((GetWindowLongPtrW(mining->windowHandle(),GWL_EXSTYLE)&WS_EX_TOPMOST)!=0)},{"hud_position",obj({{"left",num(overlayRect.left)},{"top",num(overlayRect.top)},{"right",num(overlayRect.right)},{"bottom",num(overlayRect.bottom)}})},{"capture_privacy",CapturePrivacy::snapshot()},{"hotkey_registered",boolean(hotkeyOK)},{"hud_hotkeys",obj({{"enabled",boolean(hudKeys.enabled)},{"game_only",boolean(hudKeys.gameOnly)},{"active_scope",boolean(keyScopeActive)},{"toggle_registered",boolean(toggleKeyOK)},{"cycle_registered",boolean(cycleKeyOK)},{"error",str(keyError)},{"windows_messages",num(windowsKeyMessages)},{"polled_edges",num(polledKeyEdges)},{"toggle_presses",num(togglePresses)},{"cycle_presses",num(cyclePresses)},{"last_action_at",num(lastHudKeyAt)}})},{"bridge_age",num(lastStateAt?epoch()-lastStateAt:-1)}}));
}
bool afkHeldInput(){
    for(int key=1;key<255;key++)if(GetAsyncKeyState(key)&0x8000)return true;
    return false;
}
bool afkConnected(HWND game){
    if(!game||epoch()-lastStateAt<0||epoch()-lastStateAt>=4||state.textOr("session_token").empty())return false;
    DWORD pid=0;GetWindowThreadProcessId(game,&pid);
    for(const auto& candidate:field(state,"game_pids").items)if(pid&&candidate.number==pid)return true;
    return false;
}
void pulseAfk(){
    if(testing||!afk.armed||!afkPulse.active){KillTimer(host,AFK_PULSE_TIMER);afkPulse.cancel();return;}
    LASTINPUTINFO input{sizeof(input)};
    if(GetForegroundWindow()!=afkGame||!afkConnected(afkGame)||afkHeldInput()||
       !GetLastInputInfo(&input)||!afkPulse.acceptsInput(input.dwTime)){
        // Do not fight a returning player by completing the inverse movement.
        KillTimer(host,AFK_PULSE_TIMER);afkPulse.cancel();afk.interrupted(GetTickCount64());updateAfkIndicator();return;
    }
    if(!afkPulse.ready(GetTickCount64()))return;
    INPUT event{};event.type=INPUT_MOUSE;
    event.mi.dwFlags=MOUSEEVENTF_MOVE|MOUSEEVENTF_MOVE_NOCOALESCE;
    event.mi.dx=afkPulse.delta();event.mi.time=GetTickCount();
    // Explicit timestamps let the short sequence distinguish its own input from
    // a returning player's input without installing global mouse/keyboard hooks.
    if(SendInput(1,&event,sizeof(INPUT))!=1){
        KillTimer(host,AFK_PULSE_TIMER);afkPulse.cancel();afk.sent(GetTickCount64(),false);updateAfkIndicator();return;
    }
    afkPulse.sent(GetTickCount64(),event.mi.time);
    if(!afkPulse.active){
        KillTimer(host,AFK_PULSE_TIMER);afk.sent(GetTickCount64(),true);lastAfkPulseAt=epoch();afkFeedbackUntil=GetTickCount64()+4000;updateAfkIndicator();publishNativeStatus();
    }
}
void tickAfk(){
    if(testing||!afk.armed||afkPulse.active)return;
    HWND game=SCMiner::ScreenCapture::gameWindow();
    HWND foreground=GetForegroundWindow();
    LASTINPUTINFO info{sizeof(info)};
    bool valid=GetLastInputInfo(&info)!=FALSE;
    const bool fresh=epoch()-lastStateAt>=0&&epoch()-lastStateAt<4;
    const std::string previous=afk.status;bool wasArmed=afk.armed;
    const bool present=game||!fresh||!field(state,"game_pids").items.empty();
    if(afk.due(GetTickCount64(),present,game&&foreground==game,afkConnected(game),valid,
               valid?DWORD(GetTickCount()-info.dwTime):0,afkHeldInput())){
        LASTINPUTINFO finalInput{sizeof(finalInput)};
        if(!afkHeldInput()&&GetForegroundWindow()==game&&GetLastInputInfo(&finalInput)&&finalInput.dwTime==info.dwTime){
            afkGame=game;afkPulse.start(GetTickCount64(),info.dwTime);
            if(SetTimer(host,AFK_PULSE_TIMER,20,nullptr))pulseAfk();
            else {afkPulse.cancel();afk.sent(GetTickCount64(),false);}
        }
    }
    if(previous!=afk.status||wasArmed!=afk.armed)updateAfkIndicator();
}
void pollItemDirectory(){
    if(testing)return;
    {
        std::error_code kkErr;
        auto kkPath=data/L"knick_knacks_state.json";
        if(std::filesystem::exists(kkPath,kkErr)){
            auto mtime=std::filesystem::last_write_time(kkPath,kkErr);
            if(!kkErr&&(!knickKnacksLoaded||mtime!=knickKnacksStamp)){
                auto kkData=read(kkPath,16*1024*1024);
                if(kkData.kind==Json::Kind::Object&&kkData.find("items")!=nullptr){
                    knickKnacksStamp=mtime;knickKnacksLoaded=true;
                    SynthFinder::setInventory(kkData);
                }
            }
        }
    }
    auto meta=read(data/L"item_directory_catalog.json");
    auto revision=meta.textOr("revision");
    if(libraryJob.valid()&&libraryJob.wait_for(std::chrono::seconds(0))==std::future_status::ready){
        try{auto next=libraryJob.get();if(!field(next,"rows").items.empty()){
            library=std::move(next);libraryRevision=libraryLoadingRevision;
            if(panel&&IsWindowVisible(panel)&&currentTab==0){
                updateDirectoryCategories();
                listRows();
            }
            if(SynthWebView::active()&&SynthHome::selectedPage()=="directory")SynthCompanion::nudgeRefresh();
        }}catch(...){note="Item catalog refresh failed; keeping the previous catalog.";}
    }
    if (needsItemCatalog() && !libraryJob.valid() && (libraryLoadPending || (!revision.empty() && revision != libraryRevision))) {
        const bool initialLoad = libraryLoadPending;
        libraryLoadPending = false;
        libraryLoadingRevision = revision;
        const auto path = data/L"workspace_library.json";
        libraryJob = std::async(std::launch::async, [path, initialLoad]() {
            auto next = read(path, 64*1024*1024);
            if (initialLoad && field(next, "rows").items.empty())
                next = read(SCMiner::AppPaths::program()/L"workspace_library.json", 64*1024*1024);
            if (!field(next, "rows").items.empty()) SynthFinder::prepare(next);
            return next;
        });
    }
    if(panel&&IsWindowVisible(panel)&&currentTab==0&&selected>=0&&selected<int(visible.size())){
        auto result=read(data/L"item_directory_detail.json",512*1024);
        if(result.numberOr("owner_pid")==GetCurrentProcessId()&&result.textOr("request_id")==directoryRequestId&&result.textOr("row_id")==visible[selected].textOr("id")&&result.textOr("item_id")==visible[selected].textOr("item_id")){
            auto next=result.textOr("text");if(!next.empty()&&(next!=directoryText||encode(result)!=encode(directoryShops))){directoryText=std::move(next);directoryShops=result;renderDirectoryDetail(visible[selected]);}
        }
    }else if(SynthWebView::active()&&SynthHome::selectedPage()=="directory"&&!directoryRowId.empty()){
        auto result=read(data/L"item_directory_detail.json",512*1024);
        if(result.numberOr("owner_pid")==GetCurrentProcessId()&&result.textOr("request_id")==directoryRequestId&&result.textOr("row_id")==directoryRowId&&result.textOr("item_id")==directoryItemId){
            auto next=result.textOr("text");if(!next.empty()&&(next!=directoryText||encode(result)!=encode(directoryShops))){directoryText=std::move(next);directoryShops=result;SynthCompanion::nudgeRefresh();}
        }
    }
}
bool automaticSessionEnded() {
    static ULONGLONG nextPoll = 0, absentSince = 0;
    if (!isAutomatic || testing || SynthHome::visible()) {
        absentSince = 0;
        return false;
    }
    const auto now = GetTickCount64();
    if (now < nextPoll) return false;
    nextPoll = now + 2000;
    const auto snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) return false;
    PROCESSENTRY32W process{sizeof(process)};
    bool found = false;
    auto more = Process32FirstW(snapshot, &process);
    while (more && !found) {
        found = _wcsicmp(process.szExeFile, L"StarCitizen.exe") == 0;
        if (!found) more = Process32NextW(snapshot, &process);
    }
    const auto error = GetLastError();
    CloseHandle(snapshot);
    if (found || error != ERROR_NO_MORE_FILES) {
        absentSince = 0;
        return false;
    }
    if (!absentSince) absentSince = now;
    return now - absentSince >= 10000;
}

Json sessionAlertSnapshot(){
    std::vector<Json> events;
    struct Feed { const wchar_t* file; const char* category; };
    for(const auto& feed : {Feed{L"companion_alerts.json","PILOT"},Feed{L"career_alerts.json","CAREER"},Feed{L"blueprint_alerts.json","BLUEPRINT"}}){
        const auto snapshot=read(data/feed.file,256*1024);
        for(const auto& event:field(snapshot,"events").items){
            if(event.kind!=Json::Kind::Object)continue;
            std::string title=event.textOr("title",event.textOr("kind",event.textOr("type","Notice")));
            std::string detail=event.textOr("detail",event.textOr("message",event.textOr("description","")));
            events.push_back(obj({{"title",str(title)},{"detail",str(detail)},{"category",str(feed.category)},{"at",num(event.numberOr("at"))}}));
        }
    }
    for(const auto& event:field(state,"interdictions").items){
        if(event.kind!=Json::Kind::Object)continue;
        auto target=event.textOr("target",event.textOr("victim","Unknown target"));
        events.push_back(obj({{"title",str("Snare Watch")},{"detail",str("Interdiction reported · "+target)},{"category",str("DANGER")},{"at",num(event.numberOr("at"))}}));
    }
    const size_t total=events.size();
    std::stable_sort(events.begin(),events.end(),[](const Json& a,const Json& b){return a.numberOr("at")>b.numberOr("at");});
    if(events.size()>24)events.resize(24);
    auto rows=arr();rows.items=std::move(events);return obj({{"items",rows},{"count",num(double(total))}});
}

void updateSessionRail(){
    HWND game=SCMiner::ScreenCapture::gameWindow();HWND fg=GetForegroundWindow();
    bool focused=game&&fg&&(fg==game||GetAncestor(fg,GA_ROOT)==game)&&!IsIconic(game);
    bool gameOnScreen=game&&IsWindowVisible(game)&&!IsIconic(game);
    RECT rect{};bool hasRect=game&&GetWindowRect(game,&rect)&&rect.right-rect.left>=600&&rect.bottom-rect.top>=360;
    Json hardware=read(data/L"telemetry_state.json",1024*1024);
    const double hwStamp=hardware.numberOr("written_at");
    if(hwStamp<=0||epoch()-hwStamp<0||epoch()-hwStamp>5)hardware=obj({{"live",obj()}});
    bool railEnabled=showSession&&HudModules::installed(releaseConfig(),"server_hud",true);
    sessionRail.update(state,hardware,sessionAlertSnapshot(),railEnabled,focused,gameOnScreen,hasRect?&rect:nullptr);
}

void timer(){
    if (mining && automaticSessionEnded()) {
        automaticExitRequested = true;
        PostMessageW(mining->windowHandle(), WM_CLOSE, 0, 0);
        return;
    }
    updateBoardHud();hangarDesktop=read(data/L"hangar_desktop.json",32768);
    SynthExecutiveHangar::update(boardHud,hangarDesktop,!boardPending.empty(),boardNote);
    static bool previousGame=false;bool game=SCMiner::ScreenCapture::gameWindow()!=nullptr;
    previousGame=game;
    if(mining){
        bool inHost=SynthPages::contains(mining->windowHandle());
        if(!inHost){
            bool wanted=mining->isOverlayMode()&&HudVisibility::shouldShow(hudVisible,activityExpanded,gameHudReady());
            if(bool(IsWindowVisible(mining->windowHandle()))!=wanted)ShowWindow(mining->windowHandle(),wanted?SW_SHOWNOACTIVATE:SW_HIDE);
            if(!wanted&&!mining->isOverlayMode()&&GetParent(mining->windowHandle())==nullptr){
                RECT r{};GetWindowRect(mining->windowHandle(),&r);
                if(r.left>-1000&&r.top>-1000)SetWindowPos(mining->windowHandle(),nullptr,-32000,-32000,0,0,SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE|SWP_HIDEWINDOW);
            }
        }
    }
    if(panel&&IsWindowVisible(panel)&&currentTab==6)InvalidateRect(panel,nullptr,FALSE);
    if(panel&&IsWindowVisible(panel)&&currentTab==5){
        auto watcher=read(data/L"contract_share_status.json");
        bool fresh=watcher.numberOr("owner_pid")==GetCurrentProcessId()&&epoch()-watcher.numberOr("at")>=0&&epoch()-watcher.numberOr("at")<3;
        SetWindowTextW(status,wide(fresh?watcher.textOr("decision","Waiting for a request"):"Settings saved. Waiting for the background watcher.").c_str());
    }

    pollItemDirectory();
    SynthFinder::sync(finder&&mining&&mining->isOverlayMode()&&hudVisible&&activityExpanded&&IsWindowVisible(mining->windowHandle()));
    activityControl();
    static HWND previousForeground=nullptr;HWND foreground=GetForegroundWindow();
    if(mining){mining->updateClickThrough();if(hudVisible&&activityExpanded)mining->keepOverlayAboveGame(foreground!=previousForeground);}
    previousForeground=foreground;
    if(activityMode())modeControls();
    if(showHandle&&WaitForSingleObject(showHandle,0)==WAIT_OBJECT_0)desktop();
    auto next=read(data/L"session_state.json",8*1024*1024);
    double stamp=next.numberOr("written_at");
    bool fresh=stamp>0&&epoch()-stamp>=0&&epoch()-stamp<12;
    if(!testing){
        if(bridgeProcess){
            DWORD bridgeCode=STILL_ACTIVE;
            if(GetExitCodeProcess(bridgeProcess,&bridgeCode)&&bridgeCode!=STILL_ACTIVE){
                CloseHandle(bridgeProcess);bridgeProcess=nullptr;
                bridgeRestartAttempts++;
                double delay=bridgeRestartAttempts<=1?2.0:bridgeRestartAttempts==2?8.0:20.0;
                bridgeRestartAt=epoch()+delay;
            }
        }
        if(!bridgeProcess&&!std::filesystem::exists(data/L"bridge_stop.json")&&epoch()>=bridgeRestartAt){
            if(spawnPython(L"native_bridge.py",{L"--data-dir",data.wstring(),L"--owner",std::to_wstring(GetCurrentProcessId()),L"--native",(SCMiner::AppPaths::program()/L"SynthScan.exe").wstring()},&bridgeProcess)){
                bridgeRestartAt=epoch()+5.0;
            }else{
                bridgeRestartAttempts++;
                bridgeRestartAt=epoch()+15.0;
            }
        }
    }
    if(fresh){
        bridgeRestartAttempts=0;
        SynthHome::update(field(next,"home"),next.textOr("identity"),!next.textOr("session_token").empty());
        const auto& strings=field(field(next,"home"),"synthstrings");
        const auto stringsState=strings.textOr("state");
        const auto& release=releaseConfig();
        const bool notificationsAllowed=!testing&&!std::filesystem::exists(root/L"validation-install.txt");
        if(notificationsAllowed&&HudModules::installed(release,"synthstrings",SynthEdition::screenReading)&&!stringsState.empty()&&stringsState!="updating"&&stringsState!="disabled"&&stringsState!="ready"&&stringsState!="external"){
            auto seenPath=data/L"synthstrings_notice_seen.json";
            if(!stringsNoticesLoaded){auto history=read(seenPath,64*1024);for(const auto& seen:field(history,"events").items)if(stringsNotices.insert(seen.text).second)stringsNoticeOrder.push_back(seen.text);stringsNoticesLoaded=true;}
            const auto key=strings.textOr("game")+":"+strings.textOr("fingerprint")+":"+stringsState+
                (flag(strings,"restart_required")?":restart:"+encode(field(next,"game_pids")):"");
            if(stringsNotices.insert(key).second){
                stringsNoticeOrder.push_back(key);while(stringsNoticeOrder.size()>64){stringsNotices.erase(stringsNoticeOrder.front());stringsNoticeOrder.erase(stringsNoticeOrder.begin());}
                auto events=arr();for(const auto& seen:stringsNoticeOrder)events.items.push_back(str(seen));write(seenPath,obj({{"events",events}}));
                NOTIFYICONDATAW message=tray;message.uFlags=NIF_INFO;
                message.dwInfoFlags=(flag(strings,"warning")?NIIF_WARNING:NIIF_INFO)|NIIF_RESPECT_QUIET_TIME;
                wcsncpy_s(message.szInfoTitle,wide(strings.textOr("title")).c_str(),_TRUNCATE);
                const auto detail=flag(strings,"restart_required")?L"SynthStrings changed during this running session. Star Citizen loads it on the next launch. Open SynthScan Settings for details.":L"Open SynthScan Settings for the patch result and recovery details.";
                wcsncpy_s(message.szInfo,detail,_TRUNCATE);stringsBalloon=true;Shell_NotifyIconW(NIM_MODIFY,&message);
            }
        }
        auto key=next.textOr("summary");if(key!=summary){summary=key;if(mining)InvalidateRect(mining->windowHandle(),nullptr,FALSE);}
        if(stamp!=lastStateAt){bool refineryChanged=field(next,"home").textOr("refinery_notice")!=field(state,"home").textOr("refinery_notice");state=std::move(next);lastStateAt=stamp;note=state.textOr("note");if(refineryChanged&&mining)mining->refreshActivityLayout();
            SynthScanDiary::update(field(state,"diary"),field(state,"diary_result"),note);
            SynthScanNav::update(field(state,"navigation"));
            if(SynthWebView::active()){
                const auto p=SynthHome::selectedPage();
                const auto sub=p=="planner"?SynthHome::activeMiningSubTab():"";
                if(p=="servers"||p=="settings"||p=="acceptance"||p=="directory"||p=="executive_hangar"||(p=="planner"&&(sub=="diary"||sub=="bookmarks")))SynthCompanion::nudgeRefresh();
            }
            if(panel&&IsWindowVisible(panel)&&(currentTab==1||currentTab==2||currentTab==3)){
                auto key=encode(field(state,currentTab==1?"plans":currentTab==2?"session_rows":"review_revision"));if(key!=lastState&&GetFocus()!=editReminder){lastState=key;listRows();}
                if(currentTab!=2)SetWindowTextW(status,wide(note).c_str());else SetWindowTextW(status,L"");
            }
        }
        if(readyHandle&&state.numberOr("owner_pid")==GetCurrentProcessId())SetEvent(readyHandle);
    }else if(summary!="Session service unavailable"||(field(state,"home").kind!=Json::Kind::Object&&field(next,"home").kind==Json::Kind::Object)){
        const auto& fallbackHome=(field(state,"home").kind==Json::Kind::Object&&!field(field(state,"home"),"sessions").items.empty())
            ?field(state,"home"):field(next,"home");
        SynthHome::update(fallbackHome,fallbackHome.kind==Json::Kind::Object?next.textOr("identity"):"",false);
        summary="Session service unavailable";
        SynthScanNav::update(obj({{"message",str("Session service unavailable; capture and navigation paused.")},{"guidance",obj({{"unavailable",str("No fresh service state")}})}}));
        if(mining)InvalidateRect(mining->windowHandle(),nullptr,FALSE);
    }
    if(controlProcess){DWORD code=STILL_ACTIVE;GetExitCodeProcess(controlProcess,&code);if(code!=STILL_ACTIVE){CloseHandle(controlProcess);controlProcess=nullptr;auto cs=read(data/L"control_status.json");note=code==0?cs.textOr("message",controlCompleted):cs.textOr("error","Helper action failed. See native_control.log in your data folder.");settingsWebNote=note;if(status)SetWindowTextW(status,wide(note).c_str());if(SynthWebView::active()&&(SynthHome::selectedPage()=="settings"||SynthHome::selectedPage()=="acceptance"))SynthCompanion::nudgeRefresh();}}
    updateSessionRail();tickAfk();applyHotkey();if(mining)mining->refreshAfkButton();
    publishNativeStatus();
}
LRESULT CALLBACK hostProc(HWND hwnd,UINT message,WPARAM w,LPARAM l){
    LRESULT menuResult=0;if(SynthMenus::message(message,w,l,menuResult))return menuResult;
    if(message==TRAY&&l==NIN_BALLOONUSERCLICK){if(stringsBalloon){SynthHome::navigate("home");desktop();}else spawnPython(L"app_launcher.py",{L"--status"});return 0;}
    if(message==WM_APP+42){activityControl();publishNativeStatus();return 0;}
    if(message==HUD_FOCUS_CHANGED){syncHudOverlay(false);return 0;}
    if(message==WM_TIMER){if(w==AFK_PULSE_TIMER)pulseAfk();else if(w==AUTO_RUN_TIMER)pollAutoRun();else if(w==HUD_KEY_TIMER)pollHudKeys();else if(w==SESSION_RAIL_INPUT_TIMER)sessionRail.pollInput();else timer();return 0;}
    if(message==HOTKEY_REFRESH){applyHotkey();return 0;}
    if(message==WM_HOTKEY){handleHudHotkey(int(w),l);return 0;}
    if(message==TRAY){if(l==WM_LBUTTONDBLCLK){desktop();return 0;}if(l==WM_RBUTTONUP){HMENU menu=CreatePopupMenu();AppendMenuW(menu,MF_STRING,1,L"Open SynthScan");AppendMenuW(menu,MF_STRING,2,L"Show / hide HUD");AppendMenuW(menu,MF_STRING,3,L"Startup & HUD settings");AppendMenuW(menu,MF_STRING|(activityMode()?0:MF_CHECKED),5,L"HUD mode: Mining");AppendMenuW(menu,MF_STRING|(pirate?MF_CHECKED:0),6,L"HUD mode: Piracy / Flight");AppendMenuW(menu,MF_STRING|(quest?MF_CHECKED:0),8,L"HUD mode: Missions");AppendMenuW(menu,MF_STRING|(placementLocked?MF_CHECKED:0),7,L"Lock HUD position");AppendMenuW(menu,MF_STRING,20,L"Dock HUD top right");AppendMenuW(menu,MF_STRING|(finder?MF_CHECKED:0),19,L"HUD mode: Finder");AppendMenuW(menu,MF_STRING|(hangars?MF_CHECKED:0),9,L"HUD mode: Hangars");AppendMenuW(menu,MF_STRING,11,L"Day/Night Forecast");appendAfkMenu(menu,12);appendAutoRunMenu(menu,21);AppendMenuW(menu,MF_STRING,13,L"Automatic acceptance…");POINT at;GetCursorPos(&at);SetForegroundWindow(hwnd);appendProfileMenu(menu);pruneHudMenu(menu,true);AppendMenuW(menu,MF_SEPARATOR,0,nullptr);AppendMenuW(menu,MF_STRING,4,L"Exit SynthScan");int choice=SynthMenus::track(menu,TPM_RETURNCMD|TPM_RIGHTBUTTON,at.x,at.y,0,hwnd,nullptr);DestroyMenu(menu);if(choice==20){dockHud();return 0;}if(handleProfileChoice(choice))return 0;if(choice==19){setMode(4);showHud(true);setActivityExpanded(true);return 0;}if(choice==21||choice==22){toggleAutoRun(choice==21?1:2);return 0;}if(choice==1)desktop();if(choice==2)showHud(!hudVisible);if(choice==3){if(SynthWebView::available()){desktop();SynthHome::navigate("settings");}else workspace(4);}if(choice==5||choice==6)setMode(choice==6);if(choice==8)setMode(2);if(choice==7)togglePlacement();if(choice==9){setMode(3);showHud(true);setActivityExpanded(true);}if(choice==11)spawnPython(L"daylight_planner.py",{});if(choice==12)toggleAfk();if(choice==13)spawnPython(L"contract_share_helper.py",{L"--owner",std::to_wstring(GetCurrentProcessId())});if(choice==4&&mining){markUserExit();PostMessageW(mining->windowHandle(),WM_CLOSE,0,0);}return 0;}}
    return DefWindowProcW(hwnd,message,w,l);
}
LRESULT CALLBACK mainSubclass(HWND hwnd,UINT message,WPARAM w,LPARAM l,UINT_PTR,DWORD_PTR){
    LRESULT menuResult=0;if(SynthMenus::message(message,w,l,menuResult))return menuResult;
    if(message==WM_ACTIVATEAPP)SynthFinder::activationChanged(w!=0);
    if(message==WM_SYSCOMMAND&&((w&0xfff0)==0xf020||(w&0xfff0)==0xf060)){setActivityExpanded(false);ShowWindow(hwnd,SW_HIDE);return 0;}
    if(message==WM_COMMAND&&l&&mining&&mining->isOverlayMode()) {
        DWORD foreground=0;GetWindowThreadProcessId(GetForegroundWindow(),&foreground);
        if(foreground!=GetCurrentProcessId()&&!mining->isOverlayButton(reinterpret_cast<HWND>(l)))return 0;
    }
    if(message==WM_COMMAND&&LOWORD(w)==31812){togglePlacement();return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==31930&&hangars){
        hangarBoards=!hangarBoards;updateBoardHud();modeControls();mining->refreshActivityLayout();return 0;
    }
    if(message==WM_COMMAND&&LOWORD(w)>=31931&&LOWORD(w)<=31947&&hangars&&hangarBoards){editBoard(LOWORD(w));return 0;}
    if(message==WM_COMMAND&&(LOWORD(w)==31814||LOWORD(w)==31815)){
        if(pirate)write(data/L"piracy_command.json",obj({{"action",str(LOWORD(w)==31814?"toggle_wait":"reset_wait")},{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())}}));return 0;
    }
    if(message==WM_COMMAND&&LOWORD(w)==31819){setMode(4);return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==31818){setMode(3);return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==31813){setMode(2);return 0;}
    if(message==WM_COMMAND&&LOWORD(w)>=31920&&LOWORD(w)<31924&&quest){
        missionTab=LOWORD(w)-31920;saveSettings();modeControls();
        for(int id=31920;id<31924;++id)InvalidateRect(GetDlgItem(hwnd,id),nullptr,FALSE);
        InvalidateRect(hwnd,nullptr,FALSE);return 0;
    }
    if(message==WM_COMMAND&&LOWORD(w)==1002&&quest){
        if(missionTab){SynthHome::navigate("mission_log");desktop();}
        else write(data/L"questing_command.json",obj({{"action",str("next")},{"owner_pid",num(GetCurrentProcessId())}}));return 0;
    }
    if(message==WM_COMMAND&&(LOWORD(w)==31810||LOWORD(w)==31811)){setMode(LOWORD(w)==31811);return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==1002&&pirate){pirateDetails=!pirateDetails;saveSettings();modeControls();mining->refreshActivityLayout();return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==31817&&pirate){snareAlerts=!snareAlerts;saveSettings();modeControls();return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==1011){if(mining->isOverlayMode())desktop();else{mining->toggleOverlayMode();modeControls();}return 0;}
    if(message==WM_COMMAND&&LOWORD(w)==1017){
        if(mining&&!mining->isOverlayMode()){SynthHome::selectPage("home");desktop();return 0;}
        if(mining&&mining->isOverlayMode()){
            HMENU mode=CreatePopupMenu();AppendMenuW(mode,MF_STRING|(activityMode()?0:MF_CHECKED),10,L"Mining HUD");AppendMenuW(mode,MF_STRING|(pirate?MF_CHECKED:0),11,L"Piracy / Flight HUD");AppendMenuW(mode,MF_STRING|(quest?MF_CHECKED:0),13,L"Missions HUD");AppendMenuW(mode,MF_STRING|(finder?MF_CHECKED:0),19,L"Finder HUD");AppendMenuW(mode,MF_STRING|(hangars?MF_CHECKED:0),15,L"Hangars HUD");AppendMenuW(mode,MF_STRING|(placementLocked?MF_CHECKED:0),12,L"Lock HUD position");AppendMenuW(mode,MF_STRING,20,L"Dock HUD top right");AppendMenuW(mode,MF_STRING,16,L"Day/Night Forecast");appendAfkMenu(mode,17);appendAutoRunMenu(mode,21);AppendMenuW(mode,MF_STRING,18,L"Automatic acceptance…");AppendMenuW(mode,MF_SEPARATOR,0,nullptr);AppendMenuW(mode,MF_STRING,4,L"Server log & interdiction history");AppendMenuW(mode,MF_STRING,6,L"Startup & HUD settings");AppendMenuW(mode,MF_STRING,14,L"Setup & reputation status");
            POINT at;GetCursorPos(&at);appendProfileMenu(mode);pruneHudMenu(mode);int choice=SynthMenus::track(mode,TPM_RETURNCMD,at.x,at.y,0,hwnd,nullptr);DestroyMenu(mode);if(choice==21||choice==22){toggleAutoRun(choice==21?1:2);return 0;}if(choice==20){dockHud();return 0;}if(handleProfileChoice(choice))return 0;if(choice==19){setMode(4);showHud(true);setActivityExpanded(true);return 0;}if(choice==18)spawnPython(L"contract_share_helper.py",{L"--owner",std::to_wstring(GetCurrentProcessId())});if(choice==17)toggleAfk();if(choice==16)spawnPython(L"daylight_planner.py",{});if(choice==12)togglePlacement();if(choice==15)setMode(3);if(choice==13)setMode(2);if(choice==10||choice==11)setMode(choice==11);if(choice==4){if(SynthWebView::available()){desktop();SynthHome::navigate("servers");}else workspace(2);}if(choice==6){if(SynthWebView::available()){desktop();SynthHome::navigate("settings");}else workspace(4);}if(choice==14)spawnPython(L"app_launcher.py",{L"--status"});return 0;
        }
        HMENU menu=CreatePopupMenu();AppendMenuW(menu,MF_STRING,2,L"Item directory");AppendMenuW(menu,MF_STRING,3,L"Material picker");AppendMenuW(menu,MF_STRING,4,L"Server log");AppendMenuW(menu,MF_STRING,5,L"Review imported records");AppendMenuW(menu,MF_STRING,6,L"Startup & HUD settings");AppendMenuW(menu,MF_STRING,7,L"Show / hide HUD");AppendMenuW(menu,MF_STRING,8,L"Mining tools & personal records");AppendMenuW(menu,MF_STRING,9,L"Rock bookmarks & return test");AppendMenuW(menu,MF_STRING,16,L"Day/Night Forecast");AppendMenuW(menu,MF_STRING,14,L"Setup & reputation status");
        appendAfkMenu(menu,17);appendAutoRunMenu(menu,21);AppendMenuW(menu,MF_STRING,18,L"Automatic acceptance…");AppendMenuW(menu,MF_SEPARATOR,0,nullptr);AppendMenuW(menu,MF_STRING|(activityMode()?0:MF_CHECKED),10,L"HUD mode: Mining");AppendMenuW(menu,MF_STRING|(pirate?MF_CHECKED:0),11,L"HUD mode: Piracy / Flight");
        AppendMenuW(menu,MF_STRING|(quest?MF_CHECKED:0),13,L"HUD mode: Missions");AppendMenuW(menu,MF_STRING|(finder?MF_CHECKED:0),19,L"HUD mode: Finder");AppendMenuW(menu,MF_STRING|(hangars?MF_CHECKED:0),15,L"HUD mode: Hangars");AppendMenuW(menu,MF_STRING|(placementLocked?MF_CHECKED:0),12,L"Lock HUD position");AppendMenuW(menu,MF_STRING,20,L"Dock HUD top right");POINT at;GetCursorPos(&at);appendProfileMenu(menu);pruneHudMenu(menu);int choice=SynthMenus::track(menu,TPM_RETURNCMD,at.x,at.y,0,hwnd,nullptr);DestroyMenu(menu);if(choice==20){dockHud();return 0;}if(handleProfileChoice(choice))return 0;if(choice==19){setMode(4);showHud(true);setActivityExpanded(true);return 0;}
        if(choice==21||choice==22){toggleAutoRun(choice==21?1:2);return 0;}
        if(choice==18){spawnPython(L"contract_share_helper.py",{L"--owner",std::to_wstring(GetCurrentProcessId())});return 0;}
        if(choice==17){toggleAfk();return 0;}
        if(choice==16){spawnPython(L"daylight_planner.py",{});return 0;}
        if(choice==14){spawnPython(L"app_launcher.py",{L"--status"});return 0;}if(choice==12){togglePlacement();return 0;}
        if(choice==15){setMode(3);return 0;}if(choice==13){setMode(2);return 0;}if(choice==10||choice==11){setMode(choice==11);return 0;}
        if(choice==1)return DefSubclassProc(hwnd,message,w,l);if(choice==2||choice==4||choice==6){if(SynthWebView::available()){desktop();SynthHome::navigate(choice==2?"directory":choice==4?"servers":"settings");}else workspace(choice-2);return 0;}if(choice>=2&&choice<=6)workspace(choice-2);if(choice==7)showHud(!hudVisible);if(choice==8){if(SynthWebView::available()){desktop();SynthHome::navigate("diary");}else SynthScanDiary::open();}if(choice==9){if(SynthWebView::available()){desktop();SynthHome::navigate("bookmarks");}else SynthScanNav::open();}return 0;
    }
    return DefSubclassProc(hwnd,message,w,l);
}
}
bool automatic(){return isAutomatic;}
bool piracyMode(){return pirate;}
bool piracyDetails(){return pirateDetails;}
int piracyHeight(){return pirateDetails?HudTheme::MainHeight:210;}
int activityFooterHeight(){return 30;}
int afkHudState(){
    if(std::string(afk.status).rfind("error",0)==0)return 4;
    if(afkPulse.active||GetTickCount64()<afkFeedbackUntil)return 3;
    if(!afk.armed)return 0;
    return afk.nextInSeconds>=0?1:2;
}
std::wstring afkHudLabel(){
    const int state=afkHudState();
    if(state==0)return L"AFK OFF";
    if(state==3)return L"AFK SENT";
    if(state==4)return L"AFK ERROR";
    if(state==2){
        const std::string status=afk.status?afk.status:"";
        if(status.rfind("paused",0)==0)return L"AFK PAUSE";
        if(status=="waiting for game"||status=="waiting for session")return L"AFK LINK";
        return L"AFK WAIT";
    }
    const int seconds=std::max(0,afk.nextInSeconds);
    wchar_t text[32]{};swprintf_s(text,L"AFK %02d:%02d",seconds/60,seconds%60);return text;
}
void toggleAfkFromHud(){toggleAfk();}
bool questingMode(){return quest;}
int missionsHudTab(){return missionTab;}
bool activityMode(){return pirate||quest||hangars||finder;}
bool finderMode(){return finder;}
bool finderKey(unsigned int message,size_t value,void* target){return SynthFinder::key(message,WPARAM(value),HWND(target));}
bool finderOwnsInput(void* target){return SynthFinder::owns(HWND(target));}
bool hangarsMode(){return hangars;}
bool hangarInventoryMode(){return hangarBoards;}
int hangarsHeight(){return hangarBoards?360:150;}
bool compboardActionEnabled(int id){
    if(id<31931||id>31947||!boardPending.empty()||!boardReady())return false;
    const auto& counts=field(boardHud,"counts").items;
    if(id<=31944){int count=int(counts[(id-31931)/2].number);return (id-31931)%2?count<9999:count>0;}
    if(id==31945){for(const auto& count:counts)if(count.number>=9999)return false;return true;}
    if(id==31946){for(const auto& count:counts)if(count.number<1)return false;return true;}
    return flag(boardHud,"can_undo");
}
bool hudLocked(){return placementLocked;}
bool miningHudOpen(){
    if(!mining)return false;
    HWND window=mining->windowHandle();
    if(!window)return false;
    HWND rootWindow=GetAncestor(window,GA_ROOT);
    return HudVisibility::miningOcrAllowed(activityMode(),IsWindowVisible(window)!=FALSE,mining->isOverlayMode(),hudVisible,activityExpanded,rootWindow&&IsIconic(rootWindow));
}
bool gameAvailable(){
    if(!miningHudOpen())return false;
    static double checked=-10;static bool available=false;
    if(epoch()-checked>=1){available=SCMiner::ScreenCapture::gameWindow()!=nullptr;checked=epoch();}
    return available;
}
std::vector<int> availableHudModes(){
    static const auto release=read(SCMiner::AppPaths::program().parent_path().parent_path()/L"release.json");
    return HudModules::modes(release,SynthEdition::screenReading);
}
bool begin(bool value){
    isAutomatic=value;mutexHandle=CreateMutexW(nullptr,FALSE,L"Local\\SynthScan.Native.App");
    if(!mutexHandle)return false;
    if(GetLastError()==ERROR_ALREADY_EXISTS){if(!value){HANDLE event=OpenEventW(EVENT_MODIFY_STATE,FALSE,L"Local\\SynthScan.Native.Show");if(event){SetEvent(event);CloseHandle(event);}}CloseHandle(mutexHandle);mutexHandle=nullptr;return false;}
    readyHandle=CreateEventW(nullptr,TRUE,FALSE,L"Local\\SynthScan.Native.Ready");showHandle=CreateEventW(nullptr,FALSE,FALSE,L"Local\\SynthScan.Native.Show");return true;
}
void attach(SCMiner::MinerGUI* gui,std::function<bool(const std::string&)> confirm,std::function<int(int,const std::string&)> ownership){
    mining=gui;confirmOwned=std::move(confirm);attached=true;uiScale=GetDpiForWindow(gui->windowHandle())/96.0;if(uiScale<.75)uiScale=1;data=SCMiner::AppPaths::data();
    if(!std::filesystem::exists(data/L"capture_privacy.json"))write(data/L"capture_privacy.json",obj({{"schema",num(1)},{"paused",boolean(false)},{"pause_unfocused",boolean(true)},{"account_access",boolean(false)}}));
    Json runtime=read(SCMiner::AppPaths::program()/L"native_runtime.json");root=std::filesystem::u8path(runtime.textOr("workspace"));
    hudKeys=HudHotkeys::decodeConfig(read(data/L"hud_hotkeys.json"));
    settings=read(data/L"native_settings.json");missionTab=std::clamp(int(settings.numberOr("mission_hud_tab")),0,3);scanOnLaunch=flag(settings,"scan_on_launch",true);hudVisible=flag(settings,"show_hud",true);activityExpanded=flag(settings,"activity_expanded",true);showSession=flag(settings,"session_strip",true);finder=settings.textOr("hud_mode")=="finder";hangars=settings.textOr("hud_mode")=="hangars";snareAlerts=flag(settings,"snare_alerts",true);pirate=settings.textOr("hud_mode")=="piracy";pirateDetails=flag(settings,"piracy_details",false);quest=settings.textOr("hud_mode")=="questing";miningResume=flag(settings,"mining_resume",scanOnLaunch);placementLocked=flag(settings,"hud_locked",false);gui->updateClickThrough();hotkeyChoice=int(settings.numberOr("hotkey"));if(hotkeyChoice<0||hotkeyChoice>2)hotkeyChoice=0;
    auto modes=availableHudModes();int saved=finder?4:hangars?3:quest?2:pirate?1:0;
    if(std::find(modes.begin(),modes.end(),saved)==modes.end()){
        int fallback=modes.empty()?-1:modes.front();pirate=fallback==1;quest=fallback==2;hangars=fallback==3;finder=fallback==4;
        if(modes.empty()){activityExpanded=false;miningResume=false;scanOnLaunch=false;}
    }
    libraryLoadPending = isAutomatic && !testing && !finder;
    if (!libraryLoadPending) {
        library=read(data/L"workspace_library.json",64*1024*1024);
        if(field(library,"rows").items.empty())library=read(SCMiner::AppPaths::program()/L"workspace_library.json",64*1024*1024);
    }
    for(auto& value:read(data/L"workspace_favorites.json").items)favorites.insert(value.text);
    for(auto& value:read(data/L"workspace_manual_ships.json").items)if(!value.text.empty())manualShipOwned.insert(value.text);
    SynthHome::initialize(gui->windowHandle(),data,homeAction);
    gui->setOpenSettingsCallback([](){SynthHome::navigate("settings");});
    gui->setOpenOreCallback([](const std::string& mat){
        SynthHome::navigate("mining_tools");
        if(mining)mining->openOreInPlanner(mat);
    });
    SynthCompanion::setBlueprintNavCallback([](const std::string& action, const std::string& val){
        if(!mining)return;
        SynthHome::navigate("blueprints");
        if(action=="open_blueprint")mining->openBlueprintByName(val);
        else if(action=="open_blueprints_material")mining->openBlueprintsForMaterial(val);
    });
    auto encodePngDataUrl=[](const std::string& filePath)->std::string{
        if(filePath.empty())return "";
        std::error_code ec;auto p=std::filesystem::u8path(filePath);
        if(!std::filesystem::is_regular_file(p,ec))return "";
        auto mt=std::filesystem::last_write_time(p,ec);
        if(!ec&&p==std::filesystem::u8path(cachedPreviewPath)&&mt==cachedPreviewMtime&&!cachedPreviewUrl.empty())return cachedPreviewUrl;
        std::ifstream f(p,std::ios::binary);if(!f)return "";
        std::vector<unsigned char> bytes((std::istreambuf_iterator<char>(f)),std::istreambuf_iterator<char>());
        if(bytes.empty()||bytes.size()>6*1024*1024)return "";
        static const char* b64="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        std::string out="data:image/png;base64,";out.reserve(out.size()+((bytes.size()+2)/3)*4);
        for(size_t i=0;i<bytes.size();i+=3){
            unsigned v=(unsigned(bytes[i])<<16)|((i+1<bytes.size()?unsigned(bytes[i+1]):0)<<8)|(i+2<bytes.size()?unsigned(bytes[i+2]):0);
            out.push_back(b64[(v>>18)&63]);out.push_back(b64[(v>>12)&63]);
            out.push_back(i+1<bytes.size()?b64[(v>>6)&63]:'=');out.push_back(i+2<bytes.size()?b64[v&63]:'=');
        }
        cachedPreviewPath=filePath;cachedPreviewMtime=mt;cachedPreviewUrl=out;return cachedPreviewUrl;
    };
    SynthCompanion::setWorkspaceStateProvider([encodePngDataUrl](const std::string& mode)->Json{
        const Json& src=!state.members.empty()?state:read(data/L"session_state.json",8*1024*1024);
        if(mode=="servers"){
            return obj({
                {"session_token",field(src,"session_token")},
                {"full_shard_id",field(src,"full_shard_id")},
                {"shard_name",field(src,"shard_name")},
                {"game_shard_name",field(src,"game_shard_name")},
                {"region",field(src,"region")},
                {"location",field(src,"location")},
                {"joined_at",field(src,"joined_at")},
                {"hop",field(src,"hop")},
                {"cooldowns",field(src,"cooldowns")},
                {"shard_observation",field(src,"shard_observation")},
                {"storage_warning",field(src,"storage_warning")},
                {"note",str(note)},
                {"session_log",field(src,"session_log")},
                {"session_rows",field(src,"session_rows")}
            });
        }
        if(mode=="diary"){
            const auto& dres=field(src,"diary_result");
            return obj({
                {"diary",field(src,"diary")},
                {"diary_result",dres},
                {"auto_log",boolean(flag(read(data/L"diary_settings.json"),"auto_log",true))},
                {"picked_screenshot",str(diaryPickedScreenshot)},
                {"picked_screenshot_seq",num(diaryPickedSeq)},
                {"preview_data_url",str(encodePngDataUrl(dres.textOr("preview")))},
                {"note",str(note)}
            });
        }
        if(mode=="settings"){
            const auto& release=releaseConfig();
            auto feature=[&](const char* n){return HudModules::installed(release,n,SynthEdition::screenReading);};
            const bool activity=!availableHudModes().empty();
            const auto watcher=read(data/L"watcher_status.json");
            const auto privacyJson=read(data/L"capture_privacy.json",4096);
            const auto policy=CapturePrivacy::policy();
            const std::string existingKey=SCMiner::UexKey::load();
            return obj({
                {"general",obj({
                    {"auto_start",boolean(autoStartEnabled())},
                    {"scan_on_launch",boolean(scanOnLaunch)},
                    {"show_hud",boolean(hudVisible)},
                    {"session_strip",boolean(showSession)},
                    {"snare_alerts",boolean(snareAlerts)},
                    {"screen_reading",boolean(SynthEdition::screenReading)},
                    {"activity_available",boolean(activity)},
                    {"server_hud_available",boolean(feature("server_hud"))},
                    {"piracy_available",boolean(feature("piracy"))},
                    {"strings_available",boolean(feature("synthstrings"))},
                    {"watcher_error",str(watcher.textOr("error"))}
                })},
                {"hotkeys",obj({
                    {"enabled",boolean(hudKeys.enabled)},
                    {"game_only",boolean(hudKeys.gameOnly)},
                    {"toggle",obj({{"key",num(hudKeys.toggle.key)},{"modifiers",num(hudKeys.toggle.modifiers)},{"label",str(utf8(HudHotkeys::label(hudKeys.toggle)))}})},
                    {"cycle",obj({{"key",num(hudKeys.cycle.key)},{"modifiers",num(hudKeys.cycle.modifiers)},{"label",str(utf8(HudHotkeys::label(hudKeys.cycle)))}})},
                    {"status_text",str(utf8(hotkeyStatus()))},
                    {"hotkey_ok",boolean(hotkeyOK)},
                    {"key_error",str(keyError)}
                })},
                {"privacy",obj({
                    {"paused",boolean(policy.paused)},
                    {"pause_unfocused",boolean(policy.pauseUnfocused)},
                    {"account_access",boolean(flag(privacyJson,"account_access",false))},
                    {"game_running",boolean(SCMiner::ScreenCapture::gameWindow()!=nullptr)}
                })},
                {"uex",obj({
                    {"connected",boolean(!existingKey.empty())},
                    {"suffix",str(existingKey.size()>=4?existingKey.substr(existingKey.size()-4):"")}
                })},
                {"status_message",str(settingsWebNote)}
            });
        }
        if(mode=="acceptance"){
            const auto prefs=read(data/L"contract_share_preferences.json");
            const auto watcher=read(data/L"contract_share_status.json");
            const double age=epoch()-watcher.numberOr("at");
            const bool fresh=watcher.numberOr("owner_pid")==GetCurrentProcessId()&&age>=0&&age<4;
            const auto companion=read(data/L"companion_state.json");
            const double companionAge=epoch()-companion.numberOr("written_at");
            const bool companionFresh=companion.numberOr("owner_pid")==GetCurrentProcessId()&&companionAge>=0&&companionAge<4;
            const auto& partyPeople=field(companion,"party_people").items;
            return obj({
                {"prefs",obj({
                    {"enabled",boolean(flag(prefs,"enabled",false))},
                    {"party_enabled",boolean(flag(prefs,"party_enabled",false))},
                    {"friend_enabled",boolean(flag(prefs,"friend_enabled",false))},
                    {"hide_global_chat",boolean(flag(prefs,"hide_global_chat",false))},
                    {"hide_hud_alerts",boolean(flag(prefs,"hide_hud_alerts",false))}
                })},
                {"status",obj({
                    {"fresh",boolean(fresh)},
                    {"armed",boolean(flag(watcher,"armed",false))},
                    {"queued",num(watcher.numberOr("queued",0))},
                    {"attempts",num(watcher.numberOr("attempts",0))},
                    {"confirmed",num(watcher.numberOr("confirmed",0))},
                    {"global_chat_status",str(watcher.textOr("global_chat_status"))},
                    {"paused_reason",str(watcher.textOr("paused_reason"))},
                    {"error",str(watcher.textOr("error"))},
                    {"decision",str(watcher.textOr("decision"))}
                })},
                {"auto_share",obj({
                    {"fresh",boolean(companionFresh)},
                    {"enabled",boolean(companionFresh&&flag(companion,"party_auto_share",false))},
                    {"due_at",num(companionFresh?companion.numberOr("party_auto_share_due"):0)},
                    {"last_at",num(companionFresh?companion.numberOr("party_auto_share_last_at"):0)},
                    {"party_member_count",num(companionFresh?partyPeople.size():0)},
                    {"status",str(companionFresh?companion.textOr("party_auto_share_status"):"")}
                })},
                {"auto_launch_mode",str(autoLaunchMode())},
                {"status_message",str(settingsWebNote)}
            });
        }
        if(mode=="bookmarks"){
            const Json& nav=field(src,"navigation");
            return nav.kind==Json::Kind::Object?nav:obj({{"message",str("Waiting for navigation service…")}});
        }
        if(mode=="directory"){
            auto& dState=activeDirState(dirTab);
            const bool isVehTab=(dirTab=="vehicles");
            auto filterLib=[&](const std::string& tabStr,const DirTabState& st,std::vector<std::string>& catsOut,std::vector<std::string>& mfgsOut,std::vector<const Json*>& rowsOut,size_t& matchedOut,bool& favDefaultOut){
                catsOut.clear();mfgsOut.clear();rowsOut.clear();matchedOut=0;
                std::set<std::string> catSet,mfgSet;
                std::wstring qLower=lower(wide(st.query));
                const bool onlyVehicles=(tabStr=="vehicles");
                favDefaultOut=qLower.empty()&&st.kind=="All"&&st.category=="All categories"&&(!onlyVehicles||st.manufacturer=="All manufacturers");
                auto inTab=[&](const std::string& rk)->bool{
                    const bool isVeh=(rk=="Ship"||rk=="Vehicle");
                    return onlyVehicles?isVeh:!isVeh;
                };
                for(const auto& row:field(library,"rows").items){
                    const std::string rk=row.textOr("kind");
                    if(!inTab(rk))continue;
                    if(st.kind!="All"&&st.kind!="Favorites"&&rk!=st.kind&&!(st.kind=="Item"&&rk=="Component"))continue;
                    if(st.kind=="Favorites"&&!favorites.count(row.textOr("id")))continue;
                    auto c=row.textOr("category");if(!c.empty())catSet.insert(c);
                    if(onlyVehicles){auto m=vehicleManufacturer(row);if(!m.empty())mfgSet.insert(m);}
                }
                catsOut.assign(catSet.begin(),catSet.end());
                mfgsOut.assign(mfgSet.begin(),mfgSet.end());
                for(const auto& row:field(library,"rows").items){
                    const std::string rk=row.textOr("kind");
                    if(!inTab(rk))continue;
                    auto name=wide(row.textOr("name"));
                    if(name.empty()||std::all_of(name.begin(),name.end(),[](wchar_t c){return std::iswspace(c)!=0;}))continue;
                    const std::string id=row.textOr("id");
                    if(favDefaultOut&&!favorites.count(id))continue;
                    const std::string mfg=onlyVehicles?vehicleManufacturer(row):"";
                    if(!qLower.empty()){
                        auto hay=lower(wide(row.textOr("search",row.textOr("name")+" "+row.textOr("detail"))+" "+mfg));
                        std::wistringstream terms(qLower);std::wstring term;bool ok=true;
                        while(terms>>term)if(hay.find(term)==std::wstring::npos){ok=false;break;}
                        if(!ok)continue;
                    }
                    if(st.kind=="Favorites"&&!favorites.count(id))continue;
                    if(st.kind!="All"&&st.kind!="Favorites"&&rk!=st.kind&&!(st.kind=="Item"&&rk=="Component"))continue;
                    if(st.category!="All categories"&&row.textOr("category")!=st.category)continue;
                    if(onlyVehicles&&st.manufacturer!="All manufacturers"&&mfg!=st.manufacturer)continue;
                    ++matchedOut;rowsOut.push_back(&row);
                }
                if(st.sortCol>=0&&st.sortCol<=3){
                    struct Entry{const Json* row;std::wstring key,name;};
                    std::vector<Entry> ordered;ordered.reserve(rowsOut.size());
                    for(auto r:rowsOut){
                        std::string v=st.sortCol==0?r->textOr("name"):st.sortCol==1?r->textOr("kind"):st.sortCol==2?r->textOr("category"):vehicleManufacturer(*r);
                        ordered.push_back({r,lower(wide(v)),lower(wide(r->textOr("name")))});
                    }
                    std::stable_sort(ordered.begin(),ordered.end(),[&](const Entry& a,const Entry& b){
                        if(a.key!=b.key)return st.sortDesc?a.key>b.key:a.key<b.key;
                        if(a.name!=b.name)return a.name<b.name;
                        return a.row->textOr("id")<b.row->textOr("id");
                    });
                    rowsOut.clear();for(auto& e:ordered)rowsOut.push_back(e.row);
                }
            };
            std::vector<std::string> cats,mfgs;std::vector<const Json*> cands;size_t matched=0;bool favDefault=false;
            filterLib(dirTab,dState,cats,mfgs,cands,matched,favDefault);
            if(dirExternalSync&&cands.empty()&&!dState.query.empty()){
                dState.kind="All";dState.category="All categories";dState.manufacturer="All manufacturers";
                for(const char* tag:{" (PYAM Exec)"," PYAM Exec"," Wikelo"," Teach's Special"}){
                    auto pos=dState.query.find(tag);
                    if(pos!=std::string::npos){dState.query=dState.query.substr(0,pos);break;}
                }
                filterLib(dirTab,dState,cats,mfgs,cands,matched,favDefault);
            }
            const bool extSync=dirExternalSync;dirExternalSync=false;
            Json outRows=arr();const Json* chosen=nullptr;
            const size_t cap=cands.size();
            for(size_t i=0;i<cap;++i){
                const auto* r=cands[i];
                const auto id=r->textOr("id");
                if(!dState.selectedId.empty()&&id==dState.selectedId)chosen=r;
                Json itemRow=obj({
                    {"id",str(id)},{"item_id",field(*r,"item_id")},{"name",field(*r,"name")},
                    {"kind",field(*r,"kind")},{"category",field(*r,"category")},
                    {"favorite",boolean(favorites.count(id)!=0)}
                });
                const auto category=r->textOr("category");
                const bool manualShip=category=="Wikelo Barter Ships"||category=="Executive Hangar Rewards";
                itemRow.members.push_back({"manual_inventory",boolean(manualShip)});
                itemRow.members.push_back({"manual_owned",boolean(manualShip&&manualShipOwned.count(id)!=0)});
                if(isVehTab){
                    auto mfg=vehicleManufacturer(*r);
                    if(!mfg.empty())itemRow.members.push_back({"manufacturer",str(mfg)});
                }
                outRows.items.push_back(std::move(itemRow));
            }
            if(!chosen&&!cands.empty()){chosen=cands.front();dState.selectedId=chosen->textOr("id");}
            Json selObj=obj({});Json shopsOut=obj({});
            if(chosen){
                requestDirectoryShops(*chosen);
                selObj=*chosen;
                const auto chosenCategory=chosen->textOr("category");
                const bool manualShip=chosenCategory=="Wikelo Barter Ships"||chosenCategory=="Executive Hangar Rewards";
                selObj.members.push_back({"manual_inventory",boolean(manualShip)});
                selObj.members.push_back({"manual_owned",boolean(manualShip&&manualShipOwned.count(chosen->textOr("id"))!=0)});
                auto hInfo=FinderLayout::classifyShipHangar(*chosen);
                selObj.members.push_back({"favorite",boolean(favorites.count(chosen->textOr("id"))!=0)});
                if(isVehTab){
                    auto mfg=vehicleManufacturer(*chosen);
                    if(!mfg.empty()&&selObj.textOr("manufacturer").empty())selObj.members.push_back({"manufacturer",str(mfg)});
                }
                if(!hInfo.hangar.empty()||!hInfo.sizeLabel.empty()){
                    selObj.members.push_back({"hangar_info",obj({{"hangar",str(hInfo.hangar)},{"size_label",str(hInfo.sizeLabel)}})});
                }
                const auto& rawShopRows=field(directoryShops,"rows").items;
                double lowest=0,highest=0;
                for(const auto& sr:rawShopRows){double v=sr.numberOr("price");if(std::isfinite(v)&&v>0){if(!lowest||v<lowest)lowest=v;highest=std::max(highest,v);}}
                Json shopArr=arr();
                for(const auto& sr:rawShopRows){
                    Json copy=sr;double v=sr.numberOr("price");
                    auto deal=FinderLayout::compare(v,lowest,highest);
                    copy.members.push_back({"deal",str(deal==FinderLayout::Deal::Lowest?"lowest":deal==FinderLayout::Deal::Higher?"higher":"neutral")});
                    if(deal==FinderLayout::Deal::Higher&&lowest>0)copy.members.push_back({"delta_vs_lowest",num(v-lowest)});
                    shopArr.items.push_back(std::move(copy));
                }
                shopsOut=obj({
                    {"loading",boolean(flag(directoryShops,"loading"))},
                    {"error",boolean(flag(directoryShops,"error"))},
                    {"stale",boolean(flag(directoryShops,"stale"))},
                    {"checked_label",field(directoryShops,"checked_label")},
                    {"rows",std::move(shopArr)}
                });
            }
            std::string playerLoc=src.textOr("location");
            if(playerLoc.empty())playerLoc=field(field(src,"home"),"spawn").textOr("spawn_label");
            Json catsArr=arr();for(const auto& c:cats)catsArr.items.push_back(str(c));
            Json mfgsArr=arr();for(const auto& m:mfgs)mfgsArr.items.push_back(str(m));
            return obj({
                {"tab",str(dirTab)},{"query",str(dState.query)},{"kind",str(dState.kind)},{"category",str(dState.category)},
                {"categories",std::move(catsArr)},{"manufacturer",str(dState.manufacturer)},{"manufacturers",std::move(mfgsArr)},
                {"sort_col",num(dState.sortCol)},{"sort_desc",boolean(dState.sortDesc)},
                {"matched",num(double(matched))},{"favorites_only_default",boolean(favDefault)},
                {"player_location",str(playerLoc)},{"external_sync",boolean(extSync)},
                {"selected_id",str(dState.selectedId)},{"rows",std::move(outRows)},
                {"selected_item",std::move(selObj)},{"shops",std::move(shopsOut)}
            });
        }
        if(mode=="executive_hangar"){
            updateBoardHud();
            hangarDesktop=read(data/L"hangar_desktop.json",32768);
            const double nowSec=epoch();
            const double deskAt=hangarDesktop.numberOr("at");
            const bool timingKnown=(hangarDesktop.numberOr("owner_pid")==GetCurrentProcessId()&&nowSec-deskAt>=0&&nowSec-deskAt<10.0);
            const auto& view=field(hangarDesktop,"view");
            const auto& verification=field(hangarDesktop,"verification");
            const double elapsedMs=timingKnown?std::max(0.0,(nowSec-deskAt)*1000.0):0.0;
            const double remMs=timingKnown?std::max(0.0,view.numberOr("remaining_ms")-elapsedMs):0.0;
            const double lightRemMs=timingKnown?std::max(0.0,view.numberOr("light_remaining_ms")-elapsedMs):0.0;
            Json lightsArr=arr();
            if(timingKnown&&field(view,"lights").items.size()==5)lightsArr=field(view,"lights");
            else for(int i=0;i<5;++i)lightsArr.items.push_back(str("empty"));
            Json timingObj=obj({
                {"known",boolean(timingKnown)},
                {"phase",str(timingKnown?view.textOr("phase","waiting"):"waiting")},
                {"lights",std::move(lightsArr)},
                {"remaining_ms",num(remMs)},
                {"light_remaining_ms",num(lightRemMs)},
                {"event_ms",num(view.numberOr("event_ms"))},
                {"next_open_ms",num(view.numberOr("next_open_ms"))},
                {"closes_ms",num(view.numberOr("closes_ms"))},
                {"green_ends_ms",num(view.numberOr("green_ends_ms"))},
                {"source_modified",field(view,"source_modified")},
                {"patch",field(view,"patch")},
                {"fetching",boolean(flag(hangarDesktop,"checking"))},
                {"community_synced",boolean(timingKnown&&flag(verification,"community_synced"))},
                {"reason",str(verification.textOr("reason","Community schedule estimate"))}
            });
            Json countsArr=arr();
            const bool bReady=boardReady();
            const auto& rawCounts=field(boardHud,"counts").items;
            for(size_t i=0;i<7;++i)countsArr.items.push_back(num(i<rawCounts.size()?rawCounts[i].number:0));
            Json boardsObj=obj({
                {"ready",boolean(bReady)},
                {"unavailable",boolean(flag(boardHud,"unavailable"))},
                {"auto_synced",boolean(flag(boardHud,"auto_synced"))},
                {"counts",std::move(countsArr)},
                {"complete_sets",num(boardHud.numberOr("complete_sets"))},
                {"can_undo",boolean(flag(boardHud,"can_undo"))},
                {"pending",boolean(!boardPending.empty())},
                {"note",str(boardNote)}
            });
            struct DefaultExecShip { uint32_t crc; const char* name; const char* role; };
            static const DefaultExecShip defaultShips[8]={
                {2651921316u,"Anvil F7A Hornet Mk II (PYAM Exec)","Fighter"},
                {981430424u,"Anvil F8C Lightning (PYAM Exec)","Fighter"},
                {3494349459u,"Drake Corsair (PYAM Exec)","Exploration"},
                {4155388182u,"Drake Cutlass Black (PYAM Exec)","Multi-Role"},
                {1054717367u,"Gatac Syulen (PYAM Exec)","Starter / Cargo"},
                {3428858608u,"Mirai Guardian MX Wikelo War Special","Combat"},
                {2002062392u,"RSI Meteor PYAM Exec","Combat"},
                {1109514387u,"RSI Scorpius Stealth (PYAM Exec)","Fighter"},
            };
            const auto& rawExec=field(boardHud,"exec_ships").items;
            Json shipsOut=arr();
            for(size_t i=0;i<8;++i){
                const Json* matched=nullptr;
                for(const auto& item:rawExec){
                    if(uint32_t(std::llround(item.numberOr("crc",0.0)))==defaultShips[i].crc){matched=&item;break;}
                }
                if(!matched&&i<rawExec.size()&&rawExec[i].numberOr("crc",0.0)==0.0)matched=&rawExec[i];
                shipsOut.items.push_back(obj({
                    {"crc",num(double(defaultShips[i].crc))},
                    {"name",str(matched&&!matched->textOr("name").empty()?matched->textOr("name"):defaultShips[i].name)},
                    {"role",str(matched&&!matched->textOr("role").empty()?matched->textOr("role"):defaultShips[i].role)},
                    {"owned",boolean(matched&&flag(*matched,"owned"))},
                    {"quantity",num(matched?matched->numberOr("quantity",0):0)}
                }));
            }
            return obj({
                {"timing",std::move(timingObj)},
                {"boards",std::move(boardsObj)},
                {"exec_ships",std::move(shipsOut)}
            });
        }
        if(mode=="roulette"){
            return SynthRoulette::snapshotState(data,
                [](int bp){return mining&&mining->isBlueprintOwned(bp);},
                [](int bp){return mining&&mining->isBlueprintWanted(bp);});
        }
        return obj({});
    });
    SynthCompanion::setWorkspaceCommandHandler([](const Json& cmd, HWND dlgOwner)->bool{
        const std::string act=cmd.textOr("action");
        HWND parentWnd=dlgOwner?dlgOwner:(mining?mining->windowHandle():nullptr);
        if(act=="session_view"||act=="session_note"){command(cmd);return true;}
        if(act=="server_rename"){
            command(obj({{"action",str("name")},{"name",str(cmd.textOr("name"))}}));return true;
        }
        if(act=="server_cooldown"){
            command(obj({{"action",str("cooldown")},{"label",str(cmd.textOr("label"))},{"minutes",num(cmd.numberOr("minutes",60))}}));return true;
        }
        if(act=="session_export"){
            if(testing)return true;
            const bool csv=cmd.textOr("format")!="json";
            wchar_t path[32768]{};wcscpy_s(path,csv?L"SynthScan server history.csv":L"SynthScan server history.json");
            OPENFILENAMEW f{sizeof(f)};f.hwndOwner=parentWnd;f.lpstrFile=path;f.nMaxFile=32768;
            f.lpstrDefExt=csv?L"csv":L"json";f.lpstrFilter=csv?L"CSV file\0*.csv\0":L"JSON file\0*.json\0";
            f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST;
            if(!GetSaveFileNameW(&f))return true;
            Json out=cmd;out.members.push_back({"path",str(utf8(path))});command(out);return true;
        }
        if(act=="diary_view"||act=="diary_save"||act=="diary_delete"||act=="diary_merge"){command(cmd);return true;}
        if(act=="diary_toggle_auto_log"){
            write(data/L"diary_settings.json",obj({{"auto_log",boolean(flag(cmd,"enabled",true))}}));
            note="Automatic scan logging setting saved.";SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="diary_pick_screenshot"){
            if(testing)return true;
            wchar_t path[32768]{};OPENFILENAMEW f{sizeof(f)};f.hwndOwner=parentWnd;f.lpstrFile=path;f.nMaxFile=32768;
            f.lpstrFilter=L"Screenshot images\0*.png;*.jpg;*.jpeg;*.bmp\0";
            f.Flags=OFN_NOCHANGEDIR|OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST;
            if(GetOpenFileNameW(&f)){diaryPickedScreenshot=utf8(path);++diaryPickedSeq;SynthCompanion::nudgeRefresh();}
            return true;
        }
        if(act=="diary_share"){
            const std::string kind=cmd.textOr("export_kind","preview");
            Json out=obj({{"action",str("diary_share")},{"entry_id",field(cmd,"entry_id")},{"options",field(cmd,"options")}});
            if(kind=="png"||kind=="txt"){
                if(testing)return true;
                const bool asTxt=kind=="txt";
                wchar_t path[32768]{};wcscpy_s(path,asTxt?L"SynthScan mining memory.txt":L"SynthScan mining memory.png");
                OPENFILENAMEW f{sizeof(f)};f.hwndOwner=parentWnd;f.lpstrFile=path;f.nMaxFile=32768;
                f.lpstrDefExt=asTxt?L"txt":L"png";
                f.lpstrFilter=asTxt?L"Text summary\0*.txt\0":L"PNG share card\0*.png\0";
                f.Flags=OFN_OVERWRITEPROMPT|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST;
                if(!GetSaveFileNameW(&f))return true;
                out.members.push_back({"destination",str(utf8(path))});
            }
            command(out);return true;
        }
        if(act=="settings_save_general"){
            scanOnLaunch=flag(cmd,"scan_on_launch",scanOnLaunch);
            showSession=flag(cmd,"session_strip",showSession);
            snareAlerts=flag(cmd,"snare_alerts",snareAlerts);
            bool wantHud=flag(cmd,"show_hud",hudVisible);
            showHud(wantHud);applyHotkey();saveSettings();
            settingsWebNote="Startup & HUD settings saved.";
            if(mining)InvalidateRect(mining->windowHandle(),nullptr,FALSE);
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="auto_launch_save"){
            const std::string mode=cmd.textOr("mode");
            if(mode!="launcher"&&mode!="game"&&mode!="off"){
                settingsWebNote="Choose RSI Launcher, Star Citizen, or no automatic launch.";
            }else if(testing){
                settingsWebNote="Automatic launch choice selected for this test session.";
            }else if(controlProcess){
                settingsWebNote="A Windows setup action is already running.";
            }else if(!spawnPython(L"native_control.py",{L"--auto-launch-mode",wide(mode)},&controlProcess)){
                settingsWebNote="Could not start the automatic launch setup helper.";
            }else{
                settingsWebNote="Updating the Windows process trigger…";
                controlCompleted="Automatic launch setting updated.";
            }
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="settings_save_hotkeys"){
            HudHotkeys::Config candidate=hudKeys;
            candidate.enabled=flag(cmd,"enabled",false);
            candidate.gameOnly=flag(cmd,"game_only",true);
            candidate.toggle={unsigned(std::max(0.0,cmd.numberOr("toggle_key",0))),unsigned(std::max(0.0,cmd.numberOr("toggle_modifiers",0)))};
            candidate.cycle={unsigned(std::max(0.0,cmd.numberOr("cycle_key",0))),unsigned(std::max(0.0,cmd.numberOr("cycle_modifiers",0)))};
            auto err=HudHotkeys::error(candidate);
            if(!err.empty()){settingsWebNote=err;SynthCompanion::nudgeRefresh();return true;}
            if(!write(data/L"hud_hotkeys.json",HudHotkeys::encodeConfig(candidate))){
                settingsWebNote="Could not save shortcuts; previous settings retained.";
            }else{
                hudKeys=candidate;keyError.clear();hudKeyGate=HudHotkeys::Gate{};hudKeyGate.suppressedUntil=GetTickCount64()+250;
                resetHotkeyRegistration();settingsWebNote=utf8(hotkeyStatus());
            }
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="settings_save_privacy"){
            auto policy=CapturePrivacy::policy();
            policy.paused=flag(cmd,"paused",policy.paused);
            policy.pauseUnfocused=flag(cmd,"pause_unfocused",policy.pauseUnfocused);
            CapturePrivacy::set(policy);
            auto p=read(data/L"capture_privacy.json",4096);
            if(p.kind!=Json::Kind::Object)p=obj({{"schema",num(1)}});
            bool allow=flag(cmd,"account_access",false),found=false;
            for(auto& pair:p.members)if(pair.first=="account_access"){pair.second=boolean(allow);found=true;}
            if(!found)p.members.push_back({"account_access",boolean(allow)});
            write(data/L"capture_privacy.json",p);
            settingsWebNote="Privacy & capture preferences updated.";
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="settings_save_uex"){
            if(cmd.textOr("operation")=="disconnect"){
                if(mining)mining->triggerUexAccount(2,"");else SCMiner::UexKey::forget();
                settingsWebNote="UEX account disconnected.";
            }else{
                std::string key=cmd.textOr("text");
                key.erase(std::remove_if(key.begin(),key.end(),[](unsigned char c){return std::isspace(c)!=0;}),key.end());
                if(!SCMiner::UexReports::keyLooksRight(key)){
                    settingsWebNote="Enter a valid 40-character UEX Secret Key from uexcorp.space/api/my-apps.";
                }else{
                    if(mining)mining->triggerUexAccount(1,key);else SCMiner::UexKey::save(key);
                    settingsWebNote="UEX account connected and encrypted locally.";
                }
            }
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="settings_open_privacy_preview"){
            SynthPrivacy::show(SynthHome::pageHost(),data);return true;
        }
        if(act=="settings_open_modules"){
            if(testing)command(obj({{"action",str("modules")}}));
            else spawnPython(L"module_ui.py",{});
            return true;
        }
        if(act=="acceptance_save_prefs"){
            Json changed=obj({
                {"enabled",boolean(flag(cmd,"enabled",false))},
                {"party_enabled",boolean(flag(cmd,"party_enabled",false))},
                {"friend_enabled",boolean(flag(cmd,"friend_enabled",false))},
                {"hide_global_chat",boolean(flag(cmd,"hide_global_chat",false))},
                {"hide_hud_alerts",boolean(flag(cmd,"hide_hud_alerts",false))}
            });
            if(!write(data/L"contract_share_preferences.json",changed)){
                settingsWebNote="Could not save automations settings.";
            }else{
                settingsWebNote="Saved. The background watcher applies this setting immediately.";
            }
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="nav_arm"||act=="nav_select"||act=="nav_cancel"||act=="nav_delete"){
            command(cmd);return true;
        }
        if(act=="nav_export"||act=="nav_import"){
            if(testing)return true;
            const bool save=act=="nav_export";
            wchar_t path[32768]=L"SynthScan rock bookmark.json";
            OPENFILENAMEW f{sizeof(f)};f.hwndOwner=parentWnd;f.lpstrFile=path;f.nMaxFile=32768;
            f.lpstrDefExt=L"json";f.lpstrFilter=L"Rock bookmark\0*.json\0";
            f.Flags=OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|(save?OFN_OVERWRITEPROMPT:OFN_FILEMUSTEXIST);
            if(!(save?GetSaveFileNameW(&f):GetOpenFileNameW(&f)))return true;
            Json out=cmd;out.members.push_back({"path",str(utf8(path))});
            command(out);return true;
        }
        if(act=="directory_view"){
            const std::string t=cmd.textOr("mode");
            if(t=="items"||t=="vehicles")dirTab=t;
            if(!flag(cmd,"switch_tab",false)){
                auto& st=activeDirState(dirTab);
                st.query=cmd.textOr("query");
                const std::string kf=cmd.textOr("kind_filter","All");
                st.kind=kf.empty()?"All":kf;
                const std::string cat=cmd.textOr("category","All categories");
                st.category=cat.empty()?"All categories":cat;
                const std::string mfg=cmd.textOr("manufacturer","All manufacturers");
                st.manufacturer=mfg.empty()?"All manufacturers":mfg;
                st.sortCol=int(cmd.numberOr("sort_col",-1));
                st.sortDesc=flag(cmd,"sort_desc",false);
                st.selectedId=cmd.textOr("selected_id");
            }else{
                dirExternalSync=true;
            }
            SynthCompanion::nudgeRefresh();return true;
        }
        if(act=="directory_toggle_favorite"){
            const std::string key=cmd.textOr("entry_id");
            if(!key.empty()){
                if(favorites.count(key))favorites.erase(key);else favorites.insert(key);
                Json list=arr();for(const auto& k:favorites)list.items.push_back(str(k));
                write(data/L"workspace_favorites.json",list);
                SynthCompanion::nudgeRefresh();
            }
            return true;
        }
        if(act=="directory_toggle_manual_ship"){
            const std::string key=cmd.textOr("entry_id");
            const bool eligible=std::any_of(field(library,"rows").items.begin(),field(library,"rows").items.end(),[&](const Json& row){
                const auto category=row.textOr("category");
                return row.textOr("id")==key&&(category=="Wikelo Barter Ships"||category=="Executive Hangar Rewards");
            });
            if(eligible&&!key.empty()){
                if(manualShipOwned.count(key))manualShipOwned.erase(key);else manualShipOwned.insert(key);
                Json list=arr();for(const auto& id:manualShipOwned)list.items.push_back(str(id));
                write(data/L"workspace_manual_ships.json",list);
                SynthCompanion::nudgeRefresh();
            }
            return true;
        }
        if(act=="hangar_open_hud"){
            SynthPages::release(mining->windowHandle());
            setMode(3);
            if(!mining->isOverlayMode())mining->toggleOverlayMode();
            setActivityExpanded(true);showHud(true);modeControls();
            return true;
        }
        if(act=="hangar_refresh_timing"){
            write(data/L"hangar_update_command.json",obj({{"id",str(std::to_string(GetTickCount64()))},{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())}}));
            SynthCompanion::nudgeRefresh();
            return true;
        }
        if(act=="hangar_board_cmd"){
            updateBoardHud();
            const std::string op=cmd.textOr("board_op");
            if(op=="adjust"||op=="add_set"||op=="use_set"||op=="undo_set"){
                Json req=obj({{"action",str(op)}});
                if(op=="adjust"){
                    req.members.push_back({"index",num(cmd.numberOr("index",0))});
                    req.members.push_back({"delta",num(cmd.numberOr("delta",0))});
                }
                queueBoardEdit(req);
                SynthCompanion::nudgeRefresh();
            }
            return true;
        }
        if(act=="hangar_open_finder"){
            auto name=cmd.textOr("ship_name");
            if(!name.empty())openInDirectory(wide(name),L"Ship");
            return true;
        }
        if(act=="roulette_save_prefs"){
            const auto* prefs=cmd.find("category_prefs");
            SynthRoulette::setCategoryPrefs(data,prefs?*prefs:obj({}));
            SynthCompanion::nudgeRefresh();
            return true;
        }
        if(act=="roulette_shuffle"){
            SynthRoulette::reshufflePools(data,
                [](int bp){return mining&&mining->isBlueprintOwned(bp);},
                [](int bp){return mining&&mining->isBlueprintWanted(bp);});
            SynthCompanion::nudgeRefresh();
            return true;
        }
        if(act=="roulette_jump"){
            const std::string navKind=cmd.textOr("nav_kind");
            const int bpIndex=int(cmd.numberOr("blueprint_index",-1));
            const std::wstring target=wide(cmd.textOr("target"));
            if(navKind=="blueprint"&&bpIndex>=0&&mining){
                SynthHome::navigate("blueprints");
                mining->openBlueprintRecipe(bpIndex);
            }else if(navKind=="ship_finder"){
                openInDirectory(target,L"Ship");
            }else if(navKind=="item_finder"){
                openInDirectory(target,L"All");
            }else if(navKind=="planner_ore"&&mining){
                SynthHome::navigate("mining_tools");
                mining->openOreInPlanner(utf8(target));
            }else if(!navKind.empty()){
                SynthHome::navigate(navKind);
            }
            return true;
        }
        return false;
    });
    SynthFinder::initialize(gui->windowHandle(),data,std::move(ownership));SynthFinder::prepare(library);
    {
        std::error_code kkErr;
        auto kkPath=data/L"knick_knacks_state.json";
        if(std::filesystem::exists(kkPath,kkErr)){
            auto kkData=read(kkPath,16*1024*1024);
            if(kkData.kind==Json::Kind::Object&&kkData.find("items")!=nullptr){
                knickKnacksStamp=std::filesystem::last_write_time(kkPath,kkErr);
                knickKnacksLoaded=true;
                SynthFinder::setInventory(kkData);
            }
        }
    }
    SynthScanDiary::initialize(gui->windowHandle(),data,testing,[](Json value){command(value);});
    SynthScanNav::initialize(gui->windowHandle(),testing,[](Json value){command(value);});
    background=CreateSolidBrush(BG);card=CreateSolidBrush(CARD);
    font=CreateFontW(-px(15),0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
    titleFont=CreateFontW(-px(24),0,0,0,FW_SEMIBOLD,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Bahnschrift");
    WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=hostProc;wc.lpszClassName=L"SynthScanHost";RegisterClassW(&wc);host=CreateWindowW(wc.lpszClassName,L"SynthScan services",0,0,0,0,0,nullptr,nullptr,wc.hInstance,nullptr);
    sessionRail.initialize(host,data,[]{setActivityExpanded(!activityExpanded);});
    SetWindowSubclass(gui->windowHandle(),mainSubclass,1,0);SetWindowTextW(GetDlgItem(gui->windowHandle(),1017),L"More");if(!testing)foregroundHook=SetWinEventHook(EVENT_SYSTEM_FOREGROUND,EVENT_SYSTEM_FOREGROUND,nullptr,foregroundChanged,0,0,WINEVENT_OUTOFCONTEXT);applyHotkey();SetTimer(host,1,500,nullptr);SetTimer(host,SESSION_RAIL_INPUT_TIMER,40,nullptr);
    if(!testing){
        job=CreateJobObjectW(nullptr,nullptr);if(job){JOBOBJECT_EXTENDED_LIMIT_INFORMATION info{};info.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE|JOB_OBJECT_LIMIT_BREAKAWAY_OK;SetInformationJobObject(job,JobObjectExtendedLimitInformation,&info,sizeof(info));}
        std::error_code error;std::filesystem::remove(data/L"bridge_stop.json",error);
        if(!spawnPython(L"native_bridge.py",{L"--data-dir",data.wstring(),L"--owner",std::to_wstring(GetCurrentProcessId()),L"--native",(SCMiner::AppPaths::program()/L"SynthScan.exe").wstring()},&bridgeProcess))note="Could not start session services. Check native_runtime.json.";
        tray.cbSize=sizeof(tray);tray.hWnd=host;tray.uID=1;tray.uFlags=NIF_MESSAGE|NIF_ICON|NIF_TIP;tray.uCallbackMessage=TRAY;tray.hIcon=LoadIconW(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDI_APPICON));wcscpy_s(tray.szTip,L"SynthScan");Shell_NotifyIconW(NIM_ADD,&tray);
    }
#ifdef SYNTHSCAN_NO_SCREEN_READING
    scanOnLaunch=false;miningResume=false;
#endif
    if(activityMode()&&text(GetDlgItem(gui->windowHandle(),1002))==L"Live on"){bool p=pirate,q=quest,h=hangars,f=finder;pirate=false;quest=false;hangars=false;finder=false;SendMessageW(gui->windowHandle(),WM_COMMAND,MAKEWPARAM(1002,BN_CLICKED),0);pirate=p;quest=q;hangars=h;finder=f;}
    modeControls();
    // Manual launches must load the saved pop-out origin before the first
    // shortcut opens it, just as automatic launches do.
    gui->restoreOverlayPlacement();
    ShowWindow(gui->windowHandle(),SW_HIDE);
    if(isAutomatic){
        LONG_PTR style=GetWindowLongPtrW(gui->windowHandle(),GWL_EXSTYLE);SetWindowLongPtrW(gui->windowHandle(),GWL_EXSTYLE,style|WS_EX_NOACTIVATE);
        if(!gui->isOverlayMode())gui->toggleOverlayMode(false);
        if((scanOnLaunch&&!pirate&&!quest&&!hangars&&!finder)!=(text(GetDlgItem(gui->windowHandle(),1002))==L"Live on"))SendMessageW(gui->windowHandle(),WM_COMMAND,MAKEWPARAM(1002,BN_CLICKED),0);
        modeControls();
        if(gui->isOverlayMode()){
            ShowWindow(gui->windowHandle(),HudVisibility::shouldShow(hudVisible,activityExpanded,gameHudReady())?SW_SHOWNOACTIVATE:SW_HIDE);
            gui->updateClickThrough();
            gui->keepOverlayAboveGame(true);
        }else{
            ShowWindow(gui->windowHandle(),SW_HIDE);
        }
    }else if(!testing){
        ShowWindow(gui->windowHandle(),SW_HIDE);
        desktop();
        if(std::filesystem::exists(startupLink())&&!launchTriggerInstalled()&&!controlProcess){
            if(spawnPython(L"native_control.py",{L"--install"},&controlProcess)){
                settingsWebNote="Upgrading auto-launch to zero-background mode…";
                controlCompleted="Zero-background launch trigger enabled.";
            }
        }
    }
}
void workspace(int tab){
    if(!HudModules::workspaceAvailable(releaseConfig(),tab,SynthEdition::screenReading))return;
    if(!panel||!IsWindow(panel)){WNDCLASSW wc{};wc.hInstance=GetModuleHandleW(nullptr);wc.lpfnWndProc=panelProc;wc.hCursor=LoadCursor(nullptr,IDC_ARROW);wc.hbrBackground=background;wc.lpszClassName=L"SynthScanWorkspace";RegisterClassW(&wc);panel=CreateWindowExW(0,wc.lpszClassName,L"SynthScan workspace",WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX|WS_CLIPCHILDREN,-32000,-32000,px(884),px(695),mining?mining->windowHandle():nullptr,nullptr,wc.hInstance,nullptr);SetWindowDisplayAffinity(panel,WDA_EXCLUDEFROMCAPTURE);BOOL dark=TRUE;DwmSetWindowAttribute(panel,20,&dark,sizeof(dark));}
    if(testing){rebuild(tab);SetWindowPos(panel,HWND_BOTTOM,-32000,-32000,0,0,SWP_NOSIZE|SWP_NOACTIVATE);ShowWindow(panel,SW_SHOWNOACTIVATE);}
    else if(SynthHome::visible()){rebuild(tab);SynthPages::mount(panel,px(100));}
    else{rebuild(tab);ShowWindow(panel,SW_SHOW);SetForegroundWindow(panel);}
}
std::string refineryNotice(){return !activityMode()&&HudModules::installed(releaseConfig(),"mining_tools",SynthEdition::screenReading)?field(state,"home").textOr("refinery_notice"):"";}
bool sessionStatsVisible(){return false;}
int sessionHeight(){return !attached?0:(sessionStatsVisible()?44:0)+(refineryNotice().empty()?0:18);}
void drawFinder(Gdiplus::Graphics& g,float width,float height,float scale){
    Gdiplus::SolidBrush ink(HudTheme::Text);
    Gdiplus::Font title(L"Segoe UI",15*scale,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);
    g.DrawString(L"FINDER",-1,&title,Gdiplus::PointF(16*scale,10*scale),&ink);
}
void drawHangars(Gdiplus::Graphics& g,float width,float height,float scale){
    if(hangarBoards){
        const bool ready=boardReady();const float logicalWidth=width/scale;
        auto label=[&](const std::wstring& text,float x,float y,float w,float h,float size,Gdiplus::Color color,bool centre=false){
            Gdiplus::Font font(L"Segoe UI",size*scale,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);Gdiplus::SolidBrush ink(color);
            Gdiplus::StringFormat format;format.SetTrimming(Gdiplus::StringTrimmingEllipsisCharacter);if(centre)format.SetAlignment(Gdiplus::StringAlignmentCenter);
            g.DrawString(text.c_str(),-1,&font,Gdiplus::RectF(x*scale,y*scale,w*scale,h*scale),&format,&ink);
        };
        label(L"COMP BOARDS",18,10,205,22,11,HudTheme::Muted);
        int fullSets=int(boardHud.numberOr("complete_sets"));
        label(ready?std::to_wstring(fullSets)+(fullSets==1?L" full set":L" full sets"):L"Full sets —",18,40,250,34,24,HudTheme::Text);
        label(ready?std::to_wstring(int(boardHud.numberOr("total")))+L" boards total":L"Counts unavailable",logicalWidth-158,53,140,22,11,HudTheme::Faint);
        label(L"One of every board makes a full set",18,77,logicalWidth-36,18,10,HudTheme::Muted);
        const wchar_t* locations[]={L"Checkmate",L"Checkmate",L"Checkmate",L"Orbituary",L"Ruin Station",L"Ruin Station",L"Orbituary"};
        for(int i=0;i<7;++i){
            float y=98+i*26;label(L"Board "+std::to_wstring(i+1),18,y,82,21,12,HudTheme::Text);
            label(locations[i],110,y,150,21,11,HudTheme::Faint);
            int cnt=ready?int(field(boardHud,"counts").items[i].number):0;
            label(ready?std::to_wstring(cnt)+L"×":L"—",logicalWidth-78,y,60,21,13,cnt>0?Gdiplus::Color(255,125,211,174):HudTheme::Faint,true);
        }
        std::string message=!ready?"Inventory unavailable. Waiting for Knick-Knacks sync.":flag(boardHud,"auto_synced")?"Auto-detected from live Star Citizen storage.":"Waiting for live Knick-Knacks sync to populate Comp-Boards 1–7.";
        label(wide(message),18,298,logicalWidth-36,34,10,HudTheme::Muted);
        return;
    }
    const auto model=read(data/L"hangar_hud.json",16384);
    const bool fresh=model.numberOr("owner_pid")==GetCurrentProcessId()&&epoch()-model.numberOr("at")>=0&&epoch()-model.numberOr("at")<4;
    auto& image=hangarImage;
    static std::filesystem::file_time_type stamp{};
    std::error_code error;auto path=data/L"hangar_hud.png";auto changed=std::filesystem::last_write_time(path,error);
    if(fresh&&!error&&(!image||changed!=stamp)){
        std::ifstream file(path,std::ios::binary);std::vector<char> bytes((std::istreambuf_iterator<char>(file)),{});
        if(!bytes.empty()&&bytes.size()<1024*1024){
            HGLOBAL memory=GlobalAlloc(GMEM_MOVEABLE,bytes.size());
            if(memory){void* buffer=GlobalLock(memory);if(buffer){memcpy(buffer,bytes.data(),bytes.size());GlobalUnlock(memory);IStream* stream=nullptr;
                if(SUCCEEDED(CreateStreamOnHGlobal(memory,TRUE,&stream))){
                    {std::unique_ptr<Gdiplus::Bitmap> decoded(Gdiplus::Bitmap::FromStream(stream));
                        if(decoded&&decoded->GetLastStatus()==Gdiplus::Ok&&decoded->GetWidth()==860&&decoded->GetHeight()==300){
                            Gdiplus::Rect rect(0,0,860,300);image.reset(decoded->Clone(rect,PixelFormat32bppPARGB));stamp=changed;
                        }}
                    stream->Release();
                }else GlobalFree(memory);
            }else GlobalFree(memory);}
        }
    }
    if(fresh&&image){g.DrawImage(image.get(),Gdiplus::RectF(0,0,width,150*scale));return;}
    Gdiplus::SolidBrush ink(Gdiplus::Color(255,199,178,140)),muted(HudTheme::Muted);
    Gdiplus::Font title(L"Segoe UI",11*scale,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel),body(L"Segoe UI",13*scale,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);
    g.DrawString(L"PYAM / EXECUTIVE",-1,&title,Gdiplus::PointF(18*scale,12*scale),&ink);
    g.DrawString(L"Timing unavailable · waiting for sync",-1,&body,Gdiplus::PointF(18*scale,62*scale),&muted);
}
int compboardHudPreview(const std::filesystem::path& output){
    // Bitmap only: no windows, game queries, captures, input or saved counts.
    Gdiplus::GdiplusStartupInput input;ULONG_PTR token=0;
    if(Gdiplus::GdiplusStartup(&token,&input,nullptr)!=Gdiplus::Ok)return 2;
    bool saved=false,fit=true;auto oldHud=boardHud;bool oldView=hangarBoards;auto oldNote=boardNote;
    {
        Json counts=arr();for(int count:{4,2,3,8,7,6,5})counts.items.push_back(num(count));
        boardHud=obj({{"owner_pid",num(GetCurrentProcessId())},{"at",num(epoch())},{"revision",num(1)},{"counts",counts},{"complete_sets",num(2)},{"total",num(35)},{"auto_synced",SynthScan::boolean(true)}});
        hangarBoards=true;boardNote="Auto-detected from live Star Citizen storage.";
        Gdiplus::Bitmap bitmap(860,780,PixelFormat32bppARGB);Gdiplus::Graphics g(&bitmap);
        g.ScaleTransform(2,2);g.SetTextRenderingHint(Gdiplus::TextRenderingHintAntiAliasGridFit);
        HudTheme::backdrop(g,{0,0,430,390});drawHangars(g,430,360,1);
        auto button=[&](const wchar_t* text,CompboardHud::Rect rect){
            Gdiplus::RectF face(float(rect.x),float(rect.y),float(rect.width),float(rect.height));
            Gdiplus::SolidBrush fill(HudTheme::Top),ink(HudTheme::Text);Gdiplus::Pen border(HudTheme::Border);
            g.FillRectangle(&fill,face);g.DrawRectangle(&border,face);
            Gdiplus::Font font(L"Segoe UI",11,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);Gdiplus::StringFormat format;
            format.SetAlignment(Gdiplus::StringAlignmentCenter);format.SetLineAlignment(Gdiplus::StringAlignmentCenter);g.DrawString(text,-1,&font,face,&format,&ink);
        };
        {auto rect=CompboardHud::control(31930);fit&=rect.x>=0&&rect.x+rect.width<=430&&rect.y+rect.height<=360;button(CompboardHud::caption(31930,true),rect);}
        button(L"More",{320,8,52,20});button(L"Full",{376,8,46,20});
        const wchar_t* tabs[]={L"Mining",L"Flight / Piracy",L"Missions",L"Hangars",L"Finder"};for(int i=0;i<5;++i)button(tabs[i],{8+84*i,363,80,22});
        const CLSID png={0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0x00,0x00,0xf8,0x1e,0xf3,0x2e}};
        saved=bitmap.Save(output.c_str(),&png,nullptr)==Gdiplus::Ok;
    }
    boardHud=oldHud;hangarBoards=oldView;boardNote=oldNote;Gdiplus::GdiplusShutdown(token);return saved&&fit?0:3;
}
void drawQuesting(Gdiplus::Graphics& g,float width,float height,float scale){
    const bool bridgeFresh=testing||(epoch()-lastStateAt>=0&&epoch()-lastStateAt<4&&state.numberOr("owner_pid")==GetCurrentProcessId());
    const bool ledgerFresh=testing||(epoch()-missionHud.numberOr("written_at")>=0&&epoch()-missionHud.numberOr("written_at")<15&&missionHud.numberOr("owner_pid")==GetCurrentProcessId());
    MissionHud::draw(g,width,scale,missionTab,missionHud,bridgeFresh?field(state,"questing"):Json{},epoch(),ledgerFresh);
}
void drawPiracy(Gdiplus::Graphics& g,float width,float height,float scale){
    Gdiplus::SolidBrush ink(HudTheme::Text),accent(HudTheme::modeAccent(1)),muted(HudTheme::Muted),faint(HudTheme::Faint),green(Gdiplus::Color(255,83,208,159)),cyan(Gdiplus::Color(255,98,204,255));
    Gdiplus::Pen border(HudTheme::Border);

    auto parseHex = [](const std::string& hex, Gdiplus::Color fallback) -> Gdiplus::Color {
        if(hex.size() == 7 && hex[0] == '#') {
            int r = 0, gr = 0, b = 0;
            if(sscanf_s(hex.c_str() + 1, "%02x%02x%02x", &r, &gr, &b) == 3) {
                return Gdiplus::Color(255, (BYTE)r, (BYTE)gr, (BYTE)b);
            }
        }
        return fallback;
    };

    auto addRRect = [](Gdiplus::GraphicsPath& path, const Gdiplus::RectF& r, float radius) {
        float d = 2.0f * radius;
        if (d > r.Width) d = r.Width;
        if (d > r.Height) d = r.Height;
        path.AddArc(r.X, r.Y, d, d, 180, 90);
        path.AddArc(r.X + r.Width - d, r.Y, d, d, 270, 90);
        path.AddArc(r.X + r.Width - d, r.Y + r.Height - d, d, d, 0, 90);
        path.AddArc(r.X, r.Y + r.Height - d, d, d, 90, 90);
        path.CloseFigure();
    };

    auto fillRRect = [&](const Gdiplus::RectF& r, float radius, const Gdiplus::Color& color) {
        Gdiplus::GraphicsPath path;
        addRRect(path, r, radius);
        Gdiplus::SolidBrush b(color);
        g.FillPath(&b, &path);
    };

    auto strokeRRect = [&](const Gdiplus::RectF& r, float radius, const Gdiplus::Color& color, float penW = 1.0f) {
        Gdiplus::GraphicsPath path;
        addRRect(path, r, radius);
        Gdiplus::Pen p(color, penW * scale);
        g.DrawPath(&p, &path);
    };

    auto text = [&](const std::string& value, float x, float y, float size, Gdiplus::Brush* brush, float span = 0, bool bold = false, bool center = false) {
        Gdiplus::Font f(L"Segoe UI", size * scale, bold ? Gdiplus::FontStyleBold : Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
        Gdiplus::StringFormat format;
        format.SetFormatFlags(Gdiplus::StringFormatFlagsNoWrap);
        format.SetTrimming(Gdiplus::StringTrimmingEllipsisCharacter);
        if (center) format.SetAlignment(Gdiplus::StringAlignmentCenter);
        g.DrawString(wide(value).c_str(), -1, &f, Gdiplus::RectF(x * scale, y * scale, (span > 0 ? span : width / scale - x - 12) * scale, (size + 10) * scale), &format, brush);
    };

    auto headText = [&](const std::string& value, float x, float y, float size, Gdiplus::Brush* brush, float span = 0, bool bold = false, bool center = false) {
        Gdiplus::Font f(L"Bahnschrift", size * scale, bold ? Gdiplus::FontStyleBold : Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
        Gdiplus::StringFormat format;
        format.SetFormatFlags(Gdiplus::StringFormatFlagsNoWrap);
        format.SetTrimming(Gdiplus::StringTrimmingEllipsisCharacter);
        if (center) format.SetAlignment(Gdiplus::StringAlignmentCenter);
        g.DrawString(wide(value).c_str(), -1, &f, Gdiplus::RectF(x * scale, y * scale, (span > 0 ? span : width / scale - x - 12) * scale, (size + 10) * scale), &format, brush);
    };

    auto fmtSec = [](int total_s) -> std::string {
        if (total_s <= 0) return "0s";
        int h = total_s / 3600;
        int m = (total_s % 3600) / 60;
        int s = total_s % 60;
        std::ostringstream out;
        if (h > 0) out << h << "h " << m << "m";
        else if (m > 0) out << m << "m " << s << "s";
        else out << s << "s";
        return out.str();
    };

    auto fmtClock = [](int sec) -> std::string {
        std::ostringstream out;
        out << std::setfill('0') << std::setw(2) << sec / 3600 << ":"
            << std::setfill('0') << std::setw(2) << (sec / 60) % 60 << ":"
            << std::setfill('0') << std::setw(2) << sec % 60;
        return out.str();
    };

    const float logicalWidth = width / scale;
    const bool fresh = testing || (epoch() - lastStateAt < 4 && state.numberOr("owner_pid") == GetCurrentProcessId());
    const bool joined = fresh && !state.textOr("session_token").empty();
    const auto& watch = field(state, "piracy_watch");
    const auto& flight = field(state, "flight").kind == Json::Kind::Object ? field(state, "flight") : field(watch, "flight");
    const auto& logged = field(state, "interdictions");
    const int waitSec = joined ? int(watch.numberOr("waiting_s")) : 0;
    const bool waitActive = flag(watch, "waiting_active");

    const std::string fState = flight.textOr("state", "ON_FOOT");
    std::string shipName = flight.textOr("active_ship", "--");
    if(shipName.empty() || shipName == "--") shipName = "No Vessel Boarded";
    const int helmS = int(flight.numberOr("active_helm_s"));
    const int jumps = int(flight.numberOr("active_jumps"));
    const int contracts = int(flight.numberOr("active_contracts"));

    if (logicalWidth >= 600) {
        // Desktop Companion / Workspace View (logicalWidth ~ 816)
        headText("FLIGHT / PIRACY TELEMETRY", 10, 6, 14, &accent, 260, true);
        text("AVIONICS & INTERDICTION RADAR", 274, 9, 10, &muted, 220);
        drawJurisdictionBadge(g, jurisdictionBadgeModel(state, joined, epoch()), logicalWidth - 280, 4, 270, scale, epoch());

        // Row of 3 Cards: Active Sortie, Career Avionics, Snare/Wait
        // Card 1: Active Sortie
        fillRRect(Gdiplus::RectF(10 * scale, 34 * scale, 265 * scale, 76 * scale), 6 * scale, Gdiplus::Color(230, 20, 26, 38));
        strokeRRect(Gdiplus::RectF(10 * scale, 34 * scale, 265 * scale, 76 * scale), 6 * scale, HudTheme::Border);
        text("ACTIVE FLIGHT", 20, 40, 9, &muted, 110);
        if (fState == "IN_FLIGHT") {
            fillRRect(Gdiplus::RectF(145 * scale, 39 * scale, 120 * scale, 17 * scale), 4 * scale, Gdiplus::Color(60, 103, 213, 154));
            text("● IN FLIGHT", 145, 41, 9, &green, 120, true, true);
        } else if (fState == "BOARDED") {
            fillRRect(Gdiplus::RectF(145 * scale, 39 * scale, 120 * scale, 17 * scale), 4 * scale, Gdiplus::Color(60, 98, 204, 255));
            text("● ABOARD", 145, 41, 9, &cyan, 120, true, true);
        } else {
            fillRRect(Gdiplus::RectF(145 * scale, 39 * scale, 120 * scale, 17 * scale), 4 * scale, Gdiplus::Color(45, 136, 149, 164));
            text("○ ON FOOT", 145, 41, 9, &faint, 120, false, true);
        }
        headText(shipName, 20, 58, 13, &ink, 245, true);
        std::string liveStats = "Helm: " + fmtSec(helmS) + " · " + std::to_string(jumps) + (jumps == 1 ? " jump" : " jumps") + " · " + std::to_string(contracts) + (contracts == 1 ? " contract" : " contracts");
        text(liveStats, 20, 84, 9, &muted, 245);

        // Card 2: Career Avionics
        fillRRect(Gdiplus::RectF(285 * scale, 34 * scale, 245 * scale, 76 * scale), 6 * scale, Gdiplus::Color(230, 20, 26, 38));
        strokeRRect(Gdiplus::RectF(285 * scale, 34 * scale, 245 * scale, 76 * scale), 6 * scale, HudTheme::Border);
        text("CAREER FLIGHT AVIONICS", 295, 40, 9, &muted, 225);
        int totalHelm = int(flight.numberOr("total_helm_s"));
        headText(fmtSec(totalHelm), 295, 56, 19, &cyan, 225, true);
        int totalSorties = int(flight.numberOr("total_sorties"));
        int totalJumps = int(flight.numberOr("total_jumps"));
        int totalLosses = int(flight.numberOr("total_losses"));
        std::string careerStats = std::to_string(totalSorties) + " flights · " + std::to_string(totalJumps) + " jumps · " + std::to_string(totalLosses) + " losses";
        text(careerStats, 295, 84, 9, &muted, 225);

        // Card 3: Snare / Interdiction Watch
        fillRRect(Gdiplus::RectF(540 * scale, 34 * scale, 266 * scale, 76 * scale), 6 * scale, Gdiplus::Color(230, 20, 26, 38));
        strokeRRect(Gdiplus::RectF(540 * scale, 34 * scale, 266 * scale, 76 * scale), 6 * scale, HudTheme::Border);
        text("MANUAL WAIT · " + std::string(waitActive ? "RUNNING" : "PAUSED"), 550, 40, 9, waitActive ? &green : &muted, 246);
        headText(fmtClock(waitSec), 550, 56, 19, waitActive ? &ink : &muted, 246, true);
        int repCount = joined ? int(logged.numberOr("current_count")) : 0;
        std::string repStr = std::to_string(repCount) + " logged interdiction report(s)";
        text(repStr, 550, 84, 9, repCount > 0 ? &accent : &muted, 246);

        // Section 2: Fleet Proportional Bar Chart (Left) & Recent Sorties Ledger (Right)
        // Left Column: Fleet Bar Chart
        fillRRect(Gdiplus::RectF(10 * scale, 118 * scale, 390 * scale, 246 * scale), 6 * scale, Gdiplus::Color(210, 16, 22, 32));
        strokeRRect(Gdiplus::RectF(10 * scale, 118 * scale, 390 * scale, 246 * scale), 6 * scale, HudTheme::Border);
        headText("FLEET FLIGHT DISTRIBUTION", 20, 126, 11, &accent, 240, true);
        text("HOURS BY HULL", 295, 128, 9, &faint, 95, false, true);

        const auto& fleet = field(flight, "fleet").items;
        if (fleet.empty()) {
            text("No flight history recorded yet.", 20, 175, 11, &muted, 360);
            text("Board and fly any ship in Star Citizen to build your avionics profile.", 20, 200, 9, &faint, 360);
        } else {
            for (size_t i = 0; i < fleet.size() && i < 4; ++i) {
                const auto& row = fleet[i];
                float yPos = 152.0f + float(i) * 47.0f;
                Gdiplus::Color shipCol = parseHex(row.textOr("color"), Gdiplus::Color(255, 98, 204, 255));
                fillRRect(Gdiplus::RectF(20 * scale, (yPos + 4) * scale, 7 * scale, 7 * scale), 3.5f * scale, shipCol);
                text(row.textOr("name"), 32, yPos, 11, &ink, 240, true);
                int sec = int(row.numberOr("seconds"));
                int pct = int(row.numberOr("pct"));
                std::string durStr = fmtSec(sec) + " (" + std::to_string(pct) + "%)";
                text(durStr, 275, yPos, 10, &muted, 115, false, true);

                float trackW = 360.0f, trackH = 6.0f;
                fillRRect(Gdiplus::RectF(20 * scale, (yPos + 18) * scale, trackW * scale, trackH * scale), 3.0f * scale, Gdiplus::Color(255, 28, 36, 50));
                float fillW = std::clamp((float(pct) / 100.0f) * trackW, (pct > 0 ? 5.0f : 0.0f), trackW);
                fillRRect(Gdiplus::RectF(20 * scale, (yPos + 18) * scale, fillW * scale, trackH * scale), 3.0f * scale, shipCol);

                int sCount = int(row.numberOr("sorties"));
                int jCount = int(row.numberOr("jumps"));
                int cCount = int(row.numberOr("contracts"));
                std::string sub = std::to_string(sCount) + " flights · " + std::to_string(jCount) + " quantum jumps · " + std::to_string(cCount) + " contracts";
                text(sub, 20, yPos + 28, 9, &faint, 360);
            }
        }

        // Right Column: Recent Sorties Ledger
        fillRRect(Gdiplus::RectF(416 * scale, 118 * scale, 390 * scale, 246 * scale), 6 * scale, Gdiplus::Color(210, 16, 22, 32));
        strokeRRect(Gdiplus::RectF(416 * scale, 118 * scale, 390 * scale, 246 * scale), 6 * scale, HudTheme::Border);
        headText("RECENT FLIGHTS", 426, 126, 11, &accent, 240, true);
        text("TIME & DURATION", 695, 128, 9, &faint, 100, false, true);

        const auto& recent = field(flight, "recent").items;
        if (recent.empty()) {
            text("No recent completed flights logged.", 426, 175, 11, &muted, 360);
            text("Completed flights and landing reports will appear here.", 426, 200, 9, &faint, 360);
        } else {
            for (size_t i = 0; i < recent.size() && i < 4; ++i) {
                const auto& row = recent[i];
                float yPos = 152.0f + float(i) * 47.0f;
                text(row.textOr("time", "--:--"), 426, yPos, 10, &muted, 45);
                text(row.textOr("ship"), 475, yPos, 11, &ink, 220, true);
                int durS = int(row.numberOr("duration_s"));
                text(fmtSec(durS), 705, yPos, 10, &cyan, 90, false, true);

                int j = int(row.numberOr("jumps"));
                std::string details = std::to_string(j) + (j == 1 ? " quantum jump" : " quantum jumps");
                int c = int(row.numberOr("contracts"));
                if (c > 0) details += " · " + std::to_string(c) + (c == 1 ? " contract complete" : " contracts complete");
                text(details, 475, yPos + 18, 9, &faint, 215);

                std::string inc = row.textOr("incident");
                std::string reason = row.textOr("reason", "Landed");
                if (!inc.empty()) {
                    fillRRect(Gdiplus::RectF(695 * scale, (yPos + 18) * scale, 100 * scale, 17 * scale), 4 * scale, Gdiplus::Color(55, 239, 108, 116));
                    text(inc, 695, yPos + 20, 9, &accent, 100, true, true);
                } else {
                    fillRRect(Gdiplus::RectF(695 * scale, (yPos + 18) * scale, 100 * scale, 17 * scale), 4 * scale, Gdiplus::Color(45, 83, 208, 159));
                    text(reason, 695, yPos + 20, 9, &green, 100, false, true);
                }
            }
        }

        // Bottom notice
        text("Star Citizen flight telemetry derived from Game.log engine and comms events · No telemetry guessed", 10, 372, 9, &muted, logicalWidth - 20);
        const auto& current = field(logged, "current").items;
        if (joined && !current.empty() && epoch() - current.front().numberOr("at") >= 0 && epoch() - current.front().numberOr("at") < 8) {
            text("Logged interdiction: " + current.front().textOr("target"), 10, 390, 10, &accent, logicalWidth - 20);
        }
        return;
    }

    // In-Game HUD Overlay (logicalWidth < 600)
    headText("FLIGHT / PIRACY", 10, 8, 12, &accent, 160, true);
    drawJurisdictionBadge(g, jurisdictionBadgeModel(state, joined, epoch()), 10, 34, logicalWidth - 20, scale, epoch());

    // Active Vessel Card
    fillRRect(Gdiplus::RectF(10 * scale, 70 * scale, (logicalWidth - 20) * scale, 56 * scale), 6 * scale, Gdiplus::Color(220, 20, 26, 38));
    strokeRRect(Gdiplus::RectF(10 * scale, 70 * scale, (logicalWidth - 20) * scale, 56 * scale), 6 * scale, HudTheme::Border);
    if (fState == "IN_FLIGHT") {
        fillRRect(Gdiplus::RectF(18 * scale, 77 * scale, 86 * scale, 16 * scale), 4 * scale, Gdiplus::Color(60, 103, 213, 154));
        text("● IN FLIGHT", 18, 79, 9, &green, 86, true, true);
    } else if (fState == "BOARDED") {
        fillRRect(Gdiplus::RectF(18 * scale, 77 * scale, 86 * scale, 16 * scale), 4 * scale, Gdiplus::Color(60, 98, 204, 255));
        text("● ABOARD", 18, 79, 9, &cyan, 86, true, true);
    } else {
        fillRRect(Gdiplus::RectF(18 * scale, 77 * scale, 86 * scale, 16 * scale), 4 * scale, Gdiplus::Color(45, 136, 149, 164));
        text("○ ON FOOT", 18, 79, 9, &faint, 86, false, true);
    }
    headText(shipName, 110, 77, 12, &ink, logicalWidth - 130, true);
    std::string liveStats = "Helm: " + fmtSec(helmS) + " · " + std::to_string(jumps) + (jumps == 1 ? " jump" : " jumps") + " · " + std::to_string(contracts) + (contracts == 1 ? " contract" : " contracts");
    text(liveStats, 18, 102, 9, &muted, logicalWidth - 36);

    // Interdictions & Wait
    text("LOGGED INTERDICTIONS", 10, 134, 9, &muted, logicalWidth / 2 - 15);
    headText(joined ? std::to_string(int(logged.numberOr("current_count"))) : "--", 10, 148, 24, &ink, logicalWidth / 2 - 15, true);

    text("MANUAL WAIT · " + std::string(waitActive ? "RUNNING" : "PAUSED"), logicalWidth / 2, 134, 9, waitActive ? &green : &muted, logicalWidth / 2 - 10);
    headText(fmtClock(waitSec), logicalWidth / 2, 148, 22, waitActive ? &ink : &muted, logicalWidth / 2 - 10, true);

    text(!fresh ? "Session service unavailable" : !joined ? "Join a shard to use wait timer" : "Game-log reports · manual wait timer", 10, 182, 9, &muted, logicalWidth - 20);

    const auto& current = field(logged, "current").items;
    const bool recentHit = joined && !current.empty() && epoch() - current.front().numberOr("at") >= 0 && epoch() - current.front().numberOr("at") < 8;
    if (recentHit) text("Logged interdiction: " + current.front().textOr("target"), 10, 196, 10, &accent, logicalWidth - 20);

    if (!pirateDetails) return;

    // Expanded Overlay mode: Details line and Mini Fleet Chart
    g.DrawLine(&border, 10 * scale, 212 * scale, width - 10 * scale, 212 * scale);
    headText("FLEET FLIGHT SHARE", 10, 220, 10, &accent, 160, true);

    const auto& fleet = field(flight, "fleet").items;
    if (fleet.empty()) {
        text("No flight history recorded yet", 10, 238, 10, &muted, logicalWidth - 20);
    } else {
        for (size_t i = 0; i < fleet.size() && i < 2; ++i) {
            const auto& row = fleet[i];
            float yPos = 236.0f + float(i) * 24.0f;
            Gdiplus::Color shipCol = parseHex(row.textOr("color"), Gdiplus::Color(255, 98, 204, 255));
            fillRRect(Gdiplus::RectF(10 * scale, (yPos + 3) * scale, 6 * scale, 6 * scale), 3 * scale, shipCol);
            text(row.textOr("name"), 20, yPos, 10, &ink, logicalWidth - 140, true);
            int sec = int(row.numberOr("seconds"));
            int pct = int(row.numberOr("pct"));
            std::string durStr = fmtSec(sec) + " (" + std::to_string(pct) + "%)";
            text(durStr, logicalWidth - 120, yPos, 9, &muted, 110, false, true);
        }
    }

    text("Waiting " + fmtClock(waitSec) + (waitActive ? " · running" : " · paused"), 10, 288, 12, &ink, logicalWidth - 20);
    text("Logged interdiction reports: " + std::to_string(joined ? int(logged.numberOr("current_count")) : 0), 10, 310, 10, &ink, logicalWidth - 20);
    if (joined && !current.empty()) {
        double seconds = std::max(0., epoch() - current.front().numberOr("at"));
        text(current.front().textOr("target"), 10, 326, 12, recentHit ? &accent : &ink, logicalWidth - 20);
        text("Last report " + std::to_string(int(seconds < 60 ? seconds : seconds / 60)) + (seconds < 60 ? "s ago" : "m ago"), 10, 342, 9, &muted, logicalWidth - 20);
    } else {
        text("No logged reports on this visit", 10, 326, 11, &muted, logicalWidth - 20);
    }
}

void drawSession(Gdiplus::Graphics& g,float width,float top,float height,float scale){
    if(!attached||height<=0)return;
    Gdiplus::SolidBrush bg(HudTheme::Bottom),fg(HudTheme::Text),muted(HudTheme::Muted);
    g.FillRectangle(&bg,1.f,top,width-2,height-2);
    Gdiplus::Pen line(HudTheme::Border);g.DrawLine(&line,10*scale,top,width-10*scale,top);
    Gdiplus::Font f(L"Segoe UI",10*scale,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);
    Gdiplus::StringFormat format;format.SetFormatFlags(Gdiplus::StringFormatFlagsNoWrap);format.SetTrimming(Gdiplus::StringTrimmingEllipsisCharacter);
    auto refinery=refineryNotice();
    if(!refinery.empty()){
        Gdiplus::SolidBrush accent(Gdiplus::Color(255,98,204,255));
        g.DrawString(wide(refinery).c_str(),-1,&f,Gdiplus::RectF(10*scale,top+(sessionStatsVisible()?44:3)*scale,width-20*scale,16*scale),&format,&accent);
    }
    if(!sessionStatsVisible())return;
    std::string value=epoch()-lastStateAt<4?state.textOr("identity",summary):"Session service unavailable";
    g.DrawString(wide(value).c_str(),-1,&f,Gdiplus::RectF(10*scale,top+5*scale,width-20*scale,16*scale),&format,&fg);
    bool fresh=epoch()-lastStateAt<4;
    std::string second;
    if(fresh){for(auto& metric:field(state,"metrics").items){if(!second.empty())second+=" · ";second+=metric.text;}
        auto location=state.textOr("location");if(!location.empty())second+=(second.empty()?"":" · ")+location;
    }else second="More → Startup & HUD settings";
    auto count=fresh?field(state,"cooldowns").items.size():0;if(count)second+=(second.empty()?"":" · ")+std::to_string(count)+" shard reminder(s)";
    if(second.empty())second="Use HUD + / HUD - or the tray menu · More → Server log";
    g.DrawString(wide(second).c_str(),-1,&f,Gdiplus::RectF(10*scale,top+22*scale,width-20*scale,16*scale),&format,&muted);
}
void markUserExit(){userExitRequested=true;}
bool closeToTray(){
    if(userExitRequested || automaticExitRequested)return false;
    if(!testing)write(data/L"native_window_close.json",obj({{"at",num(epoch())},{"pid",num(GetCurrentProcessId())},{"action",str("hidden_to_tray")}}));
    setActivityExpanded(false);
    if(mining)ShowWindow(mining->windowHandle(),SW_HIDE);
    return true;
}
void shutdown(){
    if(libraryJob.valid())libraryJob.wait();
    sessionRail.close();
    if(foregroundHook){UnhookWinEvent(foregroundHook);foregroundHook=nullptr;}
    stopAutoRun();if(host)KillTimer(host,AFK_PULSE_TIMER);afkPulse.cancel();afk=AfkNudge{};
    hangarImage.reset();icon.reset();
    SynthExecutiveHangar::close();SynthPrivacy::close();SynthMissionLog::close();SynthCompanion::close();SynthHome::close();SynthFinder::close();SynthScanDiary::close();SynthScanNav::close();
    if(attached&&!testing){Json exit=obj({{"at",num(epoch())},{"pid",num(GetCurrentProcessId())},{"reason",str(userExitRequested?"user":"shutdown")},{"game_pids",field(state,"game_pids")}});write(data/L"native_exit.json",exit);}
    if(host){KillTimer(host,1);KillTimer(host,HUD_KEY_TIMER);UnregisterHotKey(host,HOTKEY);UnregisterHotKey(host,HOTKEY_CYCLE);Shell_NotifyIconW(NIM_DELETE,&tray);}
    if(bridgeProcess){write(data/L"bridge_stop.json",obj({{"owner_pid",num(GetCurrentProcessId())}}));WaitForSingleObject(bridgeProcess,2000);}
    if(job)CloseHandle(job);job=nullptr;
    if(bridgeProcess)CloseHandle(bridgeProcess);if(controlProcess)CloseHandle(controlProcess);
    if(panel)DestroyWindow(panel);panel=nullptr;if(directoryIcons)ImageList_Destroy(directoryIcons);directoryIcons=nullptr;if(host)DestroyWindow(host);host=nullptr;
    if(font)DeleteObject(font);if(titleFont)DeleteObject(titleFont);if(background)DeleteObject(background);if(card)DeleteObject(card);
    if(readyHandle)CloseHandle(readyHandle);if(showHandle)CloseHandle(showHandle);if(mutexHandle)CloseHandle(mutexHandle);
    readyHandle=showHandle=mutexHandle=nullptr;attached=false;mining=nullptr;
}
int workspacePreview(const std::filesystem::path& directory){
    if(std::filesystem::exists(directory/L"companion_private.json")||std::filesystem::exists(directory/L"native_settings.json"))return 2;
    std::filesystem::create_directories(directory);testing=true;data=directory/L"profile";std::filesystem::create_directories(data);
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    INITCOMMONCONTROLSEX common{sizeof(common),ICC_LISTVIEW_CLASSES|ICC_STANDARD_CLASSES};InitCommonControlsEx(&common);
    Gdiplus::GdiplusStartupInput input;ULONG_PTR token=0;Gdiplus::GdiplusStartup(&token,&input,nullptr);
    HWND before=GetForegroundWindow(),fixture=CreateWindowExW(WS_EX_NOACTIVATE,L"STATIC",L"Synthetic page layout",WS_POPUP,-32000,-32000,2600,1900,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
    uiScale=GetDpiForWindow(fixture)/96.;background=CreateSolidBrush(BG);card=CreateSolidBrush(CARD);
    font=CreateFontW(-px(15),0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");titleFont=CreateFontW(-px(24),0,0,0,FW_SEMIBOLD,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
    SynthPages::initialize(fixture);
    Json rows=arr();for(int i=0;i<100;i++)rows.items.push_back(obj({{"id",str("fixture-"+std::to_string(i))},{"joined_local",str("2026-11-08 20:07:08")},{"left_local",str(i?"2026-11-08 21:05:59":"Still playing")},{"kind",str("APE1A")},{"shard_id",str("100")},{"name",str("DEMO · shard 100")},{"duration",str("1h 02m")},{"visit",str(i?"First recorded visit":"Return #3")},{"notes",str("Synthetic fixture note")},{"detail",str("DEMO · shard 100\nFull shard ID: synthetic-fixture\nRegion: ASIA-EAST\nFixture data only; no live session is read.")}}));
    state=obj({{"session_rows",rows},{"session_log",obj({{"count",num(100)},{"regions",arr()}})}});
    bool saved=true,fit=true,preserved=true,grown=true,selectionPreserved=true;Json pages=arr();
    const CLSID png={0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0x00,0x00,0xf8,0x1e,0xf3,0x2e}};
    auto render=[&](HWND window,const std::string& name,int crop){
        RECT client{};GetClientRect(window,&client);HDC dc=GetDC(window),memory=CreateCompatibleDC(dc);HBITMAP bitmap=CreateCompatibleBitmap(dc,client.right,client.bottom-crop);auto previous=SelectObject(memory,bitmap);
        RECT image{0,0,client.right,client.bottom-crop};FillRect(memory,&image,background);SetViewportOrgEx(memory,0,-crop,nullptr);
        SendMessageW(window,WM_PRINT,reinterpret_cast<WPARAM>(memory),PRF_CLIENT|PRF_CHILDREN|PRF_ERASEBKGND);
        // Hidden native edit/combobox controls can omit text from WM_PRINT.
        for(HWND c=GetWindow(window,GW_CHILD);c;c=GetWindow(c,GW_HWNDNEXT)){
            wchar_t type[64]{};GetClassNameW(c,type,64);bool edit=std::wstring(type)==L"Edit",combo=std::wstring(type)==L"ComboBox";if(!edit&&!combo)continue;
            RECT r{};GetWindowRect(c,&r);MapWindowPoints(nullptr,window,reinterpret_cast<POINT*>(&r),2);FillRect(memory,&r,card);FrameRect(memory,&r,(HBRUSH)GetStockObject(GRAY_BRUSH));r.left+=px(5);r.top+=px(2);
            SelectObject(memory,font);SetTextColor(memory,TEXT);SetBkMode(memory,TRANSPARENT);auto value=text(c);DrawTextW(memory,value.c_str(),-1,&r,DT_LEFT|DT_NOPREFIX|(combo?DT_SINGLELINE:DT_WORDBREAK));
        }
        {Gdiplus::Bitmap picture(bitmap,nullptr);saved&=picture.Save((directory/std::filesystem::u8path(name+".png")).c_str(),&png,nullptr)==Gdiplus::Ok;}
        SelectObject(memory,previous);DeleteObject(bitmap);DeleteDC(memory);ReleaseDC(window,dc);
    };
    auto checkBounds=[&](HWND window,int crop){
        RECT client{};GetClientRect(window,&client);Json failures=arr();
        for(HWND c=GetWindow(window,GW_CHILD);c;c=GetWindow(c,GW_HWNDNEXT)){
            RECT r{};GetWindowRect(c,&r);MapWindowPoints(nullptr,window,reinterpret_cast<POINT*>(&r),2);if(r.bottom<=crop)continue;
            if(r.left<0||r.top<crop||r.right>client.right||r.bottom>client.bottom){fit=false;failures.items.push_back(obj({{"id",num(GetDlgCtrlID(c))},{"left",num(r.left)},{"top",num(r.top)},{"right",num(r.right)},{"bottom",num(r.bottom)}}));}
        }
        return failures;
    };
    for(const auto& name:{std::string("history"),std::string("diary"),std::string("bookmarks")}){
        HWND window;int crop=0;std::vector<std::pair<int,int>> sizes;
        if(name=="history"){workspace(2);window=panel;crop=px(100);sizes={{860,650},{1040,900},{1600,1100}};SetWindowTextW(editReminder,L"Unsaved session note — retain across resize");}
        else if(name=="diary"){
            SynthScanDiary::initialize(fixture,data,true,[](Json){});SynthScanDiary::open();window=SynthScanDiary::window();sizes={{1100,810},{1350,950},{1800,1200}};
            Json entries=arr();for(int i=0;i<100;i++)entries.items.push_back(obj({{"id",str("diary-"+std::to_string(i))},{"name",str("DEMO · Memory "+std::to_string(i))},{"kind",str("Rock scanned")},{"category",str("Stanton · Wala")},{"entry",obj()}}));
            SynthScanDiary::update(obj({{"count",num(100)},{"rows",entries}}),obj(),"");
        }else{
            SynthScanNav::initialize(fixture,true,[](Json){});SynthScanNav::open();window=SynthScanNav::window();sizes={{900,660},{1200,900},{1800,1200}};SetDlgItemTextW(window,702,L"Unsaved bookmark name — retain across resize");
        }
        SynthPages::mount(window,crop);int baseHeight=0;int mainId=name=="history"?204:name=="diary"?411:704;HWND mainControl=GetDlgItem(window,mainId);
        if(name=="bookmarks"){for(int i=0;i<100;i++)SendMessageW(mainControl,LB_ADDSTRING,0,reinterpret_cast<LPARAM>(L"DEMO · rock bookmark"));SendMessageW(mainControl,LB_SETCURSEL,3,0);}
        else{ListView_SetItemState(mainControl,3,LVIS_SELECTED,LVIS_SELECTED);if(name=="diary"){ListView_SetItemState(mainControl,7,LVIS_SELECTED,LVIS_SELECTED);}else SetWindowTextW(editReminder,L"Unsaved session note — retain across resize");}
        if(name=="diary"){SetDlgItemTextW(window,433,L"Unsaved story — retain across resize");SendMessageW(window,WM_COMMAND,MAKEWPARAM(433,EN_CHANGE),reinterpret_cast<LPARAM>(GetDlgItem(window,433)));}
        for(size_t index=0;index<sizes.size();index++){
            auto size=sizes[index];SynthPages::place(0,0,px(size.first),px(size.second)-crop,true);
            // Account for the host's scrollbar/minimum fallback: validate the
            // actual final client and its controls, not assumed window borders.
            RECT viewport{};GetClientRect(window,&viewport);
            auto failures=checkBounds(window,crop);RECT main{};GetWindowRect(mainControl,&main);
            selectionPreserved&=name=="bookmarks"?SendMessageW(mainControl,LB_GETCURSEL,0,0)==3:(ListView_GetItemState(mainControl,3,LVIS_SELECTED)&LVIS_SELECTED)!=0;
            if(name=="diary")selectionPreserved&=ListView_GetSelectedCount(mainControl)==2;
            if(index==0)baseHeight=main.bottom-main.top;else grown&=main.bottom-main.top>baseHeight;
            auto draft=text(GetDlgItem(window,name=="history"?220:name=="diary"?433:702));preserved&=draft.find(L"Unsaved")!=std::wstring::npos;
            std::string imageName=name+"_"+std::to_string(size.first)+"x"+std::to_string(size.second);render(window,imageName,crop);
            pages.items.push_back(obj({{"page",str(name)},{"width",num(viewport.right)},{"height",num(viewport.bottom-crop)},{"clipped_controls",failures},{"image",str(imageName+".png")}}));
        }
        SynthPages::hide();
    }
    workspace(4);SynthPages::place(0,0,px(1000),px(720),true);
    auto settingsFailures=checkBounds(panel,px(100));bool modulesInSettings=GetDlgItem(panel,342)!=nullptr;
    SendMessageW(panel,WM_COMMAND,MAKEWPARAM(342,BN_CLICKED),reinterpret_cast<LPARAM>(GetDlgItem(panel,342)));
    bool modulesRouted=read(data/L"workspace_command.json").textOr("action")=="modules";
    render(panel,"settings_modules",px(100));
    pages.items.push_back(obj({{"page",str("settings")},{"clipped_controls",settingsFailures},{"image",str("settings_modules.png")}}));
    bool foreground=GetForegroundWindow()==before;
    write(directory/L"layout_validation.json",obj({{"feature_modules_in_settings",boolean(modulesInSettings)},{"feature_modules_button_routes",boolean(modulesRouted)},{"rendered",boolean(saved)},{"controls_fit",boolean(fit)},{"main_content_grows",boolean(grown)},{"unsaved_text_preserved",boolean(preserved)},{"selection_preserved",boolean(selectionPreserved)},{"foreground_unchanged",boolean(foreground)},{"game_capture_calls",num(0)},{"game_input_events",num(0)},{"pages",pages}}));
    SynthScanDiary::close();SynthScanNav::close();SynthPages::close();if(panel)DestroyWindow(panel);panel=nullptr;DestroyWindow(fixture);
    DeleteObject(font);DeleteObject(titleFont);DeleteObject(background);DeleteObject(card);font=titleFont=nullptr;background=card=nullptr;Gdiplus::GdiplusShutdown(token);
    return modulesInSettings&&modulesRouted&&saved&&fit&&grown&&preserved&&selectionPreserved&&foreground?0:3;
}
int uiTest(const std::string& directory){
    testing=true;SCMiner::AppPaths::useDataFolder(std::filesystem::u8path(directory)/"data");
    SCMiner::MinerGUI gui;gui.setHeadless(true);if(!gui.initialize(GetModuleHandleW(nullptr)))return 2;
    RECT work{};SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0);
    {std::ofstream fixture(SCMiner::AppPaths::data()/L"window.txt");fixture<<"left=64\ntop=64\nright=964\nbottom=964\nmaximised=0\n";}
    HWND startupForeground=GetForegroundWindow();gui.setHeadless(false);gui.restoreOverlayPlacement();RECT restoredAt{};GetWindowRect(gui.windowHandle(),&restoredAt);
    bool startupPlacement=!IsWindowVisible(gui.windowHandle())&&GetForegroundWindow()==startupForeground&&restoredAt.left==work.left+64&&restoredAt.top==work.top+64;
    gui.setHeadless(true);gui.show();isAutomatic=true;attach(&gui,[](const std::string&){return true;});
    bool automaticOverlay=gui.isOverlayMode()&&(GetWindowLongPtrW(gui.windowHandle(),GWL_EXSTYLE)&WS_EX_TOPMOST)!=0&&GetForegroundWindow()==startupForeground;
    Json railHud=obj({{"client_fps",num(98)},{"ping_ms",num(41)},{"server_fps",num(28.4)},{"region_raw",str("asea1b")}});
    Json railTelemetry=obj({{"client_frame_ms",num(10.2)},{"main_thread_ms",num(7.4)},{"render_thread_ms",num(5.8)},{"gpu_ms",num(6.1)},{"server_hitch_count",num(2)},{"server_max_frame_ms",num(35.5)},{"loss_pct",num(.12)},{"bwin_kbps",num(840)}});
    Json shardPerformance=obj({{"server_fps",obj({{"average",num(27.8)},{"samples",num(146)}})},{"ping_ms",obj({{"average",num(42)},{"samples",num(132)}})}});
    Json railVisit=obj({{"name",str("PSS: Delta")},{"shard_id",str("010")},{"full_shard_id",str("pub_asea1b_13459838_010")},{"region_display",str("ASIA-SE")},{"joined_local",str("24 Dec · 06:29")},{"shard_performance",shardPerformance}});
    Json railVisits=arr();railVisits.items.push_back(railVisit);
    Json railItems=arr();railItems.items.push_back(obj({{"title",str("Shard transition")},{"detail",str("Arrived at PSS: Delta · ASEA1B")},{"category",str("PILOT")},{"at",num(epoch())}}));railItems.items.push_back(obj({{"title",str("Server performance")},{"detail",str("Server frame rate recovered above 25 FPS")},{"category",str("CAREER")},{"at",num(epoch()-1)}}));railItems.items.push_back(obj({{"title",str("Blueprint acquired")},{"detail",str("New reward blueprint recorded in your library")},{"category",str("BLUEPRINT")},{"at",num(epoch()-2)}}));
    Json railState=obj({{"written_at",num(epoch())},{"session_token",str("fixture-session")},{"is_loading_screen",boolean(false)},{"game_shard_name",str("Shard 010")},{"shard_name",str("Shard 010")},{"full_shard_id",str("pub_asea1b_13459838_010")},{"location",str("People's Service Station Delta")},{"hud_state",railHud},{"sc_telemetry",railTelemetry},{"session_rows",railVisits}});
    Json railHardware=obj({{"written_at",num(epoch())},{"live",obj({{"cpu_pct",num(34.5)},{"gpu_pct",num(72.1)},{"ram_used_mb",num(8192)},{"ram_total_mb",num(32768)},{"vram_used_mb",num(11264)},{"gpu_temp_c",num(61)},{"gpu_power_w",num(238)}})}});
    Json railAlerts=obj({{"count",num(3)},{"items",railItems}});RECT railRect{work.left,work.top,work.right,work.bottom};
    bool minerWasVisible=IsWindowVisible(gui.windowHandle())!=FALSE;ShowWindow(gui.windowHandle(),SW_HIDE);
    sessionRail.update(railState,railHardware,railAlerts,true,true,true,&railRect);gui.processMessages();Sleep(100);gui.processMessages();
    sessionRail.update(railState,railHardware,railAlerts,true,true,true,&railRect);gui.processMessages();
    bool railShown=sessionRail.visible();RECT railBounds{};GetWindowRect(sessionRail.windowHandle(),&railBounds);
    auto captureRail=[&](HWND target,const char* name){
        RECT bounds{};GetWindowRect(target,&bounds);int width=bounds.right-bounds.left,height=bounds.bottom-bounds.top;if(width<=0||height<=0)return false;
        HDC screen=GetDC(nullptr),mem=CreateCompatibleDC(screen);HBITMAP bitmap=CreateCompatibleBitmap(screen,width,height);auto old=SelectObject(mem,bitmap);
        bool copied=BitBlt(mem,0,0,width,height,screen,bounds.left,bounds.top,SRCCOPY)!=FALSE;
        BITMAPINFO info{};info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);info.bmiHeader.biWidth=width;info.bmiHeader.biHeight=-height;info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=32;info.bmiHeader.biCompression=BI_RGB;
        cv::Mat image(height,width,CV_8UC4);SelectObject(mem,old);bool saved=copied&&GetDIBits(screen,bitmap,0,height,image.data,&info,DIB_RGB_COLORS)==height&&cv::imwrite((std::filesystem::u8path(directory)/(std::string(name)+".png")).string(),image);
        DeleteObject(bitmap);DeleteDC(mem);ReleaseDC(nullptr,screen);return saved;
    };
    bool railShot=railShown&&captureRail(sessionRail.windowHandle(),"session_rail");
    if(railShown){double sc=sessionRail.status().numberOr("scale_pct",100)/100.;SendMessageW(sessionRail.windowHandle(),WM_LBUTTONUP,0,MAKELPARAM(int(238*sc),int(32*sc)));gui.processMessages();Sleep(50);gui.processMessages();}
    bool panelShown=sessionRail.status().numberOr("panel")==1&&IsWindowVisible(sessionRail.panelHandle());
    bool panelShot=panelShown&&captureRail(sessionRail.panelHandle(),"session_rail_advanced");
    sessionRail.focusChanged(false);sessionRail.update(railState,railHardware,railAlerts,true,false,true,&railRect);bool visibleInBackground=sessionRail.visible()&&IsWindowVisible(sessionRail.panelHandle());
    sessionRail.update(railState,railHardware,railAlerts,true,false,false,&railRect);bool hiddenWhenGameLeaves=!sessionRail.visible()&&!IsWindowVisible(sessionRail.panelHandle());
    RECT railClient{};GetClientRect(sessionRail.windowHandle(),&railClient);
    write(std::filesystem::u8path(directory)/"session_rail_ui_test.json",obj({{"fixed_width",boolean(railBounds.right-railBounds.left==1182&&railClient.right==1182)},{"width",num(railBounds.right-railBounds.left)},{"shown_in_game_focus",boolean(railShown)},{"rendered_rail",boolean(railShot)},{"fixed_advanced_panel",boolean(panelShown&&railShot&&panelShot)},{"clickable_over_visible_background_game",boolean(visibleInBackground)},{"hidden_when_game_leaves_screen",boolean(hiddenWhenGameLeaves)}}));
    sessionRail.close();if(minerWasVisible)ShowWindow(gui.windowHandle(),SW_SHOWNOACTIVATE);
    isAutomatic=false;gui.toggleOverlayMode();
    // Module matrix fixture: real controls and rendering, isolated records only.
    const auto moduleModel=read(std::filesystem::u8path(directory)/"module_test_model.json");
    if(moduleModel.kind==Json::Kind::Object){
        KillTimer(host,1);bool passed=true;Json checks=obj();
        auto require=[&](const char* name,bool value){checks.members.push_back({name,boolean(value)});passed&=value;};
        auto present=[](HWND h){return h&&(GetWindowLongPtrW(h,GWL_STYLE)&WS_VISIBLE)!=0;};
        const auto manifest=read(SCMiner::AppPaths::program().parent_path().parent_path()/L"release.json");
        auto feature=[&](const char* name){return HudModules::installed(manifest,name,SynthEdition::screenReading);};
        std::vector<int> expected;for(const auto& row:field(moduleModel,"expected_modes").items)expected.push_back(int(row.number));
        require("installed_modes",availableHudModes()==expected);
        const int selected=finder?4:hangars?3:quest?2:pirate?1:0;
        require("saved_mode_fallback",expected.empty()? !activityExpanded : std::find(expected.begin(),expected.end(),selected)!=expected.end());
        auto render=[&](HWND target,const char* name){
            RECT rc{};GetClientRect(target,&rc);HDC dc=GetDC(target),mem=CreateCompatibleDC(dc);HBITMAP bm=CreateCompatibleBitmap(dc,rc.right,rc.bottom);auto old=SelectObject(mem,bm);
            SendMessageW(target,WM_PRINT,reinterpret_cast<WPARAM>(mem),PRF_CLIENT|PRF_CHILDREN|PRF_ERASEBKGND);
            BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bi.bmiHeader.biWidth=rc.right;bi.bmiHeader.biHeight=-rc.bottom;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;bi.bmiHeader.biCompression=BI_RGB;
            cv::Mat image(rc.bottom,rc.right,CV_8UC4);SelectObject(mem,old);GetDIBits(dc,bm,0,rc.bottom,image.data,&bi,DIB_RGB_COLORS);
            bool saved=cv::imwrite((std::filesystem::u8path(directory)/(std::string(name)+".png")).string(),image);DeleteObject(bm);DeleteDC(mem);ReleaseDC(target,dc);return saved;
        };
        if(!gui.isOverlayMode())gui.toggleOverlayMode(false);
        bool tabs=true;int lastRight=0;
        for(int mode=0;mode<5;++mode){
            HWND button=GetDlgItem(gui.windowHandle(),mode==4?31819:mode==3?31818:mode==2?31813:31810+mode);
            bool wanted=std::find(expected.begin(),expected.end(),mode)!=expected.end();tabs&=present(button)==wanted;
            if(wanted){RECT r{};GetWindowRect(button,&r);MapWindowPoints(nullptr,gui.windowHandle(),reinterpret_cast<POINT*>(&r),2);tabs&=r.left>=lastRight&&r.right>r.left;lastRight=r.right;}
        }
        require("hud_tabs_reflow",tabs);require("hud_rendered",render(gui.windowHandle(),"hud"));
        HWND afkButton=GetDlgItem(gui.windowHandle(),1022),fullButton=GetDlgItem(gui.windowHandle(),1011);
        HWND moreButton=GetDlgItem(gui.windowHandle(),1017),liveButton=GetDlgItem(gui.windowHandle(),1002);
        RECT afkRect{},fullRect{},moreRect{},liveRect{},hudClient{};GetClientRect(gui.windowHandle(),&hudClient);
        if(afkButton)GetWindowRect(afkButton,&afkRect);if(fullButton)GetWindowRect(fullButton,&fullRect);
        if(moreButton)GetWindowRect(moreButton,&moreRect);if(liveButton)GetWindowRect(liveButton,&liveRect);
        if(afkButton)MapWindowPoints(nullptr,gui.windowHandle(),reinterpret_cast<POINT*>(&afkRect),2);
        if(fullButton)MapWindowPoints(nullptr,gui.windowHandle(),reinterpret_cast<POINT*>(&fullRect),2);
        if(moreButton)MapWindowPoints(nullptr,gui.windowHandle(),reinterpret_cast<POINT*>(&moreRect),2);
        if(liveButton)MapWindowPoints(nullptr,gui.windowHandle(),reinterpret_cast<POINT*>(&liveRect),2);
        wchar_t afkLabel[32]{};if(afkButton)GetWindowTextW(afkButton,afkLabel,31);
        require("afk_button_visible",present(afkButton));
        require("afk_button_fixed_top_right",afkButton&&fullButton&&afkRect.left>fullRect.right&&afkRect.right<=hudClient.right&&afkRect.top>=0&&afkRect.top<hudClient.bottom/4);
        require("afk_header_controls_do_not_overlap",moreButton&&fullButton&&afkButton&&moreRect.right<fullRect.left&&fullRect.right<afkRect.left&&(!present(liveButton)||(moreRect.right<liveRect.left&&liveRect.right<fullRect.left)));
        require("afk_button_off_state_clear",std::wstring(afkLabel)==L"AFK OFF");
        ShowWindow(gui.windowHandle(),SW_SHOWNOACTIVATE);syncHudOverlay(false);
        require("popout_hidden_without_focused_game",!IsWindowVisible(gui.windowHandle()));
        gui.hide();if(expected.empty()){showHud(true);require("no_empty_hud",!IsWindowVisible(gui.windowHandle()));}
        SynthHome::update(obj({{"synthstrings",obj({{"title",str("Removed module stale warning")}})},{"refinery_notice",str("Removed module stale refinery reminder")}}),"Synthetic module check",false);
        HWND home=GetAncestor(SynthHome::pageHost(),GA_ROOT);SynthHome::selectPage("home");
        SetWindowPos(home,nullptr,-32000,-32000,1240,840,SWP_NOZORDER|SWP_NOACTIVATE);
        require("home_module_controls",!GetDlgItem(home,116)&&bool(GetDlgItem(home,117))&&bool(GetDlgItem(home,200))==(feature("mining_tools")&&feature("mining_recognition"))&&bool(GetDlgItem(home,214))==feature("synthstrings")&&!GetDlgItem(home,213)&&!GetDlgItem(home,113)&&!GetDlgItem(home,115));
        require("stale_strings_hidden",feature("synthstrings")||field(read(data/L"home_status.json"),"synthstrings").textOr("title").empty());
        bool routes=true;for(const auto& row:field(moduleModel,"absent_actions").items){SynthHome::navigate(row.text);routes&=SynthHome::selectedPage()=="home";}
        require("absent_routes_ignored",routes);require("home_rendered",render(home,"home"));
        workspace(4);
        bool controls=bool(scanCheck)==(feature("mining_recognition")&&feature("mining_tools"))&&bool(hudCheck)==!expected.empty()&&bool(sessionCheck)==feature("server_hud")&&bool(GetDlgItem(panel,311))==feature("piracy")&&!GetDlgItem(panel,312)&&bool(GetDlgItem(panel,341))&&bool(GetDlgItem(panel,342))&&bool(GetDlgItem(panel,340))==!expected.empty();
        bool bounds=true;RECT client{};GetClientRect(panel,&client);
        for(HWND c=GetWindow(panel,GW_CHILD);c;c=GetWindow(c,GW_HWNDNEXT))if(present(c)){RECT r{};GetWindowRect(c,&r);MapWindowPoints(nullptr,panel,reinterpret_cast<POINT*>(&r),2);bounds&=r.left>=0&&r.top>=0&&r.right<=client.right&&r.bottom<=client.bottom;}
        require("settings_module_controls",controls);require("settings_controls_fit",bounds);require("settings_rendered",render(panel,"settings"));
        require("redundant_settings_shortcuts_removed",!GetDlgItem(panel,307)&&!GetDlgItem(panel,308)&&!GetDlgItem(panel,312));
        SendMessageW(panel,WM_COMMAND,341,0);
        wchar_t privacyClass[64]{};GetClassNameW(SynthPages::current(),privacyClass,64);
        require("privacy_opens_from_settings",std::wstring(privacyClass)==L"SynthScanPrivacy");
        HMENU menu=CreatePopupMenu();for(int id:{2,5,6,7,8,9,19,20})AppendMenuW(menu,MF_STRING,id,L"Fixture");pruneHudMenu(menu,true);
        require("empty_hud_menu_pruned",!expected.empty()||(GetMenuState(menu,2,MF_BYCOMMAND)==UINT(-1)&&GetMenuState(menu,7,MF_BYCOMMAND)==UINT(-1)&&GetMenuState(menu,20,MF_BYCOMMAND)==UINT(-1)));DestroyMenu(menu);
        write(std::filesystem::u8path(directory)/"module_ui_test.json",checks);SynthHome::close();shutdown();return passed?0:3;
    }
    // Focused home fixture: no services, real game files or notification balloons.
    auto stringsModel=read(std::filesystem::u8path(directory)/"synthstrings_test_model.json");
    if(stringsModel.kind==Json::Kind::Object){
        bool fit=true,saved=true,directSettings=true;KillTimer(host,1);
        SynthHome::selectPage("home");
        for(const auto& sample:field(stringsModel,"cases").items)for(int width:{900,1240}){
            auto model=obj({{"synthstrings",sample}});SynthHome::update(model,"Synthetic patch fixture",false);SynthHome::show();
            auto target=GetAncestor(SynthHome::pageHost(),GA_ROOT);
            SetWindowPos(target,nullptr,24,24,width,width==900?760:840,SWP_NOZORDER|SWP_NOACTIVATE);
            gui.processMessages();UpdateWindow(target);
            RECT rc{},button{};GetClientRect(target,&rc);GetWindowRect(GetDlgItem(target,214),&button);MapWindowPoints(nullptr,target,reinterpret_cast<POINT*>(&button),2);
            fit&=IsWindowVisible(GetDlgItem(target,214))&&button.left>=0&&button.right<=rc.right&&button.bottom<=rc.bottom;
            HDC dc=GetDC(target),mem=CreateCompatibleDC(dc);HBITMAP bm=CreateCompatibleBitmap(dc,rc.right,rc.bottom);auto old=SelectObject(mem,bm);
            PrintWindow(target,mem,PW_CLIENTONLY);BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bi.bmiHeader.biWidth=rc.right;bi.bmiHeader.biHeight=-rc.bottom;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;bi.bmiHeader.biCompression=BI_RGB;
            cv::Mat image(rc.bottom,rc.right,CV_8UC4);SelectObject(mem,old);GetDIBits(dc,bm,0,rc.bottom,image.data,&bi,DIB_RGB_COLORS);
            saved&=cv::imwrite((std::filesystem::u8path(directory)/("synthstrings_"+sample.textOr("fixture",sample.textOr("state"))+"_"+std::to_string(width)+".png")).string(),image);
            DeleteObject(bm);DeleteDC(mem);ReleaseDC(target,dc);
            SendMessageW(target,WM_COMMAND,214,0);directSettings&=read(data/L"workspace_command.json").textOr("action")=="strings_settings";
        }
        write(std::filesystem::u8path(directory)/"synthstrings_ui_test.json",obj({{"controls_fit",boolean(fit)},{"screenshots_saved",boolean(saved)},{"direct_text_settings",boolean(directSettings)}}));
        SynthHome::close();shutdown();return fit&&saved&&directSettings?0:3;
    }
    auto rouletteModel=read(std::filesystem::u8path(directory)/"roulette_test_model.json");
    if(rouletteModel.kind==Json::Kind::Object){
        KillTimer(host,1);
        SynthHome::selectPage("roulette");homeAction("roulette");
        HWND home=GetAncestor(SynthHome::pageHost(),GA_ROOT);
        SetWindowPos(home,nullptr,-32000,-32000,1360,940,SWP_NOZORDER|SWP_NOACTIVATE);
        gui.processMessages();
        HWND page=SynthPages::current();
        wchar_t cls[64]{};GetClassNameW(page,cls,64);
        const bool validHost=(std::wstring(cls)==L"SynthScanRoulette")||(SynthWebView::available()&&std::wstring(cls)==L"SynthScanCompanion");
        bool mounted=validHost&&(GetWindowLongPtrW(page,GWL_STYLE)&WS_VISIBLE)!=0;
        auto capture=[&](const char* name){
            RECT rc{};GetClientRect(page,&rc);if(rc.right<=0||rc.bottom<=0)return false;
            HDC dc=GetDC(page),mem=CreateCompatibleDC(dc);HBITMAP bm=CreateCompatibleBitmap(dc,rc.right,rc.bottom);auto old=SelectObject(mem,bm);
            SendMessageW(page,WM_PRINT,reinterpret_cast<WPARAM>(mem),PRF_CLIENT|PRF_ERASEBKGND);
            BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bi.bmiHeader.biWidth=rc.right;bi.bmiHeader.biHeight=-rc.bottom;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;bi.bmiHeader.biCompression=BI_RGB;
            cv::Mat image(rc.bottom,rc.right,CV_8UC4);SelectObject(mem,old);GetDIBits(dc,bm,0,rc.bottom,image.data,&bi,DIB_RGB_COLORS);
            bool ok=cv::imwrite((std::filesystem::u8path(directory)/(std::string(name)+".png")).string(),image);
            DeleteObject(bm);DeleteDC(mem);ReleaseDC(page,dc);return ok;
        };
        bool shotLarge=capture("roulette_1360");
        SetWindowPos(home,nullptr,-32000,-32000,1152,648,SWP_NOZORDER|SWP_NOACTIVATE);
        gui.processMessages();
        bool shotSmall=capture("roulette_1152");
        write(std::filesystem::u8path(directory)/"roulette_ui_test.json",obj({{"mounted",boolean(mounted)},{"shot_large",boolean(shotLarge)},{"shot_small",boolean(shotSmall)}}));
        SynthHome::close();shutdown();return mounted&&shotLarge&&shotSmall?0:3;
    }
    Json result=obj({{"schema",num(1)},{"native_gui",boolean(true)},{"library_rows",num(double(field(library,"rows").items.size()))}});
    result.members.push_back({"automatic_placement_loaded_without_activation",boolean(startupPlacement)});
    result.members.push_back({"automatic_attach_starts_topmost_overlay",boolean(automaticOverlay)});
    // Exercise real queued keyboard/dialog messages on this isolated fixture.
    // Escape used to become IDCANCEL -> WM_CLOSE -> full application exit.
    PostMessageW(gui.windowHandle(),WM_KEYDOWN,'Q',0);gui.processMessages();
    bool plainQSurvives=gui.isOpen()&&IsWindow(gui.windowHandle());
    bool overlayBeforeKeys=gui.isOverlayMode();int keyboardActions=0;
    gui.setSnapshotCallback([&keyboardActions](){keyboardActions++;});
    gui.setKeepRecordingCallback([&keyboardActions](){keyboardActions++;});
    PostMessageW(gui.windowHandle(),WM_HOTKEY,1,0);
    PostMessageW(gui.windowHandle(),WM_HOTKEY,2,0);
    PostMessageW(gui.windowHandle(),WM_KEYDOWN,'O',0);
    PostMessageW(gui.windowHandle(),WM_SYSKEYDOWN,VK_F4,0);
    gui.processMessages();
    result.members.push_back({"keyboard_actions_disabled",boolean(keyboardActions==0&&gui.isOpen()&&gui.isOverlayMode()==overlayBeforeKeys&&!gui.snapshotHotkeyHeld())});
    PostMessageW(gui.windowHandle(),WM_KEYDOWN,VK_ESCAPE,0);gui.processMessages();
    bool escapeSurvives=gui.isOpen()&&IsWindow(gui.windowHandle())&&!userExitRequested;
    SendMessageW(gui.windowHandle(),WM_COMMAND,IDCANCEL,0);gui.processMessages();
    bool cancelSurvives=gui.isOpen()&&IsWindow(gui.windowHandle())&&!userExitRequested;
    SendMessageW(gui.windowHandle(),WM_CLOSE,0,0);
    bool closeSurvives=gui.isOpen()&&IsWindow(gui.windowHandle())&&!IsWindowVisible(gui.windowHandle())&&!activityExpanded&&!userExitRequested;
    setActivityExpanded(true);
    bool restoredAfterClose=gui.isOpen()&&IsWindowVisible(gui.windowHandle())&&gui.isOverlayMode();
    if(gui.isOverlayMode())gui.toggleOverlayMode();
    result.members.push_back({"plain_q_does_not_quit",boolean(plainQSurvives)});
    result.members.push_back({"escape_does_not_quit",boolean(escapeSurvives)});
    result.members.push_back({"dialog_cancel_does_not_quit",boolean(cancelSurvives)});
    result.members.push_back({"window_close_keeps_app_running",boolean(closeSurvives)});
    result.members.push_back({"hud_restores_after_window_close",boolean(restoredAfterClose)});
    Json tabs=arr();
    SCMiner::RockStats sample;sample.mass=98000;sample.ore="Quantanium";
    for(int i=0;i<100;i++)observeMiningRock(sample,nullptr,"Stanton","Wala","MOLE",41002);
    endMiningRock();int encounters=0;for(auto& file:std::filesystem::directory_iterator(data/L"diary_inbox"))if(file.path().extension()==L".json")encounters++;
    result.members.push_back({"diary_native_encounters",num(encounters)});
    state=read(std::filesystem::u8path(directory)/"session_test_model.json");auto diaryModel=read(std::filesystem::u8path(directory)/"diary_test_model.json");bool editorRoute=false,shareRoute=false,navRoute=false,sessionRoute=false;int timelineColumns=0,timelineRows=0;
    const bool priceFixtures=std::filesystem::exists(std::filesystem::u8path(directory)/"pricing/commodities.json");
    for(int tab=-2;tab<(priceFixtures?16:14);tab++){
        HWND target;
        if(tab==-2)target=gui.windowHandle();
        else if(tab==-1){gui.toggleOverlayMode();target=gui.windowHandle();}
        else if(tab==5){
            SynthScanDiary::update(diaryModel,obj(),"");SynthScanDiary::open();target=SynthScanDiary::window();
            if(!field(diaryModel,"rows").items.empty()){
                ListView_SetItemState(GetDlgItem(target,411),0,LVIS_SELECTED|LVIS_FOCUSED,LVIS_SELECTED|LVIS_FOCUSED);
                SendMessageW(target,WM_COMMAND,440,0);editorRoute=read(data/L"workspace_command.json").textOr("action")=="diary_save";
                SynthScanDiary::update(diaryModel,obj({{"command_id",str("ui-save")},{"entry",field(field(diaryModel,"rows").items.front(),"entry")},{"note",str("Isolated UI fixture · not a real player record")}}),"");
            }
        }
        else if(tab==6){
            auto path=std::filesystem::u8path(directory)/"share_fixture.png";
            if(std::filesystem::exists(path)&&!field(diaryModel,"rows").items.empty()){
                SendMessageW(SynthScanDiary::window(),WM_COMMAND,456,0);shareRoute=read(data/L"workspace_command.json").textOr("action")=="diary_share";
                SynthScanDiary::update(diaryModel,obj({{"command_id",str("ui-share")},{"preview",str(utf8(path.wstring()))},{"note",str("Local preview only")}}),"");
            }
            target=SynthScanDiary::previewWindow();if(!target)target=SynthScanDiary::window();
        }
        else if(tab==7){SynthScanNav::update(read(std::filesystem::u8path(directory)/"navigation_test_model.json"));SynthScanNav::open();target=SynthScanNav::window();SendMessageW(target,WM_COMMAND,710,0);auto nc=read(data/L"workspace_command.json");navRoute=nc.textOr("action")=="nav_arm"&&nc.textOr("role")=="mark"&&!nc.textOr("body_id").empty();}
        else if(tab==8){state=read(std::filesystem::u8path(directory)/"piracy_test_model.json");lastStateAt=epoch();gui.setLiveModeActive(true);SendMessageW(gui.windowHandle(),WM_COMMAND,31811,0);result.members.push_back({"piracy_mode_pauses_scanner",boolean(piracyMode()&&text(GetDlgItem(gui.windowHandle(),1002))==L"Details +"&&read(data/L"native_settings.json").textOr("hud_mode")=="piracy")});observeMiningRock(sample,nullptr,"Stanton","Wala","MOLE",41002);int count=0;for(auto& f:std::filesystem::directory_iterator(data/L"diary_inbox"))if(f.path().extension()==L".json")count++;result.members.push_back({"piracy_blocks_mining_diary",boolean(count==encounters)});target=gui.windowHandle();
            SendMessageW(target,WM_COMMAND,1002,0);
            SendMessageW(target,WM_COMMAND,31814,0);auto waitCommand=read(data/L"piracy_command.json");
            bool waitRoute=waitCommand.textOr("action")=="toggle_wait"&&waitCommand.numberOr("owner_pid")==GetCurrentProcessId();
            SendMessageW(target,WM_COMMAND,31815,0);auto resetCommand=read(data/L"piracy_command.json");
            result.members.push_back({"piracy_wait_controls_route",boolean(waitRoute&&resetCommand.textOr("action")=="reset_wait"&&IsWindowVisible(GetDlgItem(target,31814))&&IsWindowVisible(GetDlgItem(target,31815)))});
            SendMessageW(target,WM_COMMAND,1002,0);
            RECT compact;GetWindowRect(target,&compact);COLORREF color=0;BYTE alpha=0;DWORD layerFlags=0;
            bool translucent=GetLayeredWindowAttributes(target,&color,&alpha,&layerFlags)&&alpha==HudTheme::Opacity;
            result.members.push_back({"piracy_compact_shared_width_translucent",boolean(compact.right-compact.left==gui.overlayMaxWidth()&&compact.bottom-compact.top<300&&translucent&&sessionHeight()==0&&!IsWindowVisible(GetDlgItem(target,31814)))});
            RECT before,after;GetWindowRect(target,&before);HWND foreground=GetForegroundWindow();SetWindowPos(target,HWND_NOTOPMOST,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_NOACTIVATE);
            auto request=obj({{"id",str("collapse-test")},{"action",str("set_activity_expanded")},{"at",num(epoch())},{"owner_pid",num(GetCurrentProcessId())},{"expanded",boolean(false)}});
            write(data/L"activity_hud_command.json",request);SendMessageW(host,WM_APP+42,0,0);
            bool collapsed=!IsWindowVisible(target)&&hudVisible&&!activityExpanded&&pirate;
            showHud(false);showHud(true);collapsed=collapsed&&!IsWindowVisible(target);
            bool persisted=!flag(read(data/L"native_settings.json"),"activity_expanded",true);
            request=obj({{"id",str("expand-test")},{"action",str("set_activity_expanded")},{"at",num(epoch())},{"owner_pid",num(GetCurrentProcessId())},{"expanded",boolean(true)}});
            write(data/L"activity_hud_command.json",request);SendMessageW(host,WM_APP+42,0,0);GetWindowRect(target,&after);
            bool restored=IsWindowVisible(target)&&activityExpanded&&pirate&&before.left==after.left&&before.top==after.top;
            bool raised=(GetWindowLongPtrW(target,GWL_EXSTYLE)&WS_EX_TOPMOST)!=0&&GetForegroundWindow()==foreground;
            SetWindowPos(target,HWND_NOTOPMOST,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_NOACTIVATE);mining->keepOverlayAboveGame();
            result.members.push_back({"activity_topmost_restored_without_activation",boolean(raised&&(GetWindowLongPtrW(target,GWL_EXSTYLE)&WS_EX_TOPMOST)!=0&&GetForegroundWindow()==foreground)});
            auto bad=obj({{"id",str("wrong-owner")},{"action",str("set_activity_expanded")},{"at",num(epoch())},{"owner_pid",num(GetCurrentProcessId()+1)},{"expanded",boolean(false)}});write(data/L"activity_hud_command.json",bad);SendMessageW(host,WM_APP+42,0,0);
            result.members.push_back({"activity_collapse_preserves_server_setting",boolean(collapsed&&persisted)});
            result.members.push_back({"activity_expand_restores_position_and_tab",boolean(restored&&activityExpanded&&activityCommandId=="expand-test")});
            result.members.push_back({"activity_tabs_visible",boolean(IsWindowVisible(GetDlgItem(target,31810))&&IsWindowVisible(GetDlgItem(target,31811)))});
        }
        else if(tab==9){state=obj({{"session_token",str("fixture")},{"identity",str("DEMO SHARD · US-EAST")},{"interdictions",obj({{"current",arr()},{"current_count",num(0)}})}});lastStateAt=epoch();target=gui.windowHandle();}
        else if(tab==10){SendMessageW(gui.windowHandle(),WM_COMMAND,31810,0);result.members.push_back({"mining_mode_restores_scanner",boolean(!piracyMode()&&text(GetDlgItem(gui.windowHandle(),1002))==L"Live on"&&read(data/L"native_settings.json").textOr("hud_mode")=="mining")});result.members.push_back({"mining_has_no_server_stats_footer",boolean(sessionHeight()==0)});target=gui.windowHandle();
            if(placementLocked)togglePlacement();SendMessageW(target,WM_ACTIVATEAPP,FALSE,0);
            bool unlocked=(GetWindowLongPtrW(target,GWL_EXSTYLE)&WS_EX_TRANSPARENT)!=0;
            POINT point{12,12};ClientToScreen(target,&point);bool caption=SendMessageW(target,WM_NCHITTEST,0,MAKELPARAM(point.x,point.y))==HTTRANSPARENT;
            SendMessageW(target,WM_COMMAND,31812,0);bool locked=(GetWindowLongPtrW(target,GWL_EXSTYLE)&WS_EX_TRANSPARENT)!=0;
            SendMessageW(target,WM_COMMAND,31812,0);bool unlockedAgain=(GetWindowLongPtrW(target,GWL_EXSTYLE)&WS_EX_TRANSPARENT)!=0;
            result.members.push_back({"hud_passive_while_game_active",boolean(unlocked&&caption&&unlockedAgain)});result.members.push_back({"hud_lock_clickthrough",boolean(locked&&!hudLocked())});
        }
        else if(tab==11){
            Json questLines=arr();for(auto value:{"Configured payout: 12,000 aUEC","Mission participants: 2","Equal-split scenario: 6,000 aUEC each","Adagio / Standing: +100 base rep","Equal-split scenario: +50 rep each","Adagio: 249 / 800 verified"})questLines.items.push_back(str(value));
            state=obj({{"questing",obj({{"title",str("DEMO · Delivery contract")},{"count",num(2)},{"source",str("Selected contract · not game tracking")},{"footer",str("Synthetic fixture · balances verified 12s ago")},{"lines",questLines}})}});
            lastStateAt=epoch();SendMessageW(gui.windowHandle(),WM_COMMAND,31813,0);target=gui.windowHandle();
            bool selected=questingMode()&&!piracyMode()&&read(data/L"native_settings.json").textOr("hud_mode")=="questing"&&text(GetDlgItem(target,1002))==L"Next";
            observeMiningRock(sample,nullptr,"Stanton","Wala","MOLE",41002);int count=0;for(auto& f:std::filesystem::directory_iterator(data/L"diary_inbox"))if(f.path().extension()==L".json")count++;
            result.members.push_back({"questing_mode_pauses_scanner_and_diary",boolean(selected&&count==encounters&&IsWindowVisible(GetDlgItem(target,31813)))});
            SendMessageW(target,WM_COMMAND,1002,0);auto qc=read(data/L"questing_command.json");result.members.push_back({"questing_next_contract_route",boolean(qc.textOr("action")=="next"&&qc.numberOr("owner_pid")==GetCurrentProcessId())});
            setMode(1);setMode(0);bool resumed=!activityMode()&&text(GetDlgItem(target,1002))==L"Live on";setMode(2);
            result.members.push_back({"questing_piracy_mining_resume",boolean(resumed&&questingMode()&&text(GetDlgItem(target,1002))==L"Next")});
        }
        else if(tab==12){state=read(std::filesystem::u8path(directory)/"piracy_test_model.json");lastStateAt=epoch();setMode(1);SendMessageW(gui.windowHandle(),WM_COMMAND,1002,0);target=gui.windowHandle();result.members.push_back({"piracy_details_expand",boolean(piracyDetails()&&IsWindowVisible(GetDlgItem(target,31814))&&IsWindowVisible(GetDlgItem(target,31817)))});}
        else if(tab==15||(tab==13&&!priceFixtures)){
            if(!gui.isOverlayMode())gui.toggleOverlayMode();
            setMode(3);target=gui.windowHandle();
            auto fixture=std::filesystem::u8path(directory)/"hangar_card.png";
            if(std::filesystem::exists(fixture)){std::error_code error;std::filesystem::copy_file(fixture,data/L"hangar_hud.png",std::filesystem::copy_options::overwrite_existing,error);write(data/L"hangar_hud.json",obj({{"at",num(epoch())},{"owner_pid",num(GetCurrentProcessId())}}));}
            gui.refreshActivityLayout();for(int frame=0;frame<8;frame++){gui.processMessages();UpdateWindow(target);Sleep(20);}
            RECT cardRect{};GetClientRect(target,&cardRect);
            bool selected=hangarsMode()&&!piracyMode()&&!questingMode()&&read(data/L"native_settings.json").textOr("hud_mode")=="hangars";
            result.members.push_back({"hangars_tab_compact_and_pauses_scanner",boolean(selected&&!IsWindowVisible(GetDlgItem(target,1002))&&IsWindowVisible(GetDlgItem(target,31818))&&sessionHeight()==0&&cardRect.bottom<=240)});
            observeMiningRock(sample,nullptr,"Stanton","Wala","MOLE",41002);int count=0;for(auto& f:std::filesystem::directory_iterator(data/L"diary_inbox"))if(f.path().extension()==L".json")count++;
            result.members.push_back({"hangars_blocks_mining_diary",boolean(count==encounters)});
            setMode(0);bool resumed=!activityMode()&&text(GetDlgItem(target,1002))==L"Live on";setMode(3);gui.refreshActivityLayout();gui.processMessages();
            result.members.push_back({"hangars_mining_resume",boolean(resumed&&hangarsMode())});
        }
        else if(tab==13||tab==14){
            setMode(0);if(tab==13&&!gui.isOverlayMode())gui.toggleOverlayMode();
            if(tab==14&&gui.isOverlayMode())gui.toggleOverlayMode();
            auto prices=std::make_shared<SCMiner::RockPriceBook>();std::string why;
            auto cache=std::filesystem::u8path(directory)/"pricing";
            bool loaded=prices->read(encode(read(cache/"commodities.json")),encode(read(cache/"terminals.json")),encode(read(cache/"raw_prices.json")),encode(read(cache/"prices.json")),encode(read(cache/"market_averages.json")),(long long)epoch(),"4.10.2",why);
            gui.setUexPrices(true,nullptr,(long long)epoch(),"");gui.setRockPrices(loaded?prices:nullptr,why);
            sample.ore="Gold";sample.mass=40000;sample.scu=100;gui.updateRock(sample);
            SCMiner::RockContents contents;contents.whole=true;contents.parts={{"Gold",false,10,1000},{"Gold",false,20,350},{"",true,70,0}};gui.setRockContents(contents);
            const auto captured=read(std::filesystem::u8path(directory)/"mining_frame_model.json");
            if(!field(captured,"parts").items.empty()) {
                sample.mass=(float)captured.numberOr("mass");sample.scu=(float)captured.numberOr("scu");sample.ore=captured.textOr("ore");
                sample.resistance=(float)captured.numberOr("resistance");sample.instability=(float)captured.numberOr("instability");
                gui.setCurrentSystem(captured.textOr("system"));
                gui.updateRock(sample);contents.parts.clear();contents.whole=flag(captured,"whole");contents.partial=flag(captured,"partial");contents.sum=0;
                for(const auto& p:field(captured,"parts").items)contents.parts.push_back({p.textOr("ore"),p.textOr("ore").empty(),(float)p.numberOr("percent"),(int)p.numberOr("quality")});
                for(const auto& p:contents.parts)contents.sum+=p.percent;
                gui.setRockContents(contents);
            }
            auto value=prices->estimate(sample.scu,contents,captured.textOr("system","Stanton"),2,(long long)epoch());
            result.members.push_back({tab==13?"rock_price_live_payloads":"rock_price_full_layout",boolean(loaded&&value.rawKnown&&value.refinedKnown&&(!field(captured,"parts").items.empty()||value.playerCoverage>0))});
            for(int frame=0;frame<8;frame++){gui.processMessages();InvalidateRect(gui.windowHandle(),nullptr,FALSE);UpdateWindow(gui.windowHandle());Sleep(20);}
            target=gui.windowHandle();
        }
        else{workspace(tab);target=panel;if(tab==0){
            int shipType=int(SendMessageW(kind,CB_FINDSTRINGEXACT,-1,(LPARAM)L"Ship"));SendMessageW(kind,CB_SETCURSEL,shipType,0);updateDirectoryCategories();
            bool scoped=true;int categories=int(SendMessageW(category,CB_GETCOUNT,0,0));
            for(int i=1;i<categories;i++){wchar_t label[512]{};SendMessageW(category,CB_GETLBTEXT,i,(LPARAM)label);bool found=false;for(const auto& row:field(library,"rows").items)if(row.textOr("kind")=="Ship"&&wide(row.textOr("category"))==label)found=true;scoped=scoped&&found;}
            result.members.push_back({"finder_categories_scoped_to_type",boolean(scoped&&shipType>=0)});
            result.members.push_back({"finder_redundant_actions_removed",boolean(!GetDlgItem(panel,211)&&!GetDlgItem(panel,228))});
            SetWindowTextW(search,wide(read(std::filesystem::u8path(directory)/"finder_test_model.json").textOr("query","Arrow")).c_str());listRows();if(!visible.empty()){ListView_SetItemState(listing,0,LVIS_SELECTED|LVIS_FOCUSED,LVIS_SELECTED|LVIS_FOCUSED);selection();}
        }if(tab==2){timelineColumns=Header_GetItemCount(ListView_GetHeader(listing));timelineRows=ListView_GetItemCount(listing);SendMessageW(panel,WM_COMMAND,222,0);sessionRoute=read(data/L"workspace_command.json").textOr("action")=="session_view";}}
        gui.processMessages();UpdateWindow(target);
        RECT rc;GetClientRect(target,&rc);HDC dc=GetDC(target),mem=CreateCompatibleDC(dc);HBITMAP bm=CreateCompatibleBitmap(dc,rc.right,rc.bottom);auto old=SelectObject(mem,bm);
        DWORD affinity=0;GetWindowDisplayAffinity(target,&affinity);SetWindowDisplayAffinity(target,WDA_NONE);PrintWindow(target,mem,PW_CLIENTONLY);SetWindowDisplayAffinity(target,affinity);
        BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bi.bmiHeader.biWidth=rc.right;bi.bmiHeader.biHeight=-rc.bottom;bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;bi.bmiHeader.biCompression=BI_RGB;
        cv::Mat image(rc.bottom,rc.right,CV_8UC4);SelectObject(mem,old);GetDIBits(dc,bm,0,rc.bottom,image.data,&bi,DIB_RGB_COLORS);std::string name=tab==-2?"native_main":tab==-1?"native_overlay":"workspace_"+std::to_string(tab);cv::imwrite((std::filesystem::u8path(directory)/(name+".png")).string(),image);
        DeleteObject(bm);DeleteDC(mem);ReleaseDC(target,dc);if(tab>=0)tabs.items.push_back(num(tab));
    }
    result.members.push_back({"tabs",tabs});result.members.push_back({"startup_settings",boolean(autoCheck&&scanCheck&&hudCheck)});
    result.members.push_back({"session_filter_route",boolean(sessionRoute)});result.members.push_back({"session_columns",num(timelineColumns)});result.members.push_back({"session_rows",num(timelineRows)});result.members.push_back({"navigation_arm_route",boolean(navRoute)});result.members.push_back({"diary_editor_route",boolean(editorRoute)});result.members.push_back({"diary_share_route",boolean(shareRoute)});
    SendMessageW(scanCheck,BM_SETCHECK,BST_UNCHECKED,0);SendMessageW(hudCheck,BM_SETCHECK,BST_UNCHECKED,0);saveOptions();
    auto saved=read(data/L"native_settings.json");result.members.push_back({"snare_watch_setting",boolean(flag(saved,"snare_alerts",false))});bool persisted=!flag(saved,"scan_on_launch",true)&&!flag(saved,"show_hud",true);
    result.members.push_back({"settings_persisted",boolean(persisted)});
    showHud(true);bool shown=IsWindowVisible(gui.windowHandle())!=FALSE;
    showHud(false);bool hidden=IsWindowVisible(gui.windowHandle())==FALSE;
    SendMessageW(host,WM_HOTKEY,HOTKEY,0);
    bool hotkeyIgnored=!IsWindowVisible(gui.windowHandle())&&!hotkeyOK;
    result.members.push_back({"mouse_visibility_route",boolean(shown&&hidden)});
    result.members.push_back({"hotkey_messages_ignored",boolean(hotkeyIgnored)});
    // Hidden-window integration fixture: repeated ready notifications must not
    // hide/show the mounted page; navigation must retain redraw suppression.
    WNDCLASSW transitionClass{};transitionClass.hInstance=GetModuleHandleW(nullptr);transitionClass.lpszClassName=L"SynthPageTransitionFixture";
    transitionClass.lpfnWndProc=[](HWND h,UINT m,WPARAM w,LPARAM l)->LRESULT{if(m==WM_SHOWWINDOW)SetWindowLongPtrW(h,GWLP_USERDATA,GetWindowLongPtrW(h,GWLP_USERDATA)+1);return DefWindowProcW(h,m,w,l);};RegisterClassW(&transitionClass);
    HWND fixtureRoot=CreateWindowW(transitionClass.lpszClassName,L"",WS_POPUP,-32000,-32000,640,480,nullptr,nullptr,transitionClass.hInstance,nullptr);
    SynthPages::initialize(fixtureRoot);SynthPages::place(0,0,640,480,true);
    HWND first=CreateWindowW(transitionClass.lpszClassName,L"",WS_POPUP,0,0,640,480,nullptr,nullptr,transitionClass.hInstance,nullptr);
    HWND second=CreateWindowW(transitionClass.lpszClassName,L"",WS_POPUP,0,0,640,480,nullptr,nullptr,transitionClass.hInstance,nullptr);
    SynthPages::mount(first);auto shows=GetWindowLongPtrW(first,GWLP_USERDATA);SynthPages::mount(first);
    bool stable=GetWindowLongPtrW(first,GWLP_USERDATA)==shows;
    auto oldGeneration=SynthPages::generation();SynthPages::hide();SynthPages::mount(first);
    SendMessageW(SynthPages::host(),WM_APP+417,(WPARAM)first,oldGeneration);
    bool lateReady=(GetWindowLongPtrW(first,GWL_STYLE)&WS_VISIBLE)!=0&&SynthPages::current()==first;
    result.members.push_back({"stale_page_ready_cannot_hide_reused_page",boolean(lateReady)});
    SynthPages::beginTransition();SynthPages::mount(second);SynthPages::place(0,0,600,440,true);
    bool held=(GetWindowLongPtrW(SynthPages::host(),GWL_STYLE)&WS_VISIBLE)==0;
    SynthPages::endTransition();bool committed=(GetWindowLongPtrW(SynthPages::host(),GWL_STYLE)&WS_VISIBLE)!=0&&SynthPages::current()==second&&GetParent(second)==SynthPages::host();
    result.members.push_back({"page_ready_mount_is_idempotent",boolean(stable)});result.members.push_back({"page_transition_holds_redraw_until_ready",boolean(held&&committed)});
    SynthPages::close();DestroyWindow(first);DestroyWindow(second);DestroyWindow(fixtureRoot);
    write(std::filesystem::u8path(directory)/"ui_test.json",result);shutdown();return field(library,"rows").items.empty()||!persisted||!shown||!hidden||!hotkeyIgnored?3:0;
}
}
