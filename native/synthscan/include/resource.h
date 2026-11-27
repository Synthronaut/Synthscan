#pragma once
// Resource ids - shared by the .rc script and the window code
#define IDI_APPICON 101

// The version, in one place. The .rc needs four bare numbers for
// FILEVERSION and a string for the properties dialog; both are built from
// the four below, so a release is one edit and Windows cannot end up
// showing a different number than the app does. The fourth marks a
// package that replaces one of the same patch number, and is shown
// wherever it is not 0.
#define SYNTHSCAN_VERSION_MAJOR 0
#define SYNTHSCAN_VERSION_MINOR 1
#define SYNTHSCAN_VERSION_PATCH 0
#define SYNTHSCAN_VERSION_BUILD 11

#define SYNTHSCAN_STR2(x) #x
#define SYNTHSCAN_STR(x) SYNTHSCAN_STR2(x)
#if SYNTHSCAN_VERSION_BUILD > 0
#define SYNTHSCAN_VERSION SYNTHSCAN_STR(SYNTHSCAN_VERSION_MAJOR) "." SYNTHSCAN_STR(SYNTHSCAN_VERSION_MINOR) \
                        "." SYNTHSCAN_STR(SYNTHSCAN_VERSION_PATCH) "." SYNTHSCAN_STR(SYNTHSCAN_VERSION_BUILD)
#define SYNTHSCAN_VERSION_FULL SYNTHSCAN_VERSION
#else
#define SYNTHSCAN_VERSION SYNTHSCAN_STR(SYNTHSCAN_VERSION_MAJOR) "." SYNTHSCAN_STR(SYNTHSCAN_VERSION_MINOR) \
                        "." SYNTHSCAN_STR(SYNTHSCAN_VERSION_PATCH)
#define SYNTHSCAN_VERSION_FULL SYNTHSCAN_VERSION ".0"
#endif
#define SYNTHSCAN_VERSION_W2(x) L##x
#define SYNTHSCAN_VERSION_W1(x) SYNTHSCAN_VERSION_W2(x)
#define SYNTHSCAN_VERSION_W SYNTHSCAN_VERSION_W1(SYNTHSCAN_VERSION)

// The commit the build was made from, set by CMake from git: the full SHA,
// and the short one the ? window shows. "-dirty" when tracked files differed
// from that commit; "unknown" outside a git checkout.
#ifndef SYNTHSCAN_GIT_SHA
#define SYNTHSCAN_GIT_SHA "unknown"
#endif
#ifndef SYNTHSCAN_GIT_SHORT
#define SYNTHSCAN_GIT_SHORT "unknown"
#endif
#define SYNTHSCAN_GIT_SHORT_W SYNTHSCAN_VERSION_W1(SYNTHSCAN_GIT_SHORT)

// Where the app looks for a newer version: a text file of key=value
// lines (see Updater.h). Set by the build for official releases only
// (cmake -DSYNTHSCAN_UPDATE_URL=https://...); a build without it never looks,
// so a changed build is not replaced by the official one. updateurl= in
// region_config.txt overrides it.
#ifndef SYNTHSCAN_UPDATE_URL
#define SYNTHSCAN_UPDATE_URL ""
#endif
