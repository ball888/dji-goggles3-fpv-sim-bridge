# FPV Sim → DJI Goggles 3 — Dark UI app

Our control app (Dark UI) on top of the proven **Shramko Goggles Link** engine
(AGPL-3.0, repo root). The engine does capture + NVENC H.264 + USB root + the
on-goggles Eyepiece receiver; this app is the window and the glue.

```
app/frontend/   Dark UI (vanilla HTML/CSS/JS, pywebview)
app/backend/    engine adapter: drives `shramko_goggles_link.py --cli` as a
                subprocess, parses stdout → structured events, maps settings → flags
app/main.py     pywebview host wiring the two
app/CONTRACT.md the frontend/backend interface (source of truth)
```

## Run

```powershell
pip install pywebview==6.2.1
python "app\main.py"
```

(adb is bundled at `tools\platform-tools\adb.exe`; the app points `SHRAMKO_ADB` at it.
ffmpeg with NVENC must be on PATH.)

## Preview the UI without the backend (mock)

Open `app\frontend\index.html` in any browser (or serve the folder): with no
pywebview present, `mock.js` fakes the API and drives a scripted demo.

## Test

```powershell
python -m pytest app\backend\tests -q
```

## Notes

- **Resolution is locked to 1920×1080** — the Goggles 3 panel is fixed, no scaler.
- **Bitrate** has no launcher CLI flag on the Goggles 3 path; the adapter writes
  `options.mbit` into `%APPDATA%\ShramkoGogglesLink\settings.json` before launch
  (best effort, cap 60 Mbit/s). See the CONTRACT-NOTE in `backend/settings_map.py`.
- **Stop** sends a graceful console Ctrl+Break so the engine runs its clean_stop
  (SELinux → enforcing, /vendor → read-only) before exit, then escalates if needed.
