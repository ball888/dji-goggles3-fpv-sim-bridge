"""Backend engine-adapter for the FPV Sim -> DJI Goggles 3 bridge.

Thin adapter that drives the proven upstream launcher
``shramko_goggles_link.py --cli ...`` as a subprocess, turns its stdout into
structured events, and maps our settings object to the launcher's CLI flags.

It does NOT re-implement capture / encode / USB / root -- that is all done by
upstream.  See ``app/CONTRACT.md`` for the single source of truth.

Modules:
    parse         -- pure, import-safe stdout parsing (no subprocess/USB/net).
    settings_map  -- settings object -> launcher argv.
    engine        -- the Api facade + EngineController (spawns the subprocess).
"""

__all__ = ["parse", "settings_map", "engine"]
