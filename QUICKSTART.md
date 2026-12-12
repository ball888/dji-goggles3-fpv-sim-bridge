# QUICKSTART — FPV Sim → DJI Goggles 3

Stream your PC screen (FPV simulator) into **DJI Goggles 3** over USB-C, as one big
2D screen, low latency. A Dark-UI app on top of the open-source
[Shramko Goggles Link](https://github.com/AndriiShramko/shramko-goggles-link) engine.

> ⚠️ **Unofficial. Not affiliated with DJI. Use at your own risk.** It puts the
> goggles into a **temporary root / service mode** to install a receiver. This can
> void your warranty and may conflict with DJI's terms. It is designed to be safe
> (never touches `/system`, reverts on power-off), but **you accept the risk.**
> Tested on firmware **01.00.1300 / 1400 / 1600** — other firmware may not work.

---

## 🇹🇭 ภาษาไทย

### สิ่งที่ต้องมี
- **Windows 10/11 64-bit**
- การ์ดจอ **NVIDIA (มี NVENC)** — AMD/Intel ยังไม่ได้ตรวจสอบ
- **DJI Goggles 3** (Goggles 3 ไม่ต้องลงซอฟต์แวร์ DJI)
- **สาย USB-C ที่มีสายข้อมูล** (ไม่ใช่สายชาร์จอย่างเดียว) — เสียบ **พอร์ตท้ายเครื่อง** ไม่ใช่ hub/ช่องหน้า
- **Python 3** และ **ffmpeg ที่มี NVENC** อยู่ใน PATH

### ติดตั้ง
```powershell
pip install pywebview==6.2.1
```
ต้องมี **adb** (Android platform-tools) — วางไว้ที่ `tools\platform-tools\adb.exe`
หรือให้อยู่ใน PATH (ดาวน์โหลด platform-tools จาก Google)

### เปิดใช้งาน
1. เสียบแว่น (สายข้อมูล → พอร์ตท้ายเครื่อง) แล้ว **เปิดแว่นให้จอติด**
2. ดับเบิลคลิก **`start-app.bat`** (หรือ shortcut บนเดสก์ท็อป)
3. กด **Start Streaming** → รอ ~30 วิ (เข้า service mode + ติดตั้ง receiver) → ภาพขึ้นแว่น
4. เลิกใช้: กด **Stop Streaming** → ปิดแอป → **ปิดแว่น** (service mode หายเมื่อปิดเครื่อง กลับเป็น DJI ปกติ)

### เจอปัญหาบ่อย ๆ
| อาการ | แก้ |
|---|---|
| แว่นไม่ขึ้น / `adb offline` / "no DJI device" | **รีสตาร์ตคอม** (ล้าง USB stack) + เสียบพอร์ตท้ายเครื่อง + เปิดแว่นให้จอติด |
| ภาพนุ่ม/ไม่คม | ตั้งเกมเป็น **1920×1080** ให้ตรง panel |
| เฟรมตก/กระตุกตอนเกมหนัก | ลด **Quality preset** ในเกม (GPU ต้อง render เกม + encode พร้อมกัน) |
| จอคอมค้างที่ 1080p หลังปิด | เวอร์ชันนี้คืนจอเอง; ถ้ายังค้าง ดับเบิลคลิก **`restore-display.bat`** |

---

## 🇬🇧 English

### Requirements
- **Windows 10/11 64-bit**
- **NVIDIA GPU (with NVENC)** — AMD/Intel not verified
- **DJI Goggles 3** (Goggles 3 needs no DJI software)
- A **USB-C cable with data lines** (not charge-only) → use a **rear motherboard port**, not a hub / front panel
- **Python 3** and **ffmpeg with NVENC** on PATH

### Install
```powershell
pip install pywebview==6.2.1
```
You also need **adb** (Android platform-tools): put `adb.exe` in
`tools\platform-tools\` or on your PATH (download platform-tools from Google).

### Run
1. Plug in the goggles (data cable → rear port) and **power them on (screen lit)**.
2. Double-click **`start-app.bat`** (or the desktop shortcut).
3. Press **Start Streaming** → wait ~30 s (service mode + receiver install) → picture appears in the goggles.
4. When done: **Stop Streaming** → close the app → **power off the goggles** (service mode is temporary; they return to normal DJI on power-off).

### Common issues
| Symptom | Fix |
|---|---|
| Goggles not seen / `adb offline` / "no DJI device" | **Reboot the PC** (resets the USB stack) + use a rear port + make sure the goggles' screen is on |
| Picture looks soft | Set the game to **1920×1080** to match the panel |
| Frame drops / stutter in heavy scenes | Lower the game's **Quality preset** (the GPU renders the game *and* encodes at once) |
| Monitor stuck at 1080p after closing | This version restores it automatically; if it ever sticks, double-click **`restore-display.bat`** |

---

## License & credit
AGPL-3.0 (see [LICENSE](LICENSE), [NOTICE](NOTICE)). Built on
**Shramko Goggles Link** by Andrii Shramko —
<https://github.com/AndriiShramko/shramko-goggles-link>. If you share or modify
this, it must stay open-source under AGPL-3.0 and keep this credit.
