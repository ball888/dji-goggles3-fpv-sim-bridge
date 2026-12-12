"""Desktop host: wires our Dark UI (app/frontend) to the engine adapter
(app/backend) over pywebview.

Run from the repo root:  ``python app/main.py``
(or ``python -m app.main``).  Requires ``pip install pywebview``.

- The frontend calls ``window.pywebview.api.<method>()`` -> the Api facade.
- The backend pushes events by calling ``emit(name, payload)``; this host turns
  each into ``window.app.emit(name, payload)`` inside the page.
- Closing the window stops any running stream first, so the goggles are left
  clean (SELinux back to enforcing, /vendor read-only).
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

# Make ``app`` importable when launched as a plain script (python app/main.py).
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.backend.engine import Api  # noqa: E402

if getattr(sys, "frozen", False):
    # PyInstaller bundle: frontend ships as data under app/frontend/.
    _FRONTEND = Path(sys._MEIPASS) / "app" / "frontend" / "index.html"
else:
    _FRONTEND = Path(__file__).resolve().parent / "frontend" / "index.html"

# Set once the window exists; the emit callback (called from the engine's reader
# thread) reads it.  A lock guards the hand-off and the evaluate_js call.
_window = None
_window_lock = threading.Lock()


def _emit(name: str, payload: dict) -> None:
    """Engine -> JS bridge. Safe to call from any thread; a no-op before the
    window exists or after it is gone. Never raises into the engine."""
    with _window_lock:
        win = _window
    if win is None:
        return
    try:
        js = "window.app && window.app.emit(%s, %s);" % (
            json.dumps(str(name)),
            json.dumps(payload, default=str),
        )
        win.evaluate_js(js)
    except Exception:  # noqa: BLE001 - a closed window / races must not crash us.
        pass


def main() -> int:
    try:
        import webview  # pywebview
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(
            "pywebview is required: pip install pywebview==6.2.1  (%s)\n" % e
        )
        return 2

    if not _FRONTEND.exists():
        sys.stderr.write("frontend not found: %s\n" % _FRONTEND)
        return 2

    api = Api(emit=_emit)

    window = webview.create_window(
        "FPV Sim → DJI Goggles 3",
        url=_FRONTEND.as_uri(),
        js_api=api,
        width=1120,
        height=760,
        min_size=(960, 640),
        background_color="#0f1115",
    )

    global _window
    with _window_lock:
        _window = window

    def _on_closing():
        # Stop the stream before the window dies so the goggles are left clean.
        try:
            api.stop()
        except Exception:  # noqa: BLE001
            pass
        return True  # allow the close to proceed.

    try:
        window.events.closing += _on_closing
    except Exception:  # noqa: BLE001 - older pywebview event API; stop() still
        pass            # runs on process exit via the engine's daemon threads.

    webview.start()  # blocks until the window closes.

    # Belt and braces: ensure the stream is stopped after the loop ends.
    try:
        api.stop()
    except Exception:  # noqa: BLE001
        pass
    with _window_lock:
        _window = None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
