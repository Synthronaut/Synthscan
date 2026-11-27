#include "SynthDirectoryCard.h"
#include "SynthJson.h"
#include "FinderLayout.h"
#include <gdiplus.h>
#include <windowsx.h>
#include <algorithm>
#include <map>
#include <uxtheme.h>

namespace SynthDirectoryCard {
namespace {
using namespace SynthScan;
struct Model {Json item,shops;bool favorite=false;int scroll=0,total=0;};
std::map<HWND,Model> models;
const Gdiplus::Color BG(255,19,22,28),CARD(255,27,31,38),INK(255,237,240,244),MUTED(255,151,163,178),GOLD(255,98,204,255),LINE(255,48,56,68);
const Gdiplus::Color GREEN(255,92,215,162),RED(255,245,127,130);
void text(Gdiplus::Graphics& g,const std::string& value,float x,float y,float width,float height,float size,Gdiplus::Color color,bool bold=false){
    Gdiplus::Font font(L"Segoe UI",size,bold?Gdiplus::FontStyleBold:Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);
    Gdiplus::SolidBrush brush(color);Gdiplus::StringFormat format;format.SetTrimming(Gdiplus::StringTrimmingEllipsisCharacter);
    g.DrawString(wide(value).c_str(),-1,&font,Gdiplus::RectF(x,y,width,height),&format,&brush);
}
void rounded(Gdiplus::Graphics& g,float x,float y,float width,float height){
    Gdiplus::GraphicsPath p;float d=16;p.AddArc(x,y,d,d,180,90);p.AddArc(x+width-d,y,d,d,270,90);p.AddArc(x+width-d,y+height-d,d,d,0,90);p.AddArc(x,y+height-d,d,d,90,90);p.CloseFigure();
    Gdiplus::SolidBrush b(CARD);g.FillPath(&b,&p);Gdiplus::Pen pen(LINE);g.DrawPath(&pen,&p);
}
std::string price(double value){std::ostringstream out;out<<std::fixed<<std::setprecision(0)<<value;auto result=out.str();for(int at=int(result.size())-3;at>0;at-=3)result.insert(at,",");return result;}
std::string statValue(const Json& mode,const char* key){auto value=mode.find(key);if(!value||value->kind!=Json::Kind::Number)return "—";std::ostringstream out;out<<std::fixed<<std::setprecision(2)<<value->number;auto s=out.str();while(!s.empty()&&s.back()=='0')s.pop_back();if(!s.empty()&&s.back()=='.')s.pop_back();return s;}
void paint(HWND window){
    PAINTSTRUCT ps{};HDC dc=BeginPaint(window,&ps);RECT r{};GetClientRect(window,&r);auto& m=models[window];
    if(r.right>0&&r.bottom>0){
        Gdiplus::Bitmap bitmap(r.right,r.bottom,PixelFormat32bppPARGB);Gdiplus::Graphics g(&bitmap);g.Clear(BG);
        float scale=GetDpiForWindow(window)/96.f;m.scroll=std::clamp(m.scroll,0,std::max(0,m.total-int(r.bottom/scale)));g.ScaleTransform(scale,scale);g.TranslateTransform(0,-float(m.scroll));g.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);g.SetTextRenderingHint(Gdiplus::TextRenderingHintClearTypeGridFit);
        float width=r.right/scale,pad=16,y=12;
        if(m.item.textOr("name").empty())text(g,"Select an item to see prices and places to buy it.",pad,y,width-32,40,14,MUTED);
        else {
            text(g,m.item.textOr("name"),pad,y,width-200,30,21,INK,true);
            const auto& wikelo=field(m.item,"wikelo_turnin");
            bool isWikelo=!wikelo.textOr("task").empty()||m.item.textOr("category").find("Wikelo")!=std::string::npos||m.item.textOr("id").find("wikelo-")==0;
            std::string kindBadge=isWikelo?(m.item.textOr("category")=="Wikelo Barter Ships"?"WIKELO SHIP":m.item.textOr("category")=="Wikelo Weapons"?"WIKELO WEAPON":m.item.textOr("category")=="Wikelo Armor"?"WIKELO ARMOR":m.item.textOr("category")=="Wikelo Currencies"?"WIKELO CURRENCY":"WIKELO ITEM"):m.item.textOr("kind");
            text(g,m.favorite?"FAVORITE  ·  "+kindBadge:kindBadge,width-180,y+5,164,22,11,GOLD,true);
            y+=42;
            const auto& ship=field(m.item,"ship_stats");const auto& overview=field(m.item,"ship_overview");
            if(m.item.textOr("kind")=="Ship"||m.item.textOr("kind")=="Vehicle"){
                text(g,"STOCK SHIP OVERVIEW",pad,y,width-32,20,10,MUTED,true);y+=24;
                auto hangarInfo=FinderLayout::classifyShipHangar(m.item);
                auto role=ship.textOr("role",m.item.textOr("category"));
                std::string headerLine=role+(flag(overview,"concept")?" · CONCEPT LISTING":"");
                if(!hangarInfo.hangar.empty())headerLine+="  ·  "+hangarInfo.hangar+" Hangar";
                text(g,headerLine,pad,y,width-32,24,15,GOLD,true);y+=30;
                const auto& ports=field(ship,"hardpoints");const auto& groups=field(ports,"groups").items;
                text(g,"COMPONENT SLOTS & WEAPON MOUNTS",pad,y,width-32,18,10,MUTED,true);y+=24;
                if(groups.empty()){text(g,"Mount limits unavailable for this exact ship.",pad,y,width-32,24,12,MUTED);y+=30;}
                else{
                    int cols=width>=650?3:2;float cell=(width-32-(cols-1)*10)/cols;
                    for(size_t i=0;i<groups.size();++i){const auto& port=groups[i];float x=pad+(i%cols)*(cell+10),top=y+(i/cols)*74;rounded(g,x,top,cell,64);
                        auto minimum=std::max(1,int(port.numberOr("minimum"))),maximum=int(port.numberOr("maximum"));
                        auto limit=minimum==maximum?"S"+std::to_string(maximum):"S"+std::to_string(minimum)+"–S"+std::to_string(maximum);
                        text(g,port.textOr("label"),x+12,top+8,cell-24,18,11,MUTED,true);
                        text(g,std::to_string(int(port.numberOr("count")))+" × "+limit,x+12,top+27,cell-24,30,23,GOLD,true);
                    }
                    y+=((groups.size()+cols-1)/cols)*74;
                    text(g,"With stock mounts / turrets · mount size and required tags can limit swaps",pad,y,width-32,30,10,MUTED);y+=34;
                    if(ports.textOr("status")=="partial"){text(g,"Some mount limits are unavailable; only resolved slots are shown.",pad,y,width-32,28,10,MUTED);y+=32;}
                }
                text(g,"BASIC STOCK SPECS",pad,y,width-32,18,10,MUTED,true);y+=24;
                const char* labels[]={"HULL HP","STOCK SHIELDS","CARGO","CREW","LENGTH","HANGAR"};
                std::string lenStr=statValue(overview,"length");
                if(lenStr!="—")lenStr+=" m";
                std::string hullVal=ship.find("hull_hp")?statValue(ship,"hull_hp"):statValue(ship,"body_hp");
                std::string values[]={hullVal,statValue(ship,"shield_hp"),statValue(overview,"scu"),overview.textOr("crew","—"),lenStr,hangarInfo.hangar.empty()?"—":hangarInfo.hangar};
                std::string hangarUnit=hangarInfo.sizeLabel.empty()?"landing bay":hangarInfo.sizeLabel;
                const char* units[]={"total hull HP","generator capacity","SCU · UEX","listed · UEX","hull length",hangarUnit.c_str()};
                int columns=width>=860?6:width>=560?3:2;float tile=(width-32-(columns-1)*10)/columns;
                for(int i=0;i<6;++i){
                    float x=pad+(i%columns)*(tile+10),top=y+(i/columns)*86;
                    rounded(g,x,top,tile,76);
                    text(g,labels[i],x+10,top+8,tile-20,16,9,MUTED,true);
                    text(g,values[i],x+10,top+25,tile-20,29,(i>=4)?16:21,(i==5)?GOLD:INK,true);
                    text(g,units[i],x+10,top+55,tile-20,16,10,MUTED);
                }
                y+=((6+columns-1)/columns)*86;
                std::string defLine="Armor taken: physical ×"+statValue(ship,"armor_physical")+" · energy ×"+statValue(ship,"armor_energy");
                if(ship.find("armor_deflection_physical")||ship.find("armor_deflection_energy"))defLine+=" · Deflect: Ballistic "+statValue(ship,"armor_deflection_physical")+" / Laser "+statValue(ship,"armor_deflection_energy");
                if(ship.find("quantum_fuel_scu"))defLine+=" · QT Tank: "+statValue(ship,"quantum_fuel_scu")+" SCU";
                text(g,defLine,pad,y,width-32,22,12,INK);y+=26;
                std::string dimLine="Hangar: "+hangarInfo.hangar+" ("+(hangarInfo.sizeLabel.empty()?"Size —":hangarInfo.sizeLabel)+") · Dimensions: "+statValue(overview,"length")+"m (L) × "+statValue(overview,"width")+"m (W) × "+statValue(overview,"height")+"m (H)";
                text(g,dimLine,pad,y,width-32,22,12,GOLD);y+=26;
                text(g,"Defense: "+ship.textOr("patch","not available for this exact ship")+" · body HP is not total survival HP",pad,y,width-32,32,10,MUTED);y+=36;
                text(g,"Basic specs: UEX · patch "+overview.textOr("patch","not reported")+" · — = unavailable",pad,y,width-32,30,10,MUTED);y+=34;
            }
            const auto& stats=field(m.item,"weapon_stats");
            if(!stats.textOr("status").empty()){
                text(g,"STOCK SHIP WEAPON · GAME FILES",pad,y,width-32,20,10,MUTED,true);y+=24;
                if(field(stats,"modes").items.empty()){text(g,"Statistics unavailable for this firing model.",pad,y,width-32,22,12,MUTED);y+=30;}
                for(const auto& mode:field(stats,"modes").items){
                    text(g,mode.textOr("name","Primary")+" · direct-hit values",pad,y,width-32,22,12,INK);y+=26;
                    const char* labels[]={"HULL ALPHA / SHOT","BURST DPS · CALCULATED","FIRE RATE","PROJECTILE SPEED"};
                    const char* keys[]={"alpha","burst_dps","rpm","projectile_speed"};const char* units[]={"physical + energy","damage / second","rounds / minute","meters / second"};
                    int columns=width>=650?4:2;float tile=(width-32-(columns-1)*10)/columns;
                    for(int i=0;i<4;++i){float x=pad+(i%columns)*(tile+10),top=y+(i/columns)*86;rounded(g,x,top,tile,76);text(g,labels[i],x+10,top+8,tile-20,16,9,MUTED,true);text(g,statValue(mode,keys[i]),x+10,top+25,tile-20,29,21,INK,true);text(g,units[i],x+10,top+55,tile-20,16,10,MUTED);}
                    y+=columns==4?86:172;
                    if(mode.numberOr("distortion_alpha")>0){text(g,"Distortion (separate): "+statValue(mode,"distortion_alpha")+" / shot · "+statValue(mode,"distortion_dps")+" DPS",pad,y,width-32,20,11,GOLD);y+=24;}
                }
                text(g,"Stock, full-rate burst · excludes spin-up, recharge, heat pauses, hit chance and crafted bonuses",pad,y,width-32,32,10,MUTED);y+=38;
            }
            if(isWikelo){
                text(g,"WIKELO TURN-IN TASK REQUIREMENTS",pad,y,width-260,20,10,MUTED,true);
                text(g,"BANU BARTER · FREIGHT ELEVATOR",width-250,y,234,20,10,GOLD,true);y+=26;

                // 1. Task Header Box
                rounded(g,pad,y,width-32,74);
                std::string taskName=wikelo.textOr("task");
                if(taskName.empty())taskName="Wikelo Barter Turn-in";
                text(g,"CONTRACT: \""+taskName+"\"",pad+16,y+10,width-260,24,15,INK,true);
                text(g,"NO aUEC COST",width-238,y+10,202,24,16,GREEN,true);
                text(g,"BARTER TURN-IN ONLY",width-238,y+32,202,18,10,GOLD,true);
                text(g,"Deliver required Favors & components via station freight elevator.",pad+16,y+38,width-260,20,11,MUTED);
                y+=84;

                // 2. Primary Currency: Wikelo Favors or Direct Barter
                double count=wikelo.numberOr("favors",0);
                if(count>0){
                    rounded(g,pad,y,width-32,84);
                    text(g,"PRIMARY BARTER CURRENCY",pad+16,y+10,width-260,18,10,MUTED,true);
                    std::string favorsLabel=wikelo.textOr("favors_label");
                    if(favorsLabel.empty()){
                        std::ostringstream fo;fo<<int(count)<<" × Wikelo Favors";favorsLabel=fo.str();
                    }
                    text(g,favorsLabel,pad+16,y+28,width-260,28,21,GOLD,true);
                    text(g,"Physical trade tokens · Not in mobiGlas balance · Manage as inventory cargo",pad+16,y+58,width-32,18,11,INK);
                    y+=94;

                    // 3. How to Earn Favors Panel
                    rounded(g,pad,y,width-32,74);
                    text(g,"HOW TO EARN WIKELO FAVORS (1 FAVOR PER TURN-IN):",pad+16,y+10,width-64,18,10,MUTED,true);
                    text(g,"• 50× MG Scrip    • 50× Council Scrip    • 50× Carinite    • 12× Irradiated Valakkar Pearls (AA)",pad+16,y+30,width-64,22,12,INK,true);
                    text(g,"Exchange scrips or rare commodities at Wikelo Emporium terminals.",pad+16,y+50,width-64,18,10,MUTED);
                    y+=84;
                } else {
                    rounded(g,pad,y,width-32,68);
                    text(g,"PRIMARY BARTER: DIRECT MATERIAL TURN-IN",pad+16,y+10,width-64,18,10,MUTED,true);
                    text(g,"No Wikelo Favors required. Deliver the exact materials and items listed below.",pad+16,y+32,width-64,22,12,INK,true);
                    y+=78;
                }

                // 4. Required Turn-in Components / Items
                const auto& reqItems=field(wikelo,"items").items;
                if(!reqItems.empty()){
                    text(g,"REQUIRED TURN-IN COMPONENTS & MATERIALS",pad,y,width-32,20,10,MUTED,true);y+=24;
                    for(const auto& req:reqItems){
                        rounded(g,pad,y,width-32,64);
                        text(g,req.textOr("label",req.textOr("name")),pad+16,y+10,width-220,24,15,INK,true);
                        text(g,req.textOr("detail","Required turn-in component"),pad+16,y+35,width-220,20,11,MUTED);
                        text(g,"REQUIRED",width-190,y+12,160,20,12,GOLD,true);
                        text(g,"Deposit in elevator",width-190,y+34,160,18,10,MUTED);
                        y+=74;
                    }
                }

                // 5. Locations & Prerequisite Box
                rounded(g,pad,y,width-32,80);
                text(g,"TURN-IN LOCATIONS & UNLOCK PREREQUISITE",pad+16,y+10,width-64,18,10,MUTED,true);
                std::string locs=wikelo.textOr("locations","Wikelo Emporiums: Dasi Station (Hurston) · Selo Station (Crusader) · Kinga Station (microTech)");
                text(g,locs,pad+16,y+29,width-64,22,12,INK,true);
                std::string prereq=wikelo.textOr("prerequisite","Prerequisite: Complete \"Wikelo Arrive to System\" contract in mobiGlas Contract Manager");
                text(g,prereq,pad+16,y+52,width-64,18,10,GOLD);
                y+=90;

                text(g,"Wikelo turn-in data: starcitizen.tools/Wikelo · verified for Alpha 4.1+",pad,y,width-32,20,10,MUTED);
                y+=26;
            } else if(m.item.textOr("kind")!="Blueprint"){
            text(g,"WHERE TO BUY",pad,y,200,20,10,MUTED,true);
            text(g,"UEX CORP · IN-GAME SHOPS",width-228,y,212,20,10,MUTED);y+=26;
            const auto& rows=field(m.shops,"rows").items;
            double lowest=0,highest=0;
            for(const auto& row:rows){double value=row.numberOr("price");if(std::isfinite(value)&&value>0){if(!lowest||value<lowest)lowest=value;highest=std::max(highest,value);}}
            if(!m.item.textOr("item_id").empty()){
                if(rows.empty()){
                    std::string message=flag(m.shops,"loading")?"Checking shop prices…":flag(m.shops,"error")?"Shop lookup unavailable. Retrying automatically.":"No retail listings reported for this item.";
                    rounded(g,pad,y,width-32,61);text(g,message,pad+16,y+12,width-64,24,14,INK);
                    text(g,flag(m.shops,"loading")?"Prices and locations will appear here.":"UEX listings do not confirm current shop stock.",pad+16,y+36,width-64,18,11,MUTED);y+=73;
                }
                for(const auto& row:rows){
                    rounded(g,pad,y,width-32,88);
                    Gdiplus::Pen pin(GOLD,1.7f);g.DrawEllipse(&pin,pad+16,y+19,12.f,12.f);g.DrawLine(&pin,pad+17,y+29,pad+22,y+38);g.DrawLine(&pin,pad+27,y+29,pad+22,y+38);
                    text(g,row.textOr("shop"),pad+42,y+10,width-306,25,16,INK,true);
                    text(g,row.textOr("place"),pad+42,y+37,width-306,22,12,MUTED);
                    auto deal=FinderLayout::compare(row.numberOr("price"),lowest,highest);
                    auto color=deal==FinderLayout::Deal::Lowest?GREEN:deal==FinderLayout::Deal::Higher?RED:GOLD;
                    text(g,price(row.numberOr("price")),width-238,y+10,202,30,23,color,true);
                    text(g,"aUEC / each",width-236,y+43,200,18,11,MUTED);
                    if(deal!=FinderLayout::Deal::Neutral)text(g,deal==FinderLayout::Deal::Lowest?"LOWEST LISTED PRICE":"+"+price(row.numberOr("price")-lowest)+" vs lowest",width-236,y+64,200,18,10,color,true);
                    text(g,row.textOr("reported_label")+"  ·  "+row.textOr("patch_label"),pad+42,y+64,width-306,18,10,flag(row,"different_patch")?GOLD:MUTED);
                    y+=98;
                }
                auto checked=m.shops.textOr("checked_label");
                if(!checked.empty()){text(g,"Checked "+checked+(flag(m.shops,"stale")?" · cached / refresh overdue":""),pad,y,width-32,19,10,MUTED);y+=22;}
                if(!rows.empty()){text(g,"Community-reported prices · current stock is not guaranteed",pad,y,width-32,19,10,MUTED);y+=26;}
                if(flag(m.shops,"error")&&!rows.empty()){text(g,"Refresh unavailable · showing the last successful lookup",pad,y,width-32,20,11,GOLD);y+=25;}
            }
            }
            auto notes=m.item.textOr("detail");
            if(!notes.empty()){
                text(g,isWikelo?"WIKELO TASK & CONTRACT BRIEFING":m.item.textOr("kind")=="Blueprint"?"CRAFTING & ACQUISITION":"ITEM DETAILS",pad,y,width-32,20,10,MUTED,true);y+=24;
                Gdiplus::Font f(L"Segoe UI",12,Gdiplus::FontStyleRegular,Gdiplus::UnitPixel);Gdiplus::RectF bounds;auto value=wide(notes);
                g.MeasureString(value.c_str(),-1,&f,Gdiplus::RectF(pad,y,width-32,100000),&bounds);
                text(g,notes,pad,y,width-32,bounds.Height+8,12,MUTED);y+=bounds.Height+16;
            }
        }
        m.total=int(y+10);int height=int(r.bottom/scale);m.scroll=std::clamp(m.scroll,0,std::max(0,m.total-height));
        SCROLLINFO si{sizeof(si),SIF_RANGE|SIF_PAGE|SIF_POS};si.nMax=m.total-1;si.nPage=height;si.nPos=m.scroll;SetScrollInfo(window,SB_VERT,&si,TRUE);
        Gdiplus::Graphics screen(dc);screen.DrawImage(&bitmap,0,0);
    }
    EndPaint(window,&ps);
}
LRESULT CALLBACK procedure(HWND window,UINT message,WPARAM wp,LPARAM lp){
    if(message==WM_PAINT){paint(window);return 0;}if(message==WM_ERASEBKGND)return 1;
    if(message==WM_SIZE){InvalidateRect(window,nullptr,FALSE);return 0;}
    if(message==WM_MOUSEWHEEL||message==WM_VSCROLL||message==WM_KEYDOWN){
        auto& m=models[window];int change=0;SCROLLINFO si{sizeof(si),SIF_ALL};GetScrollInfo(window,SB_VERT,&si);
        if(message==WM_MOUSEWHEEL)change=-GET_WHEEL_DELTA_WPARAM(wp)/WHEEL_DELTA*42;
        else if(message==WM_KEYDOWN){if(wp==VK_DOWN)change=28;else if(wp==VK_UP)change=-28;else if(wp==VK_NEXT)change=int(si.nPage)-24;else if(wp==VK_PRIOR)change=24-int(si.nPage);else return DefWindowProcW(window,message,wp,lp);}
        else switch(LOWORD(wp)){case SB_LINEUP:change=-28;break;case SB_LINEDOWN:change=28;break;case SB_PAGEUP:change=-int(si.nPage);break;case SB_PAGEDOWN:change=si.nPage;break;case SB_THUMBTRACK:change=si.nTrackPos-m.scroll;break;}
        m.scroll=std::clamp(m.scroll+change,0,std::max(0,m.total-int(si.nPage)));InvalidateRect(window,nullptr,FALSE);return 0;
    }
    if(message==WM_LBUTTONDOWN)SetFocus(window);
    if(message==WM_NCDESTROY)models.erase(window);
    return DefWindowProcW(window,message,wp,lp);
}
}
HWND create(HWND parent,int id,int x,int y,int width,int height){
    WNDCLASSW cls{};cls.lpfnWndProc=procedure;cls.hInstance=GetModuleHandleW(nullptr);cls.hCursor=LoadCursor(nullptr,IDC_ARROW);cls.lpszClassName=L"SynthScanDirectoryCard";RegisterClassW(&cls);
    HWND window=CreateWindowExW(0,cls.lpszClassName,L"Item purchase details",WS_CHILD|WS_VISIBLE|WS_TABSTOP|WS_VSCROLL,x,y,width,height,parent,reinterpret_cast<HMENU>(INT_PTR(id)),cls.hInstance,nullptr);
    SetWindowTheme(window,L"DarkMode_Explorer",nullptr);return window;
}
void update(HWND window,const SCMiner::JsonValue& item,const SCMiner::JsonValue& shops,bool favorite){
    if(!window)return;auto& m=models[window];if(m.item.textOr("id")!=item.textOr("id"))m.scroll=0;m.item=item;m.shops=shops;m.favorite=favorite;
    SetWindowTextW(window,wide(item.textOr("name")+" · "+shops.textOr("text")).c_str());InvalidateRect(window,nullptr,FALSE);
}
}
