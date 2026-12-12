<h1 align="center">FPV Sim → DJI Goggles 3</h1>

<p align="center">
  Stream your PC screen (an FPV drone simulator) into <b>DJI Goggles 3</b> over USB-C —
  as one big low-latency 2D display. Windows, Dark UI.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/GPU-NVIDIA%20NVENC-76B900" alt="NVIDIA NVENC">
  <img src="https://img.shields.io/badge/license-AGPL--3.0-blue" alt="AGPL-3.0">
  <img src="https://img.shields.io/badge/built%20on-Shramko%20Goggles%20Link-555" alt="Shramko Goggles Link">
</p>

<p align="center">
  <img src="docs/images/ui-dark.jpg" alt="Dark-UI control window" width="760">
</p>

> ⚠️ **Unofficial. Not affiliated with DJI. Use at your own risk.**
> To show a picture, it puts the goggles into a **temporary root / service mode** and
> installs a small on-goggles receiver. This can **void your warranty** and may conflict
> with DJI's terms. It is built to be safe — it **never** writes to `/system`, and the
> change **reverts when you power the goggles off** — but you accept the risk. Tested on
> firmware **01.00.1300 / 1400 / 1600**; other firmware may not work.

---

## 🇹🇭 นี่คืออะไร

สตรีมหน้าจอคอม (เกม/ซิมฯ FPV) เข้า **DJI Goggles 3** ผ่านสาย USB-C เป็นจอใหญ่ 2D
หน่วงต่ำ — ใช้ GPU encode (NVENC H.264) ส่งผ่าน adb เข้าตัวรับที่ติดตั้งบนแว่นชั่วคราว
วิธีติดตั้ง/ใช้งานแบบละเอียด (ไทย+อังกฤษ) อยู่ใน **[QUICKSTART.md](QUICKSTART.md)**

## What it is

A simple Dark-UI Windows app on top of the proven
**[Shramko Goggles Link](https://github.com/AndriiShramko/shramko-goggles-link)** engine.
The engine does the hard parts (screen capture, NVENC H.264, temporary USB root, the
on-goggles receiver); this app is the window and the glue — pick your monitor, FPS,
bitrate and encoder, hit **Start**, and your screen shows up inside the goggles.

Great for flying an **FPV simulator** on a big, head-mounted, low-latency screen.

## ✨ Features

- **1080p over USB-C**, 50 or 100 fps, low latency (zerolatency NVENC, CBR, short GOP)
- **Dark control UI** — monitor / resolution / FPS / bitrate / encoder + live FPS,
  encode latency and dropped-frame tiles
- **Auto display restore** — the engine switches a >1080p monitor to 1080p while
  streaming and **puts it back automatically** when you stop or close the app
  (plus `restore-display.bat` as a manual safety net)
- **One-click launch** — `start-app.bat` or a desktop shortcut
- Goggles 3 needs **no DJI software**

## 🚀 Quick start

```powershell
pip install pywebview==6.2.1
```
You also need **adb** (Android platform-tools) on your PATH or in `tools\platform-tools\`,
and **ffmpeg with NVENC** on your PATH.

1. Plug the goggles in with a **data** USB-C cable (a rear PC port, not a hub) and power them on.
2. Double-click **`start-app.bat`**.
3. Press **Start Streaming** → wait ~30 s → the picture appears in the goggles.
4. Press **Stop Streaming** when done, then power the goggles off.

Full guide, requirements and troubleshooting → **[QUICKSTART.md](QUICKSTART.md)**.

> **Prefer no setup?** A standalone build bundles Python, ffmpeg and adb into a
> single double-click app — nothing to install. See **[docs/BUILD.md](docs/BUILD.md)**.

## 🔧 How it works

```
PC screen ──► ddagrab (GPU capture) ──► NVENC H.264 ──► TCP ──► adb (USB) ──► Goggles 3
                                                                   └─► Eyepiece receiver (installed to /vendor)
```

The goggles are briefly put into service mode (temporary root) to install the receiver;
SELinux is set permissive only for the session and restored on stop / power-off.

## 📁 Layout

| Path | What |
|---|---|
| `app/` | Dark-UI app (pywebview frontend + backend adapter) |
| `app/backend/display.py` | auto-restore the monitor resolution on stop/close |
| `shramko_goggles_link.py`, `eyepiece-pc/`, `goggles-mods/` | the upstream engine |
| `start-app.bat`, `restore-display.bat` | launcher + display safety net |
| `QUICKSTART.md` | setup / usage / safety (TH + EN) |
| `README.upstream.md` | the original Shramko Goggles Link README |

## 📜 Credits & License

Licensed under **AGPL-3.0** — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
Built on **Shramko Goggles Link** by **Andrii Shramko**:
<https://github.com/AndriiShramko/shramko-goggles-link>.

If you share or modify this project it must stay **open-source under AGPL-3.0** and keep
this credit. This is a community add-on, not an official release of either DJI or the
upstream project.
