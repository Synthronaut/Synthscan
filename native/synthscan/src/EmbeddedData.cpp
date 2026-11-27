#include "EmbeddedData.h"

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

namespace SCMiner {

bool embeddedResource(const std::string& name, const unsigned char** data, size_t* size) {
    const std::wstring wide(name.begin(), name.end());   // the names are plain ASCII
    HRSRC res = FindResourceW(nullptr, wide.c_str(), MAKEINTRESOURCEW(10) /*RT_RCDATA*/);
    if (!res) return false;
    HGLOBAL handle = LoadResource(nullptr, res);
    if (!handle) return false;
    *data = static_cast<const unsigned char*>(LockResource(handle));
    *size = SizeofResource(nullptr, res);
    return *data != nullptr && *size > 0;
}

}  // namespace SCMiner

#else

// The files are assembled straight into the binary. SYNTHSCAN_RES_DIR and
// SYNTHSCAN_TESTS_DIR come from CMake as absolute paths, so the assembler
// finds them whatever the build directory is; the list mirrors
// resources/synthscan.rc entry for entry, so both platforms carry the same.
#include <cstring>

#define SYNTHSCAN_BLOB(sym, file)                                            \
    __asm__(".pushsection .rodata, \"a\", @progbits\n"                    \
            ".balign 16\n"                                                \
            ".global " #sym "_start\n" #sym "_start:\n"                    \
            ".incbin \"" file "\"\n"                                       \
            ".global " #sym "_end\n" #sym "_end:\n"                        \
            ".byte 0\n"                                                    \
            ".popsection\n");                                              \
    extern "C" const unsigned char sym##_start[], sym##_end[];

