# App Contract — FPV Sim → DJI Goggles 3 Bridge (our Dark UI)

Single source of truth shared by the **frontend** and **backend** agents. Build strictly to this.
If something here is impossible, do NOT silently diverge — leave a `CONTRACT-NOTE:` comment and implement the closest thing.

## Architecture (decided)

```
app/frontend/   our Dark UI  (HTML/CSS/JS, pywebview)  -- Agent FRONTEND
app/backend/    engine adapter: drives the proven CLI  -- Agent BACKEND
app/main.py     pywebview host wiring the two          -- integrator (do NOT write)
```

The backend does NOT re-implement capture/encode/USB/root. It drives the already-working upstream
launcher **`shramko_goggles_link.py --cli ...`** (repo root, one level above `app/`) as a **subprocess**,
parses its stdout into structured events, and maps our settings to its CLI flags.
Upstream is AGPL-3.0; our app is part of the same AGPL work.

## The settings object (JSON) — the only thing start() takes

```json
{
  "monitor": 0,
  "width": 1920,
  "height": 1080,
  "fps": 60,
  "bitrate_mbps": 20,
  "codec": "h264",
  "encoder": "nvenc",
  "bframes": 0,
  "keyframe_interval_s": 1,
  "frame_queue": 2,
  "low_latency": true
}
```
Defaults above = the spec's initial test values. All fields are adjustable from the UI.
`encoder` ids: `"nvenc" | "amf" | "qsv" | "software"`.

## Python API exposed to JS (pywebview `window.pywebview.api.*`)

Every method returns a JSON-serialisable value (a Promise in JS). Never throw across the bridge;
on failure return `{ "ok": false, "error": "<human text>" }`.

- `api.get_init()` →
  ```json
  { "ok": true,
    "version": "1.6.9",
    "defaults": { ...the settings object above... },
    "encoders": [ { "id": "nvenc", "label": "NVIDIA NVENC", "available": true }, ... ],
    "monitors": [ { "index": 0, "name": "...", "width": 2560, "height": 1440, "hz": 180, "gpu": "...", "primary": true }, ... ] }
  ```
- `api.selfcheck()` →
  ```json
  { "ok": true, "ffmpeg": true, "adb": true, "receiver": true,
    "goggles_connected": false, "goggles_name": null, "lines": ["PASS ...", "INFO ..."] }
  ```
- `api.refresh_devices()` → `{ "ok": true, "monitors": [...], "goggles_connected": bool, "goggles_name": str|null }`
- `api.start(settings)` → `{ "ok": true }` or `{ "ok": false, "error": str }`. Refuse a second start while one runs: `{ "ok": false, "error": "busy" }`.
- `api.stop()` → `{ "ok": true }` (idempotent; safe when idle).

## Events: Python → JS

The host (main.py) will provide a JS global the frontend must define:
```js
window.app = window.app || {};
window.app.emit = function(name, payload) { /* frontend routes to its handlers */ };
```
Backend hands main.py a callback; main.py calls `window.evaluate_js` to invoke `window.app.emit(name, payloadJson)`.
Frontend must implement `window.app.emit(name, payload)` and update the UI. Event names + payloads:

- `connection` `{ "state": "disconnected"|"detecting"|"connected", "goggles": str|null }`
- `status` `{ "state": "idle"|"starting"|"installing"|"waiting"|"streaming"|"stopping"|"error", "step": str|null, "text": str }`
- `stats` `{ "send_fps": num, "shown_fps": num, "bitrate_mbps": num, "keys": int, "dropped": int, "late_dropped": int, "decode_us": int, "lat_p50_ms": num, "lat_p95_ms": num, "rx_fps": num|null }`
- `log` `{ "level": "info"|"warn"|"error", "line": str, "ts": epoch_ms }`
- `ended` `{ "clean": bool, "text": str }`

## Spec §5 — the UI must contain ALL of these

Controls: **Connect Goggles**, **Disconnect**, **Start Streaming**, **Stop Streaming**;
selectors for **Monitor**, **Resolution**, **FPS**, **Bitrate**, **Encoder Selection**;
(also expose B-Frames, Keyframe interval, Frame Queue, Low-Latency toggle — spec §6).
Status readouts: **Connection Status**, **Streaming FPS**, **Encoding Latency**, **Dropped Frames**, and an **Error Log** panel.
Design: simple **Dark UI**. Keep it one window, no scrolling needed at 1100×720.

## Backend: CLI flag mapping (investigate + document in code)

Known flags (from `shramko_goggles_link.py --help`): `--cli --once --encoder=<ffmpeg_name> --fps=<n>
--monitor <n> --keyframe-interval=<s> --vbv-ms=<ms> --no-update-check --no-match-display`.
encoder id→ffmpeg name: nvenc→`h264_nvenc`, amf→`h264_amf`, qsv→`h264_qsv`, software→`libx264`.
**Bitrate for Goggles 3 is auto-tuned** (no direct Mbit flag; `--bridge-bitrate-mbps` is Goggles-2 only).
Investigate `eyepiece-pc/settings.py` + `eyepiece-pc/autotune.py`: find how to force/cap the Mbit for the
Goggles 3 path (settings.json block, or env var). If truly not forceable, expose bitrate as best-effort
and emit a `log` warn once. Leave a `CONTRACT-NOTE:` explaining what you found.
Always pass `--no-update-check`. Point `SHRAMKO_ADB` env at `tools/platform-tools/adb.exe` (repo root).

## Backend: stdout lines to parse (real samples)

Stats line (one per ~second):
```
send  41.6 fps avg |  13.0 Mbit/s | keys 23 | late-dropped 0 | shown 1244 dropped 0 decode 3366us | send->push p95 10 ms (+ up to ~30 ms panel, not measured) | send 45.0 fps | lat p50 3.3 p95 4.7 ms | shown 45.3 fps | paused False | health unknown
```
Goggles rx line: `[goggles] rx 44.9 fps, 14.19 Mbit/s, dropped 0, pose samples 3008`
Status/milestone lines → map to `status`/`connection`:
`Service mode is on.` / `Installing the receiver...` → installing;
`Receiver is running. Starting the picture...` → starting;
`Streaming with NVIDIA (ddagrab), 100 frames per second.` → streaming (capture+encoder+fps);
`READY: the goggles are showing your screen` → streaming/ready;
`[goggles] client connected` / `Goggles on USB: adb Goggles3` → connection connected;
`Waiting for the goggles` → connection detecting/status waiting.
Any line containing `error`/`Error`/`Problem:`/`refused`/`Permission denied` → `log` level error (and if fatal, `status` error).
Parse defensively: fields may be missing or reorder slightly across versions; regex per field, never positional split.

Reconnect: upstream with `--once` stops after the picture ends; WITHOUT `--once` it waits and brings the
picture back by itself. Our Start uses the auto-reconnect behaviour (omit `--once`) UNLESS a future setting says otherwise.

## Tests the backend MUST ship (pytest, under app/backend/tests/)

- Parse every sample run in `../../tests/data/feedback/*.txt` (repo root `tests/data/feedback/`): assert the
  parser yields ≥1 `streaming` status and ≥1 `stats` with sane numeric fields, and never raises.
- A fake process (feed canned stdout lines) → assert the exact event sequence and parsed values for the stats line above
  (send_fps 45.0, bitrate 13.0, keys 23, dropped 0, late_dropped 0, decode_us 3366, lat_p50 3.3, lat_p95 4.7).
- settings→argv mapping: assert each field lands on the right flag; unknown encoder rejected.
- stop() when idle is a no-op returning ok.
Run with: `python -m pytest app/backend/tests -q` from repo root.
```
