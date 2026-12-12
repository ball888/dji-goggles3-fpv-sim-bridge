"""Parsing tests: the exact sample stats line, and every real feedback log."""

from pathlib import Path

import pytest

from app.backend import parse

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FEEDBACK = _REPO_ROOT / "tests" / "data" / "feedback"

SAMPLE_STATS = (
    "send  41.6 fps avg |  13.0 Mbit/s | keys 23 | late-dropped 0 | shown 1244 "
    "dropped 0 decode 3366us | send->push p95 10 ms (+ up to ~30 ms panel, not "
    "measured) | send 45.0 fps | lat p50 3.3 p95 4.7 ms | shown 45.3 fps | "
    "paused False | health unknown"
)


def test_parse_sample_stats_exact():
    s = parse.parse_stats_line(SAMPLE_STATS)
    assert s is not None
    assert s["send_fps"] == 45.0
    assert s["bitrate_mbps"] == 13.0
    assert s["keys"] == 23
    assert s["dropped"] == 0
    assert s["late_dropped"] == 0
    assert s["decode_us"] == 3366
    assert s["lat_p50_ms"] == 3.3
    assert s["lat_p95_ms"] == 4.7
    assert s["shown_fps"] == 45.3
    assert s["rx_fps"] is None
    # types
    assert isinstance(s["keys"], int)
    assert isinstance(s["decode_us"], int)
    assert isinstance(s["send_fps"], float)


def test_parse_rx_line():
    s = parse.parse_stats_line("[goggles] rx 44.9 fps, 14.19 Mbit/s, dropped 0, pose samples 3008")
    assert s is not None
    assert s["rx_fps"] == 44.9
    assert s["bitrate_mbps"] == 14.19
    assert s["dropped"] == 0
    assert s["send_fps"] is None


def test_parse_rejects_non_stats_and_garbage():
    assert parse.parse_stats_line("READY: the goggles are showing your screen") is None
    assert parse.parse_stats_line("send  garbage fps avg | x Mbit/s") is None
    assert parse.parse_stats_line("") is None
    assert parse.parse_stats_line(None) is None


def test_parse_truncated_stats_is_partial_not_raise():
    line = "send  41.2 fps avg |  20.4 Mbit/s | keys 169 | late-dropped 0 | shown 8529 dropp"
    s = parse.parse_stats_line(line)
    assert s is not None
    assert s["bitrate_mbps"] == 20.4
    assert s["keys"] == 169
    assert s["late_dropped"] == 0


def test_classify_milestones_and_connection():
    assert parse.classify_line("Streaming with NVIDIA (ddagrab), 100 frames per second.")["payload"]["state"] == "streaming"
    assert parse.classify_line("picture confirmed: ddagrab + h264_nvenc at 100 fps")["payload"]["state"] == "streaming"
    assert parse.classify_line("Receiver is running. Starting the picture...")["payload"]["state"] == "starting"
    assert parse.classify_line("Service mode is on. Installing the receiver in the goggles...")["payload"]["state"] == "installing"

    conn = parse.classify_line("Goggles on USB: adb Goggles3")
    assert conn["event"] == "connection"
    assert conn["payload"]["state"] == "connected"
    assert conn["payload"]["goggles"] == "Goggles3"

    assert parse.classify_line("Goggles on USB: absent")["payload"]["state"] == "disconnected"
    assert parse.classify_line("[goggles] client connected")["payload"]["state"] == "connected"
    assert parse.classify_line("Waiting for the goggles: switch DJI Goggles 3 on...")["payload"]["state"] == "detecting"


def test_classify_errors():
    e = parse.classify_line("Problem: Setting up the receiver in the goggles failed: push ... Permission denied")
    assert e["event"] == "log"
    assert e["payload"]["level"] == "error"


def _feedback_files():
    return sorted(_FEEDBACK.glob("*.txt"))


def test_feedback_files_present():
    assert _feedback_files(), "no feedback sample logs found at %s" % _FEEDBACK


@pytest.mark.parametrize("path", _feedback_files(), ids=lambda p: p.name)
def test_every_feedback_file_parses_without_raising(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        # must never raise, whatever the line.
        parse.parse_stats_line(line)
        parse.classify_line(line)


def test_streaming_runs_yield_streaming_status_and_sane_stats():
    """Aggregate over all sample logs: at least one streaming status and at
    least one stats line with sane numeric fields (CONTRACT test 1)."""
    streaming = 0
    sane_stats = 0
    for path in _feedback_files():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = parse.parse_stats_line(line)
            if s is not None:
                br = s.get("bitrate_mbps")
                if br is not None and 0 < br < 1000:
                    # fps of some kind present and non-negative
                    fps_vals = [s.get("send_fps"), s.get("shown_fps"), s.get("rx_fps"), s.get("send_fps_avg")]
                    if any(v is not None and v >= 0 for v in fps_vals):
                        sane_stats += 1
                continue
            ev = parse.classify_line(line)
            if ev and ev["event"] == "status" and ev["payload"]["state"] == "streaming":
                streaming += 1
    assert streaming >= 1
    assert sane_stats >= 1


def test_error_runs_yield_error_log():
    """The failure logs (issue85/87) must surface at least one error log."""
    for name in ("issue85-run.txt", "issue87-run.txt"):
        path = _FEEDBACK / name
        if not path.exists():
            continue
        errors = 0
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            ev = parse.classify_line(line)
            if ev and ev["event"] == "log" and ev["payload"]["level"] == "error":
                errors += 1
        assert errors >= 1, name