SYNTHSCAN_BLOB(synthscan_blob_glyphs, SYNTHSCAN_RES_DIR "/glyphs.bin")
SYNTHSCAN_BLOB(synthscan_blob_glyphs_mfd, SYNTHSCAN_RES_DIR "/glyphs_mfd.bin")
SYNTHSCAN_BLOB(synthscan_blob_textline_model, SYNTHSCAN_RES_DIR "/textline.onnx")
SYNTHSCAN_BLOB(synthscan_blob_textline_keys, SYNTHSCAN_RES_DIR "/textline_keys.txt")
SYNTHSCAN_BLOB(synthscan_blob_selftest_prospector, SYNTHSCAN_TESTS_DIR "/scanpanel/panel_prospector_1440.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_mole, SYNTHSCAN_TESTS_DIR "/scanpanel/panel_mole_cockpit_1440.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_panel_1080, SYNTHSCAN_TESTS_DIR "/scanpanel/scan_panel_1080_region.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_turret, SYNTHSCAN_TESTS_DIR "/scanpanel/panel_turret_stileron.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_turret_volume, SYNTHSCAN_TESTS_DIR "/scanpanel/panel_turret_copper.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_golem, SYNTHSCAN_TESTS_DIR "/scanpanel/panel_golem_long_1440.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_loadout, SYNTHSCAN_TESTS_DIR "/scanpanel/loadout_prospector_1440.jpg")
SYNTHSCAN_BLOB(synthscan_blob_selftest_marker_lamp, SYNTHSCAN_TESTS_DIR "/lamp_marker_3170.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_marker_mfd, SYNTHSCAN_TESTS_DIR "/mfd_marker_15420.png")
SYNTHSCAN_BLOB(synthscan_blob_selftest_marker_canopy, SYNTHSCAN_TESTS_DIR "/canopy_marker_60000.png")
// ...and the one thing synthscan.rc carries as an ICON rather than RCDATA:
// the window's icon, which Windows loads through LoadImage and the Linux
// window asks for by this name
SYNTHSCAN_BLOB(synthscan_blob_appicon, SYNTHSCAN_RES_DIR "/icon_256.png")
SYNTHSCAN_BLOB(synthscan_blob_news_2_5, SYNTHSCAN_RES_DIR "/news_2_5.jpg")
SYNTHSCAN_BLOB(synthscan_blob_uex_powered, SYNTHSCAN_RES_DIR "/uex_powered.png")
// ...and the faces the layout was measured in, or their metric twins: the
// window is laid out in Segoe UI and sets its figures in Bahnschrift, and
// neither is on a Linux machine. Selawik is Microsoft's own open Segoe UI
// stand-in (same metrics, SIL OFL); D-DIN is the DIN face Bahnschrift is
// (Datto, SIL OFL). Registered at start by the shim - see
// synthscan_shim::registerFonts - so the 61 MeasureString layouts come out
// where they do on Windows. Licences beside them in resources/fonts.
SYNTHSCAN_BLOB(synthscan_blob_font_selawik, SYNTHSCAN_RES_DIR "/fonts/selawk.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_selawik_bold, SYNTHSCAN_RES_DIR "/fonts/selawkb.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_selawik_semibold, SYNTHSCAN_RES_DIR "/fonts/selawksb.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_selawik_light, SYNTHSCAN_RES_DIR "/fonts/selawkl.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_ddin, SYNTHSCAN_RES_DIR "/fonts/D-DIN.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_ddin_bold, SYNTHSCAN_RES_DIR "/fonts/D-DIN-Bold.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_ddin_condensed, SYNTHSCAN_RES_DIR "/fonts/D-DINCondensed.ttf")
SYNTHSCAN_BLOB(synthscan_blob_font_ddin_condensed_bold, SYNTHSCAN_RES_DIR "/fonts/D-DINCondensed-Bold.ttf")

namespace SCMiner {

bool embeddedResource(const std::string& name, const unsigned char** data, size_t* size) {
    struct Entry { const char* name; const unsigned char* start; const unsigned char* end; };
    static const Entry table[] = {
        {"GLYPHS", synthscan_blob_glyphs_start, synthscan_blob_glyphs_end},
        {"GLYPHS_MFD", synthscan_blob_glyphs_mfd_start, synthscan_blob_glyphs_mfd_end},
        {"TEXTLINE_MODEL", synthscan_blob_textline_model_start, synthscan_blob_textline_model_end},
        {"TEXTLINE_KEYS", synthscan_blob_textline_keys_start, synthscan_blob_textline_keys_end},
        {"SELFTEST_PROSPECTOR", synthscan_blob_selftest_prospector_start, synthscan_blob_selftest_prospector_end},
        {"SELFTEST_MOLE", synthscan_blob_selftest_mole_start, synthscan_blob_selftest_mole_end},
        {"SELFTEST_PANEL_1080", synthscan_blob_selftest_panel_1080_start, synthscan_blob_selftest_panel_1080_end},
        {"SELFTEST_TURRET", synthscan_blob_selftest_turret_start, synthscan_blob_selftest_turret_end},
        {"SELFTEST_TURRET_VOLUME", synthscan_blob_selftest_turret_volume_start,
         synthscan_blob_selftest_turret_volume_end},
        {"SELFTEST_GOLEM", synthscan_blob_selftest_golem_start, synthscan_blob_selftest_golem_end},
        {"SELFTEST_LOADOUT", synthscan_blob_selftest_loadout_start, synthscan_blob_selftest_loadout_end},
        {"SELFTEST_MARKER_LAMP", synthscan_blob_selftest_marker_lamp_start, synthscan_blob_selftest_marker_lamp_end},
        {"SELFTEST_MARKER_MFD", synthscan_blob_selftest_marker_mfd_start, synthscan_blob_selftest_marker_mfd_end},
        {"SELFTEST_MARKER_CANOPY", synthscan_blob_selftest_marker_canopy_start, synthscan_blob_selftest_marker_canopy_end},
        {"NEWS_2_5", synthscan_blob_news_2_5_start, synthscan_blob_news_2_5_end},
        {"UEX_POWERED", synthscan_blob_uex_powered_start, synthscan_blob_uex_powered_end},
        {"APPICON", synthscan_blob_appicon_start, synthscan_blob_appicon_end},
        {"FONT_SELAWIK", synthscan_blob_font_selawik_start, synthscan_blob_font_selawik_end},
        {"FONT_SELAWIK_BOLD", synthscan_blob_font_selawik_bold_start, synthscan_blob_font_selawik_bold_end},
        {"FONT_SELAWIK_SEMIBOLD", synthscan_blob_font_selawik_semibold_start, synthscan_blob_font_selawik_semibold_end},
        {"FONT_SELAWIK_LIGHT", synthscan_blob_font_selawik_light_start, synthscan_blob_font_selawik_light_end},
        {"FONT_DDIN", synthscan_blob_font_ddin_start, synthscan_blob_font_ddin_end},
        {"FONT_DDIN_BOLD", synthscan_blob_font_ddin_bold_start, synthscan_blob_font_ddin_bold_end},
        {"FONT_DDIN_CONDENSED", synthscan_blob_font_ddin_condensed_start, synthscan_blob_font_ddin_condensed_end},
        {"FONT_DDIN_CONDENSED_BOLD", synthscan_blob_font_ddin_condensed_bold_start, synthscan_blob_font_ddin_condensed_bold_end},
    };
    for (const Entry& e : table) {
        if (name == e.name) {
            *data = e.start;
            *size = static_cast<size_t>(e.end - e.start);
            return *size > 0;
        }
    }
    return false;
}

}  // namespace SCMiner

#endif
