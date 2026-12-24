#pragma once
namespace HudVisibility {
inline bool shouldShow(bool enabled,bool expanded,bool gameForeground,bool loading=false){return enabled&&expanded&&gameForeground&&!loading;}
inline bool sessionRailShouldShow(bool enabled,bool sessionReady,bool gameOnScreen){return enabled&&sessionReady&&gameOnScreen;}
inline bool miningOcrAllowed(bool activityMode,bool windowVisible,bool overlayMode,bool hudEnabled,bool expanded,bool rootIconic){
    if(activityMode||!windowVisible||rootIconic)return false;
    return !overlayMode||(hudEnabled&&expanded);
}
}
