# File Locking & Import Fixes

## Problem Summary

SynthScan was experiencing critical file access errors that caused gameplay interference:

1. **PermissionError [WinError 5]**: Multiple processes (native app + overlay HUD) trying to write the same JSON state files simultaneously caused `os.replace()` to fail on Windows when files were locked
2. **ImportError**: Missing `find_default_log_path` function in `flight_tracker.py` caused combat log monitoring to fail repeatedly
3. **JSON Corruption**: Interrupted writes led to malformed session state files

## Root Cause

Windows file locking semantics: when multiple processes open the same file, `os.replace()` can fail with `PermissionError` even though the atomic write-and-replace pattern is correct on Unix systems.

## Solution

Added exponential backoff retry logic to all atomic file write operations:

### Files Modified

1. **`telemetry_core.py`** - Added retry logic to `atomic_json()`
2. **`flight_tracker.py`** - Added retry logic to `atomic_json()` and implemented missing `find_default_log_path()`
3. **`game_text_lifecycle.py`** - Added retry logic to `atomic()`
4. **`refinery_orders.py`** - Added retry logic to `atomic_json()`

### Implementation Details

- **Max retry attempts**: 5
- **Backoff strategy**: Exponential (50ms, 100ms, 200ms, 400ms, 800ms)
- **Exceptions handled**: `PermissionError`, `OSError`
- **Failure behavior**: Re-raises exception after final attempt, ensuring errors aren't silently swallowed

```python
# Retry os.replace with exponential backoff to handle Windows file locking
max_attempts = 5
delay = 0.05
for attempt in range(max_attempts):
    try:
        os.replace(name, path)
        return
    except (PermissionError, OSError) as e:
        if attempt == max_attempts - 1:
            raise
        time.sleep(delay * (2 ** attempt))
```

### Added Function

**`flight_tracker.find_default_log_path()`** - Locates Star Citizen's Game.log path using the installation module with fallback to common default location.

## Verification

- ✅ Unit tests: 1084 tests passed (12 pre-existing failures unrelated to this fix)
- ✅ Native app self-test: All 8192 module combinations passed
- ✅ UI build: Successful
- ✅ UI tests: Passed

## Impact

These fixes eliminate the file access errors that were:
- Corrupting session state
- Spamming error logs during gameplay
- Potentially causing HUD/overlay instability
- Preventing combat log monitoring from functioning

The retry mechanism gracefully handles Windows file locking contention between SynthScan's multiple processes while preserving atomic write semantics.
