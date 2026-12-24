# Maintenance audit — December 2026

## Consolidation

- Merged the 5.0 mining audit and the conservative post-patch data capability audit into the release line.
- The blueprint patch-alert branch contains the same change already present in the release line; it did not need a second merge.
- The automation branch is already represented in the release line, including the fixed launcher choice, stable active-contract panel, removed background-engine card, and removed party-member count.
- Kept the older gameplay-telemetry branch out of the release. It conflicts with current telemetry code and restores the retired DisplayInfo capture path.

## Capability and alert behavior

- Reputation remains unavailable where the current game data cannot verify it. Rank alerts are emitted only for fresh measured transitions, and the first observed snapshot seeds a quiet baseline.
- Blueprint acquisition alerts follow new ownership transitions and include recipe materials when known; unverified recipes are labeled.
- The HUD alert system document lists which event sources are connected and which are not.
- The 5.0 mining audit updates the Golem's fixed Pitman laser and related refinery descriptions and data.

## Dependency review

- `npm audit --audit-level=moderate` reports no UI dependency vulnerabilities.
- `requirements-release.lock` pins Pillow 13.0.0, the newest version currently available from the configured Python package index.
- CVE-2026-137940 affects Pillow versions before 13.1.0 in the ImageMath integer divide/modulo path. Pillow 13.1.0 was not available from the package index during this audit. SynthScan uses Pillow image, drawing, and capture APIs; a source scan found no `ImageMath` use. The advisory is therefore recorded as unresolved upstream, not as a clean Python audit.
- Recheck the package index and update the release lock to Pillow 13.1.0 or later when it is available, then rerun the release gates.

## Verification

- UI production build and UI checks passed.
- Native release build and `SynthScan.exe --selftest` passed.
- Python suite passed: 1,090 tests, 35 skipped.
- Generated bundle remains above Vite's 500 kB advisory threshold; this does not fail the build.

## Player-reported responsiveness and SynthStrings status

- Hidden views now skip snapshot-driven DOM rebuilds; the active page is the only feature view refreshed by each one-second native snapshot.
- The Day/Night forecast no longer regenerates its chart every second. Saved preferences no longer overwrite an in-progress destination choice, and destination search is positioned against the viewport so parent scrolling does not clip it.
- The Home SynthStrings action opens the SynthStrings section inside Settings. Its check request waits for Star Citizen to close before changing the game text file.
- Removed the obsolete reputation-numbers-ready tray notice, which implied unsupported reputation data and asked for a restart for data SynthScan no longer prepares.
- Restart guidance now reports the time the text changed during the current Star Citizen process. A persisted process ID is ignored if Windows reports that the current process started after the saved change, preventing PID reuse from producing a false warning.
- Current local status at review: Star Citizen 5.0 LIVE, text adapted at 12:35 while the game process that began at 11:59 was still running. The status reflects a real file change during that process; it does not claim that new mission or reputation strings were found.
