"""Engine adapter: the ``Api`` facade (for pywebview) + ``EngineController``.

``EngineController`` spawns ``python shramko_goggles_link.py <argv>`` with
``SHRAMKO_ADB`` pointed at the bundled adb, reads its stdout on a daemon thread,
routes every line through :mod:`app.backend.parse`, and calls an injected
``emit(name, payload)`` callback with structured events.

``Api`` exposes exactly the CONTRACT methods and never throws across the bridge:
on failure every method returns ``{"ok": False, "error": "<human text>"}``.

Only ``parse`` and ``settings_map`` are import-safe; this module touches the
subprocess / filesystem only when its methods are *called*, never at import.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from . import display as _display
from . import parse as _parse
from . import settings_map as _smap

__all__ = ["Api", "EngineController", "VERSION"]

VERSION = "1.6.9"  # our adapter/app version (CONTRACT get_init example).

# repo root = two levels above app/backend/engine.py
_REPO_ROOT = Path(__file__).resolve().parents[2]
_LAUNCHER = _REPO_ROOT / "shramko_goggles_link.py"
_ADB = _REPO_ROOT / "tools" / "platform-tools" / "adb.exe"

# Frozen (PyInstaller) build: this same exe runs the engine when given arguments
# (see packaging/app_entry.py). The launcher is bundled, not a .py on disk, and
# finds ffmpeg / adb / goggles-mods via orchestrator/_paths.py by itself.
_FROZEN = bool(getattr(sys, "frozen", False))


def _engine_cmd(argv: list) -> list:
    """Command to run the engine with ``argv``.

    Frozen: re-enter our own exe, which dispatches to the launcher's run().
    Dev tree: python + the launcher script.
    """
    if _FROZEN:
        return [sys.executable] + list(argv)
    return [_python_exe(), str(_LAUNCHER)] + list(argv)


def _engine_cwd(launcher: Path) -> str:
    """A working directory that exists in both modes."""
    if _FROZEN:
        return str(Path(sys.executable).resolve().parent)
    return str(launcher.parent)


def _engine_ready(launcher: Path) -> bool:
    """Frozen: the engine is bundled, so always ready. Dev: the script must exist."""
    return True if _FROZEN else launcher.exists()

# how long to wait for a short report subprocess (--list-monitors / --selfcheck)
_REPORT_TIMEOUT_S = 30
# how long to wait for a graceful stop before killing.
_STOP_GRACE_S = 5


def _python_exe() -> str:
    return sys.executable or "python"


def _child_env() -> dict:
    env = dict(os.environ)
    if _ADB.exists():
        env["SHRAMKO_ADB"] = str(_ADB)
    return env


def _no_window_flags() -> int:
    """Flags for short report subprocesses (no graceful-stop needed)."""
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _stream_flags() -> int:
    """Flags for the long-lived streaming launcher.

    On Windows add CREATE_NEW_PROCESS_GROUP so we can deliver CTRL_BREAK_EVENT
    to the child alone (and never to ourselves) for a *graceful* stop: that is
    what lets the launcher run its console Ctrl+C handler / clean_stop (restore
    SELinux to enforcing, /vendor read-only, dead-man stop to the goggles)
    instead of being hard-killed and leaving the goggles to their watchdog.
    """
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    return 0


# --- monitor-list parsing (autotune.monitor_lines text format) --------------
# "0  2560x1440  180 Hz  NVIDIA GeForce RTX 4070  \\.\DISPLAY1  primary"
_RE_WxH = re.compile(r"^(\d+)x(\d+)$")
_RE_HZ = re.compile(r"^(\d+)\s*Hz$", re.I)


def parse_monitor_lines(text: str) -> list:
    """Parse ``--list-monitors`` stdout into a list of monitor dicts.

    Each dict: ``{index, name, width, height, hz, gpu, primary}``.  Tolerant of
    missing fields and extra hint/indent lines; never raises.
    """
    monitors = []
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line or not line[:1].isdigit():
            continue  # skip hints (indented), notes and headers.
        toks = re.split(r"\s{2,}", line.strip())
        if len(toks) < 2:
            continue
        try:
            index = int(toks[0])
        except ValueError:
            continue
        width = height = hz = None
        gpu = name = None
        primary = False
        rest = toks[1:]
        # locate WxH and Hz tokens by shape; whatever follows Hz is gpu then name.
        hz_pos = None
        for i, t in enumerate(rest):
            m = _RE_WxH.match(t)
            if m and width is None:
                width, height = int(m.group(1)), int(m.group(2))
                continue
            mh = _RE_HZ.match(t)
            if mh and hz is None:
                hz = int(mh.group(1))
                hz_pos = i
                continue
            if t.lower() == "primary":
                primary = True
        if hz_pos is not None:
            tail = [t for t in rest[hz_pos + 1:] if t.lower() != "primary"]
            if tail:
                gpu = tail[0]
            if len(tail) > 1:
                name = " ".join(tail[1:])
        monitors.append(
            {
                "index": index,
                "name": name or ("Monitor %d" % index),
                "width": width,
                "height": height,
                "hz": hz,
                "gpu": gpu,
                "primary": primary,
            }
        )
    return monitors


def _encoder_availability(ffmpeg_encoders_text: str) -> list:
    """Map our encoder ids to availability, given ``ffmpeg -encoders`` output."""
    text = ffmpeg_encoders_text or ""
    labels = {
        "nvenc": "NVIDIA NVENC",
        "amf": "AMD AMF",
        "qsv": "Intel QuickSync",
        "software": "Software (libx264)",
    }
    out = []
    for eid, ffname in _smap.ENCODER_FFMPEG.items():
        out.append(
            {
                "id": eid,
                "label": labels.get(eid, eid),
                "available": ffname in text,
            }
        )
    return out


class EngineController:
    """Spawns and supervises the upstream launcher as a subprocess.

    Single-session: a second :meth:`start` while one runs returns ``busy``.
    """

    def __init__(self, emit: Optional[Callable[[str, dict], None]] = None,
                 launcher: Optional[Path] = None):
        self._emit_cb = emit or (lambda name, payload: None)
        self._launcher = Path(launcher) if launcher else _LAUNCHER
        self._proc: Optional[subprocess.Popen] = None
        self._reader: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._bitrate_warned = False
        self._stopping = False  # set while a user-requested stop is in flight.

    # -- emit helpers --------------------------------------------------------
    def _emit(self, name: str, payload: dict) -> None:
        try:
            self._emit_cb(name, payload)
        except Exception:  # noqa: BLE001 - a bad callback must never crash us.
            pass

    def _log(self, level: str, line: str) -> None:
        self._emit("log", {"level": level, "line": line, "ts": int(time.time() * 1000)})

    # -- state ---------------------------------------------------------------
    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    # -- lifecycle -----------------------------------------------------------
    def start(self, settings: Optional[dict]) -> dict:
        with self._lock:
            if self.is_running():
                return {"ok": False, "error": "busy"}
            try:
                argv = _smap.settings_to_argv(settings)
            except _smap.UnknownEncoder as e:
                return {"ok": False, "error": str(e)}
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": "bad settings: %s" % e}

            if not _engine_ready(self._launcher):
                return {"ok": False, "error": "launcher not found: %s" % self._launcher}

            # best-effort bitrate via settings.json (no CLI flag exists).
            self._apply_bitrate(settings)

            self._stopping = False
            cmd = _engine_cmd(argv)
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    cwd=_engine_cwd(self._launcher),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    env=_child_env(),
                    text=True,
                    bufsize=1,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=_stream_flags(),
                )
            except Exception as e:  # noqa: BLE001
                self._proc = None
                return {"ok": False, "error": "could not start launcher: %s" % e}

            self._emit("status", {"state": "starting", "step": "spawn", "text": "Starting the launcher..."})
            self._reader = threading.Thread(target=self._pump, args=(self._proc,), daemon=True)
            self._reader.start()
            return {"ok": True}

    def stop(self) -> dict:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None:
                return {"ok": True}  # idle / already gone -> no-op.
            self._stopping = True
            self._emit("status", {"state": "stopping", "step": None, "text": "Stopping..."})
            # Graceful first: let the launcher run its clean_stop (SELinux back to
            # enforcing, /vendor read-only, dead-man stop to the goggles).  On
            # Windows that is a console Ctrl+Break to the child's own process
            # group; on POSIX a SIGINT.  Escalation happens below if it ignores us.
            self._signal_graceful(proc)
        # wait for the graceful stop outside the lock; escalate if it overruns.
        try:
            proc.wait(timeout=_STOP_GRACE_S)
        except Exception:  # noqa: BLE001 - timeout or other: escalate.
            try:
                proc.terminate()
                proc.wait(timeout=_STOP_GRACE_S)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        # The launcher switches a >1080p monitor to 1920x1080 while streaming and
        # does not always switch it back when stopped/killed.  Do it ourselves,
        # synchronously, so the monitor is restored before the window closes (the
        # _pump reader thread is a daemon and may be cut off on process exit).
        self._restore_display()
        return {"ok": True}

    def _restore_display(self) -> None:
        """Put the PC monitor back to its normal resolution after streaming.

        Best effort and idempotent (no-op when already at the default, or on a
        non-Windows host).  Only logs when the OS call reports a failure.
        """
        try:
            if not _display.restore_default_display():
                self._log("warn", "could not restore the monitor resolution automatically "
                                   "(run restore-display.bat, or set it in Display settings)")
        except Exception:  # noqa: BLE001 - never let display restore crash a stop.
            pass

    @staticmethod
    def _signal_graceful(proc: subprocess.Popen) -> None:
        """Ask the child to shut down cleanly (not a hard kill). Best effort."""
        try:
            if os.name == "nt":
                # Requires the child to have been started in its own process
                # group (CREATE_NEW_PROCESS_GROUP); reaches only the child.
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                proc.send_signal(signal.SIGINT)
        except Exception:  # noqa: BLE001 - fall back to terminate/kill in stop().
            try:
                proc.terminate()
            except Exception:  # noqa: BLE001
                pass

    # -- stdout pump ---------------------------------------------------------
    def _pump(self, proc: subprocess.Popen) -> None:
        try:
            if proc.stdout is not None:
                for raw in proc.stdout:
                    self._handle_line(raw.rstrip("\r\n"))
        except Exception as e:  # noqa: BLE001 - reader thread must never escape.
            self._log("error", "reader stopped: %s" % e)
        finally:
            code = None
            try:
                code = proc.wait()
            except Exception:  # noqa: BLE001
                pass
            with self._lock:
                stopping = self._stopping
                if self._proc is proc:
                    self._proc = None
            # The streaming process has ended by any path (user stop, self-exit,
            # crash, window close): make sure the monitor is back to normal even
            # if the launcher did not restore it.  Idempotent.
            self._restore_display()
            # A user-requested stop is clean even if the exit code is non-zero
            # (a signalled process rarely exits 0 on Windows).
            clean = (code == 0) or stopping
            self._emit(
                "ended",
                {"clean": clean, "text": "Stopped." if clean else ("Launcher exited with code %s" % code)},
            )

    def _handle_line(self, line: str) -> None:
        if not line:
            return
        stats = _parse.parse_stats_line(line)
        if stats is not None:
            self._emit("stats", stats)
            return
        event = _parse.classify_line(line)
        if event is not None:
            self._emit(event["event"], event["payload"])
            # fatal problems also raise the status to error.
            if event["event"] == "log" and event["payload"].get("level") == "error":
                self._emit("status", {"state": "error", "step": None, "text": line})
            return
        # unclassified lines: keep them in the log at info level.
        self._log("info", line)

    # -- bitrate (settings.json, best effort) --------------------------------
    def _apply_bitrate(self, settings: Optional[dict]) -> None:
        plan = _smap.bitrate_plan(settings)
        mbit = plan.get("mbit")
        if mbit is None:
            return
        if not self._bitrate_warned:
            self._bitrate_warned = True
            self._log(
                "warn",
                "bitrate %g Mbit/s is a target applied via settings.json "
                "(the Goggles 3 path auto-tunes; there is no --bitrate flag, cap 60)." % mbit,
            )
        try:
            self._write_settings_mbit(float(mbit))
        except Exception as e:  # noqa: BLE001 - never block a start on this.
            self._log("warn", "could not write bitrate to settings.json: %s" % e)

    @staticmethod
    def _settings_json_path() -> Path:
        if sys.platform == "win32":
            base = os.environ.get("APPDATA") or str(Path.home())
            return Path(base) / "ShramkoGogglesLink" / "settings.json"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "ShramkoGogglesLink" / "settings.json"
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        return Path(base) / "shramko-goggles-link" / "settings.json"

    def _write_settings_mbit(self, mbit: float) -> None:
        path = self._settings_json_path()
        data = {"schema": 1, "options": {}, "tuning_cache": {}}
        try:
            with open(path, encoding="utf-8") as f:
                existing = json.load(f)
            if isinstance(existing, dict):
                data = existing
        except (OSError, ValueError):
            pass
        data.setdefault("schema", 1)
        opts = data.get("options")
        if not isinstance(opts, dict):
            opts = {}
        opts["mbit"] = float(mbit)
        data["options"] = opts
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)


class Api:
    """pywebview API facade. Methods map 1:1 to CONTRACT; none throws."""

    def __init__(self, emit: Optional[Callable[[str, dict], None]] = None,
                 launcher: Optional[Path] = None):
        self._controller = EngineController(emit=emit, launcher=launcher)
        self._launcher = Path(launcher) if launcher else _LAUNCHER

    # -- exposed to JS -------------------------------------------------------
    def get_init(self) -> dict:
        try:
            monitors = self._list_monitors()
            encoders = self._encoders()
            defaults = dict(_smap.DEFAULTS)
            return {
                "ok": True,
                "version": VERSION,
                "defaults": defaults,
                "encoders": encoders,
                "monitors": monitors,
            }
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def selfcheck(self) -> dict:
        try:
            return self._selfcheck()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def refresh_devices(self) -> dict:
        try:
            monitors = self._list_monitors()
            sc = self._selfcheck()
            return {
                "ok": True,
                "monitors": monitors,
                "goggles_connected": bool(sc.get("goggles_connected")),
                "goggles_name": sc.get("goggles_name"),
            }
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def start(self, settings: dict) -> dict:
        try:
            return self._controller.start(settings)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def stop(self) -> dict:
        try:
            return self._controller.stop()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    # -- helpers (subprocess) ------------------------------------------------
    def _run_report(self, extra_argv: list) -> str:
        """Run a short report command (--list-monitors / --selfcheck) and
        return its combined stdout.  Raises on launcher-missing / timeout."""
        if not _engine_ready(self._launcher):
            raise RuntimeError("launcher not found: %s" % self._launcher)
        cmd = _engine_cmd(["--cli", "--no-update-check"] + extra_argv)
        proc = subprocess.run(
            cmd,
            cwd=_engine_cwd(self._launcher),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=_child_env(),
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_REPORT_TIMEOUT_S,
            creationflags=_no_window_flags(),
        )
        return proc.stdout or ""

    def _list_monitors(self) -> list:
        return parse_monitor_lines(self._run_report(["--list-monitors"]))

    def _encoders(self) -> list:
        ffmpeg = os.environ.get("SHRAMKO_FFMPEG") or "ffmpeg"
        try:
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-encoders"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=_REPORT_TIMEOUT_S,
                creationflags=_no_window_flags(),
            )
            return _encoder_availability(proc.stdout or "")
        except Exception:  # noqa: BLE001 - no ffmpeg -> all unavailable.
            return _encoder_availability("")

    def _selfcheck(self) -> dict:
        text = self._run_report(["--selfcheck"])
        return parse_selfcheck(text)


# --- selfcheck parsing ------------------------------------------------------
_RE_SC_FFMPEG = re.compile(r"^PASS\s+ffmpeg:", re.I)
_RE_SC_ADB = re.compile(r"^PASS\s+adb:", re.I)
_RE_SC_RECEIVER = re.compile(r"^PASS\s+receiver files", re.I)
_RE_SC_GOGGLES = re.compile(r"^PASS\s+goggles on USB", re.I)


def parse_selfcheck(text: str) -> dict:
    """Parse ``--selfcheck`` stdout into the CONTRACT selfcheck result.

    Returns ``{ok, ffmpeg, adb, receiver, goggles_connected, goggles_name,
    lines}``.  Never raises.
    """
    lines = []
    ffmpeg = adb = receiver = goggles_connected = False
    goggles_name = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("PASS") or line.upper().startswith("INFO") or line.upper().startswith("FAIL"):
            lines.append(line)
        if _RE_SC_FFMPEG.search(line):
            ffmpeg = True
        elif _RE_SC_ADB.search(line):
            adb = True
        elif _RE_SC_RECEIVER.search(line):
            receiver = True
        elif _RE_SC_GOGGLES.search(line):
            goggles_connected = True
        # goggles model name, best source first:
        #   "INFO  DJI device Goggles3-753XM747026XNM (USB\\VID_2CA3...) ..."
        #   "... -> DJI Goggles 3"
        #   "Goggles on USB: adb Goggles3"
        md = re.search(r"DJI device\s+(\S+)\s+\(USB", line, re.I)
        if md:
            goggles_name = md.group(1)
        else:
            m = re.search(r"Goggles on USB:\s*(.+?)\s*$", line, re.I)
            if m and not m.group(1).strip().lower().startswith("absent") and not goggles_name:
                goggles_name = _parse._goggles_name(m.group(1))
    overall = bool(re.search(r"^selfcheck:\s*PASS", text or "", re.I | re.M))
    return {
        "ok": True,
        "ffmpeg": ffmpeg,
        "adb": adb,
        "receiver": receiver,
        "goggles_connected": goggles_connected,
        "goggles_name": goggles_name,
        "overall": overall,
        "lines": lines,
    }
