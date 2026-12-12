"""settings object -> launcher argv mapping (CONTRACT test 3)."""

import pytest

from app.backend import settings_map as sm


def _argv(**over):
    s = dict(sm.DEFAULTS)
    s.update(over)
    return sm.settings_to_argv(s)


def test_always_cli_and_no_update_check_and_no_once():
    argv = _argv()
    assert "--cli" in argv
    assert "--no-update-check" in argv
    assert "--once" not in argv  # auto-reconnect must stay on.


def test_encoder_id_maps_to_ffmpeg_name():
    assert "--encoder=h264_nvenc" in _argv(encoder="nvenc")
    assert "--encoder=h264_amf" in _argv(encoder="amf")
    assert "--encoder=h264_qsv" in _argv(encoder="qsv")
    assert "--encoder=libx264" in _argv(encoder="software")


def test_unknown_encoder_rejected():
    with pytest.raises(sm.UnknownEncoder):
        sm.settings_to_argv({"encoder": "av1"})
    with pytest.raises(sm.UnknownEncoder):
        sm.settings_to_argv({"encoder": "x265"})


def test_fps_and_monitor_and_keyframe():
    argv = _argv(fps=100, monitor=2, keyframe_interval_s=1)
    assert "--fps=100" in argv
    # monitor is a "--monitor <n>" value pair.
    assert "--monitor" in argv
    assert argv[argv.index("--monitor") + 1] == "2"
    assert "--keyframe-interval=1" in argv


def test_keyframe_fractional():
    argv = _argv(keyframe_interval_s=0.5)
    assert "--keyframe-interval=0.5" in argv


def test_low_latency_maps_to_vbv_ms():
    assert "--vbv-ms=10" in _argv(low_latency=True)
    assert "--vbv-ms=1000" in _argv(low_latency=False)


def test_no_bitrate_flag_emitted():
    # There is no CLI bitrate flag on the Goggles 3 path (see CONTRACT-NOTE).
    argv = _argv(bitrate_mbps=35)
    assert not any("bitrate" in a.lower() or a.startswith("--mbit") for a in argv)


def test_bitrate_plan_reports_settings_json_route():
    plan = sm.bitrate_plan({"bitrate_mbps": 35})
    assert plan["mbit"] == 35.0
    assert plan["flag"] is None
    assert plan["via"] == "settings.json:options.mbit"
    assert plan["best_effort"] is True
    # hard cap at 60.
    assert sm.bitrate_plan({"bitrate_mbps": 200})["mbit"] == 60.0


def test_empty_settings_safe():
    argv = sm.settings_to_argv({})
    assert "--cli" in argv and "--no-update-check" in argv
    argv2 = sm.settings_to_argv(None)
    assert "--cli" in argv2
