"""Engine tests with a fake subprocess (offline: no goggles, no streaming).

Covers CONTRACT test 2 (exact event sequence + parsed stats values from a fake
process) and CONTRACT test 4 (stop() when idle is a no-op returning ok), plus
the single-session busy guard.
"""

import threading

from app.backend import engine


SAMPLE_STATS = (
    "send  41.6 fps avg |  13.0 Mbit/s | keys 23 | late-dropped 0 | shown 1244 "
    "dropped 0 decode 3366us | send->push p95 10 ms (+ up to ~30 ms panel, not "
    "measured) | send 45.0 fps | lat p50 3.3 p95 4.7 ms | shown 45.3 fps | "
    "paused False | health unknown"
)

CANNED_LINES = [
    "Service mode is on. Installing the receiver in the goggles...",
    "Receiver is running. Starting the picture...",
    "Streaming with NVIDIA (ddagrab), 100 frames per second.",
    "[goggles] client connected",
    "READY: the goggles are showing your screen (30 frames on their display so far).",
    SAMPLE_STATS,
]


class _FakeStdout:
    """Iterable stdout that yields canned lines then stops (like a pipe)."""

    def __init__(self, lines):
        self._it = iter(l + "\n" for l in lines)

    def __iter__(self):
        return self._it


class _FakePopen:
    def __init__(self, lines, exit_code=0):
        self.stdout = _FakeStdout(lines)
        self._exit = exit_code
        self._finished = False

    def poll(self):
        return None if not self._finished else self._exit

    def wait(self, timeout=None):
        self._finished = True
        return self._exit

    def terminate(self):
        self._finished = True

    def kill(self):
        self._finished = True


def _collector():
    events = []
    lock = threading.Lock()

    def emit(name, payload):
        with lock:
            events.append((name, dict(payload)))

    return events, emit


def _make_controller(monkeypatch, lines, emit, tmp_path):
    # never let a start touch a real settings.json or a real adb/launcher check.
    monkeypatch.setattr(engine.EngineController, "_apply_bitrate", lambda self, s: None)

    fake = _FakePopen(lines)

    def fake_popen(cmd, **kwargs):
        return fake

    monkeypatch.setattr(engine.subprocess, "Popen", fake_popen)

    launcher = tmp_path / "shramko_goggles_link.py"
    launcher.write_text("# fake", encoding="utf-8")
    return engine.EngineController(emit=emit, launcher=launcher)


def test_fake_process_event_sequence_and_stats_values(monkeypatch, tmp_path):
    events, emit = _collector()
    ctl = _make_controller(monkeypatch, CANNED_LINES, emit, tmp_path)

    res = ctl.start({"encoder": "nvenc", "fps": 100})
    assert res == {"ok": True}

    # wait for the reader thread to drain the fake stdout and emit 'ended'.
    ctl._reader.join(timeout=5)
    assert not ctl.is_running()

    names = [n for n, _ in events]
    assert names == [
        "status",       # spawn
        "status",       # installing
        "status",       # starting
        "status",       # streaming (capture up)
        "connection",   # client connected
        "status",       # streaming (ready)
        "stats",        # the sample stats line
        "ended",
    ]

    # states
    states = [p.get("state") for n, p in events if n == "status"]
    assert states == ["starting", "installing", "starting", "streaming", "streaming"]
    conn = [p for n, p in events if n == "connection"][0]
    assert conn["state"] == "connected"

    # exact stats values (CONTRACT test 2).
    stats = [p for n, p in events if n == "stats"][0]
    assert stats["send_fps"] == 45.0
    assert stats["bitrate_mbps"] == 13.0
    assert stats["keys"] == 23
    assert stats["dropped"] == 0
    assert stats["late_dropped"] == 0
    assert stats["decode_us"] == 3366
    assert stats["lat_p50_ms"] == 3.3
    assert stats["lat_p95_ms"] == 4.7

    ended = [p for n, p in events if n == "ended"][0]
    assert ended["clean"] is True


def test_error_line_raises_status_error(monkeypatch, tmp_path):
    events, emit = _collector()
    lines = [
        "Problem: Setting up the receiver in the goggles failed: adb: error: Permission denied",
    ]
    ctl = _make_controller(monkeypatch, lines, emit, tmp_path)
    ctl.start({})
    ctl._reader.join(timeout=5)

    kinds = [(n, p.get("level") or p.get("state")) for n, p in events]
    assert ("log", "error") in kinds
    assert ("status", "error") in kinds


def test_busy_guard(monkeypatch, tmp_path):
    events, emit = _collector()

    # a stdout that blocks so the first session stays "running".
    gate = threading.Event()

    class _BlockingStdout:
        def __iter__(self):
            return self

        def __next__(self):
            gate.wait()
            raise StopIteration

    class _BlockingPopen(_FakePopen):
        def __init__(self):
            super().__init__([])
            self.stdout = _BlockingStdout()

    monkeypatch.setattr(engine.EngineController, "_apply_bitrate", lambda self, s: None)
    blocking = _BlockingPopen()
    monkeypatch.setattr(engine.subprocess, "Popen", lambda cmd, **kw: blocking)

    launcher = tmp_path / "shramko_goggles_link.py"
    launcher.write_text("# fake", encoding="utf-8")
    ctl = engine.EngineController(emit=emit, launcher=launcher)

    assert ctl.start({}) == {"ok": True}
    assert ctl.is_running()
    # second start while running -> busy.
    assert ctl.start({}) == {"ok": False, "error": "busy"}

    # release and stop.
    gate.set()
    assert ctl.stop() == {"ok": True}
    ctl._reader.join(timeout=5)


