# One installer, two options: Complete or No-OCR

New users download **SynthScan-Setup-Windows-x64.exe** and choose between two simple setup cards:

1. **Complete SynthScan (Recommended)** — Installs everything in SynthScan, including local Live Mining Recognition (`OCR`).
2. **Everything Without OCR (Screen-Free)** — Installs everything in SynthScan *except* Live Mining OCR, Windows Graphics Capture / desktop duplication providers, OCR models, and OCR capture packages.

Standard (`standard`) and Complete (`full`) are the two internal native build identities enforced by [app_edition.py](../app_edition.py). In Standard / No-OCR mode, all non-OCR features—Server HUD, Citizens, SynthStrings & Reputation, Blueprints, Crafting, Missions & Wallet, Hangars, Mining Planner & Diary, Piracy, Daylight, Automatic Acceptance helper, and Patch Preparation—remain included and functional with zero OCR or capture files present.

Existing installations upgrade smoothly without touching saved records in `AppData`. Both options keep the same verified signed release verification flow (`tools/build_native_app.py`, `tools/package_modules.py`, and `tools/build_modular_installer.py`), while keeping all non-OCR runtime code cleanly unified in `core`.
