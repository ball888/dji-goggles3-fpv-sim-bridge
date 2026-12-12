"""Map the CONTRACT settings object to upstream launcher argv.

Pure and import-safe: no subprocess / USB / network / file I/O.

CONTRACT-NOTE (bitrate for the Goggles 3 path):
    There is NO command-line flag that forces the Mbit/s on the Goggles 3 path.
    Verified in ``shramko_goggles_link.py``: the only bitrate flag is
    ``--bridge-bitrate-mbps``, which is accepted ONLY together with the
    experimental ``--bridge`` (Goggles 2 / Integra) flag (see BRIDGE_PREFIXES /
    BRIDGE_ONLY_FLAGS), never on the normal Goggles 3 path, and there is no
    ``--mbit`` flag at all.  On the Goggles 3 path autotune chooses the rate for
    the PC (``eyepiece-pc/autotune.py`` PRESETS: latency/fps 30 Mbit/s cap,
    quality 50, hard ``MAX_MBIT = 60``).

    The rate CAN still be forced/capped, just not via argv: via
    ``settings.json`` ``options.mbit`` (a float; ``eyepiece-pc/settings.py``
    OPTION_KEYS).  ``autotune.plan()`` uses ``options.mbit`` verbatim when set,
    capping it only at MAX_MBIT=60 (values above the preset cap are honoured up
    to 60 when asked by hand).  settings.json lives at
    ``%APPDATA%/ShramkoGogglesLink/settings.json`` on Windows.

    Therefore ``bitrate_mbps`` is applied as *best effort*: this module reports
    (via :func:`bitrate_plan`) that the engine must write ``options.mbit`` into
    settings.json before launch rather than pass a flag.  The engine writes it
    and the adapter emits a one-time ``log`` warn that the rate is a target, not
    a hard ``--flag``.  If a future ``--mbit`` flag appears upstream, add it to
    ENCODER arg building here.

    There is also an env knob ``SHRAMKO_STREAM_FPS_CAP`` (eyepiece_pc.py) that
    caps the announced/capture fps but not the bitrate; not used for bitrate.
"""

from __future__ import annotations

from typing import Optional

__all__ = [
    "ENCODER_FFMPEG",
    "UnknownEncoder",
    "settings_to_argv",
    "bitrate_plan",
    "DEFAULTS",
]

# our settings `encoder` id -> upstream ffmpeg encoder name (CONTRACT mapping).
ENCODER_FFMPEG = {
    "nvenc": "h264_nvenc",
    "amf": "h264_amf",
    "qsv": "h264_qsv",
    "software": "libx264",
}

# CONTRACT "the settings object" defaults (the spec's initial test values).
DEFAULTS = {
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
    "low_latency": True,
}


class UnknownEncoder(ValueError):
    """Raised by :func:`settings_to_argv` for an encoder id we do not map."""


def _num(value):
    """A finite number or None (reject bools, NaN, inf, non-numbers)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


def settings_to_argv(settings: Optional[dict]) -> list:
    """Build the launcher argv (flags only, without the ``python <script>``
    prefix) from a CONTRACT settings object.

    Always includes ``--cli`` and ``--no-update-check``.  Omits ``--once`` so
    the launcher's auto-reconnect behaviour is on.  Does NOT emit a bitrate flag
    (see the module CONTRACT-NOTE); the engine forces the rate through
    settings.json instead.

    Raises :class:`UnknownEncoder` for an encoder id not in
    :data:`ENCODER_FFMPEG`.
    """
    s = dict(settings or {})
    argv = ["--cli", "--no-update-check"]

    # encoder id -> ffmpeg name (reject unknown).
    enc = s.get("encoder", DEFAULTS["encoder"])
    if enc is not None:
        if enc not in ENCODER_FFMPEG:
            raise UnknownEncoder(
                "unknown encoder %r (known: %s)" % (enc, ", ".join(sorted(ENCODER_FFMPEG)))
            )
        argv.append("--encoder=%s" % ENCODER_FFMPEG[enc])

    fps = _num(s.get("fps"))
    if fps is not None:
        argv.append("--fps=%d" % int(fps))

    # monitor: "--monitor <n>" takes a value as a separate token.
    mon = s.get("monitor")
    if mon is not None and not isinstance(mon, bool):
        argv += ["--monitor", str(mon)]

    kfi = _num(s.get("keyframe_interval_s"))
    if kfi is not None:
        # upstream accepts a fractional value (0.5..10); keep it compact.
        argv.append("--keyframe-interval=%s" % _trim(kfi))

    # low_latency -> the encoder's VBV rate buffer in ms (--vbv-ms).  A small
    # buffer = low latency; a larger one = smoother at higher latency.  Only
    # emitted when we have a decision to express.
    if "low_latency" in s and s.get("low_latency") is not None:
        argv.append("--vbv-ms=%d" % (10 if s.get("low_latency") else 1000))

    return argv


def bitrate_plan(settings: Optional[dict]) -> dict:
    """Describe how the engine must apply ``bitrate_mbps`` (see CONTRACT-NOTE).

    Returns ``{"mbit": float|None, "via": "settings.json:options.mbit",
    "flag": None, "best_effort": True}``.  The engine writes ``options.mbit``
    into settings.json before launch; there is no CLI flag to pass.
    """
    s = dict(settings or {})
    mbit = _num(s.get("bitrate_mbps"))
    if mbit is not None:
        mbit = min(mbit, 60.0)  # upstream MAX_MBIT hard cap.
    return {
        "mbit": mbit,
        "via": "settings.json:options.mbit",
        "flag": None,
        "best_effort": True,
    }


def _trim(f: float) -> str:
    """Render a float without a trailing ``.0`` (1.0 -> "1", 0.5 -> "0.5")."""
    if float(f).is_integer():
        return str(int(f))
    return repr(float(f))
