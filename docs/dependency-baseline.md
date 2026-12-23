# Dependency baseline

Reviewed 2026-12-23 against current package indexes and vendor release notes.
Runtime Python targets CPython 3.14 on Windows x64. CI and release builds use
Node.js 24.

## Updated

- Vite 8.4.5 and TypeScript 7.1.2, exact-pinned with an npm lockfile.
- Runtime Python packages in `requirements-release.lock` and
  `requirements-standard.lock`, refreshed with hashes from the corresponding
  `.in` root files. These are the newest compatible releases resolved for
  CPython 3.14 at review time, except where noted below.
- GitHub Actions checkout, setup-python, setup-node, artifact upload/download,
  and provenance actions are pinned to verified release commit SHAs. Node CI
  moved to 24.

## Compatibility limits and advisory status

- `rapidocr-onnxruntime` remains at 1.2.3: PyPI's newer 1.4.4 release declares
  Python `<3.13`, so it cannot run in the app's Python 3.14 runtime.
- PyPI's newest Pillow is 13.0.0. `pip-audit` reports CVE-2026-137940 with no
  fixed release listed as of this review. The issue is in Pillow `ImageMath`
  integer divide/modulo handling for crafted TIFF data. SynthScan imports Pillow
  for ordinary image decoding, resizing, and drawing; no project code uses
  `ImageMath`. Keep the patched set of available Pillow fixes and re-check this
  advisory when Pillow publishes a fix.
- `npm audit` reports zero known vulnerabilities for the UI toolchain.

## Verification

- `npm run build`, `npm test`, and `npm audit --audit-level=low` pass.
- Updated hash-pinned Python dependencies install successfully.
- Native build and `SynthScan.exe --selftest` pass with the refreshed stack.
- `python -B -m unittest discover -s tests -q`: 1060 tests pass, 35 skipped.
- Python audit reports no known issue in Standard. Full reports only the
  unfixed Pillow advisory above.

Refresh the dependency audit regularly; a version number being newest today
does not guarantee it remains newest or vulnerability-free later.