def test_stop_when_idle_is_noop():
    ctl = engine.EngineController(emit=lambda n, p: None)
    assert ctl.stop() == {"ok": True}
    # and again (still idle).
    assert ctl.stop() == {"ok": True}


def test_api_stop_when_idle_ok():
    api = engine.Api(emit=lambda n, p: None)
    assert api.stop() == {"ok": True}


def test_api_start_unknown_encoder_returns_error(tmp_path):
    launcher = tmp_path / "shramko_goggles_link.py"
    launcher.write_text("# fake", encoding="utf-8")
    api = engine.Api(emit=lambda n, p: None, launcher=launcher)
    res = api.start({"encoder": "av1"})
    assert res["ok"] is False
    assert "av1" in res["error"]


def test_parse_monitor_lines():
    text = (
        "0  2560x1440  180 Hz  NVIDIA GeForce RTX 4070  \\\\.\\DISPLAY1  primary\n"
        "   16:9 desktop\n"
        "1  1920x1080  60 Hz  Intel UHD  \\\\.\\DISPLAY2\n"
    )
    mons = engine.parse_monitor_lines(text)
    assert len(mons) == 2
    assert mons[0]["index"] == 0
    assert mons[0]["width"] == 2560 and mons[0]["height"] == 1440
    assert mons[0]["hz"] == 180
    assert mons[0]["gpu"] == "NVIDIA GeForce RTX 4070"
    assert mons[0]["primary"] is True
    assert mons[1]["primary"] is False
    assert mons[1]["hz"] == 60


def test_parse_selfcheck():
    text = (
        "PASS  ffmpeg: C:/ffmpeg.exe (encoders: h264_nvenc, libx264)\n"
        "PASS  adb: C:/adb.exe (Android Debug Bridge version 1.0.41)\n"
        "PASS  receiver files for the goggles: C:/dist\n"
        "INFO  goggles: not connected right now (connect them and run the program)\n"
        "selfcheck: PASS\n"
    )
    sc = engine.parse_selfcheck(text)
    assert sc["ok"] is True
    assert sc["ffmpeg"] is True
    assert sc["adb"] is True
    assert sc["receiver"] is True
    assert sc["goggles_connected"] is False
    assert sc["goggles_name"] is None
    assert sc["overall"] is True
    assert any(l.startswith("PASS") for l in sc["lines"])


def test_parse_selfcheck_goggles_connected():
    text = (
        "PASS  ffmpeg: ff (encoders: libx264)\n"
        "PASS  goggles on USB, mode: adb\n"
        "Goggles on USB: adb Goggles3\n"
        "selfcheck: PASS\n"
    )
    sc = engine.parse_selfcheck(text)
    assert sc["goggles_connected"] is True
    assert sc["goggles_name"] == "Goggles3"


def test_display_restored_when_stream_ends(monkeypatch, tmp_path):
    """When the streaming process ends by itself, the app restores the monitor."""
    calls = {"n": 0}

    def _fake_restore():
        calls["n"] += 1
        return True

    monkeypatch.setattr(engine._display, "restore_default_display", _fake_restore)

    events, emit = _collector()
    ctl = _make_controller(monkeypatch, CANNED_LINES, emit, tmp_path)
    ctl.start({})
    ctl._reader.join(timeout=5)

    assert calls["n"] >= 1  # restored at least once when the process ended.


def test_display_restored_on_stop(monkeypatch, tmp_path):
    """Pressing stop() while streaming restores the monitor synchronously."""
    calls = {"n": 0}

    def _fake_restore():
        calls["n"] += 1
        return True

    monkeypatch.setattr(engine._display, "restore_default_display", _fake_restore)
    monkeypatch.setattr(engine.EngineController, "_apply_bitrate", lambda self, s: None)

    gate = threading.Event()

    class _BlockingStdout:
        def __iter__(self):
            return self

        def __next__(self):
            gate.wait()
            raise StopIteration

    class _BlockingPopen(_FakePopen):
        def __init__(self):
            super().__init__([])
            self.stdout = _BlockingStdout()

    blocking = _BlockingPopen()
    monkeypatch.setattr(engine.subprocess, "Popen", lambda cmd, **kw: blocking)

    launcher = tmp_path / "shramko_goggles_link.py"
    launcher.write_text("# fake", encoding="utf-8")
    events, emit = _collector()
    ctl = engine.EngineController(emit=emit, launcher=launcher)

    assert ctl.start({}) == {"ok": True}
    assert ctl.is_running()
    gate.set()  # let the reader finish after we stop.
    assert ctl.stop() == {"ok": True}
    ctl._reader.join(timeout=5)

    assert calls["n"] >= 1  # stop() restored the display.
