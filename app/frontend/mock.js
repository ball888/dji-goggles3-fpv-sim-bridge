/* Standalone mock: only active when opened in a plain browser (no pywebview).
   IMPORTANT: pywebview injects window.pywebview asynchronously, slightly AFTER
   the page scripts run. So we must NOT install the mock synchronously (that
   would shadow the real backend). Instead we wait: if window.pywebview has not
   appeared within a short grace period, we install the mock and fire a synthetic
   'pywebviewready' so app.js boots against it. In a real pywebview window the
   backend appears first and the mock never installs. */
(function () {
  'use strict';
  if (window.pywebview) return;              // real backend already present.

  var GRACE_MS = 1200;
  var installed = false;

  // Real backend arrived during the grace window -> never install the mock.
  window.addEventListener('pywebviewready', function () { installed = true; }, { once: true });
  setTimeout(function () { if (!window.pywebview && !installed) installMock(); }, GRACE_MS);

  function installMock() {
    installed = true;
    var emit = function (n, p) { try { window.app && window.app.emit && window.app.emit(n, p); } catch (e) {} };
    var timers = [], statsTimer = null, streaming = false, goggles = false, running = false;
    function later(ms, fn) { var t = setTimeout(fn, ms); timers.push(t); return t; }
    function clearAll() { timers.forEach(clearTimeout); timers = []; if (statsTimer) clearInterval(statsTimer); statsTimer = null; }
    function log(level, line) { emit('log', { level: level, line: line, ts: Date.now() }); }
    function rnd(a, b) { return a + Math.random() * (b - a); }
    function delay(v, ms) { return new Promise(function (r) { setTimeout(function () { r(v); }, ms); }); }
    function detect() {
      emit('connection', { state: 'detecting', goggles: null });
      later(1500, function () { goggles = true; emit('connection', { state: 'connected', goggles: 'DJI Goggles 3 (adb Goggles3)' }); log('info', 'Goggles on USB: adb Goggles3'); });
    }
    function end(clean, text) {
      clearAll(); running = false; streaming = false;
      emit('ended', { clean: clean, text: text });
      emit('status', { state: 'idle', step: null, text: 'Idle' });
    }
    var stat = { keys: 0, dropped: 0, late: 0 };
    window.pywebview = { api: {
      get_init: function () { return delay({ ok: true, version: '1.6.9-mock',
        defaults: { monitor: 0, width: 1920, height: 1080, fps: 60, bitrate_mbps: 20, codec: 'h264', encoder: 'nvenc', bframes: 0, keyframe_interval_s: 1, frame_queue: 2, low_latency: true },
        encoders: [{ id: 'nvenc', label: 'NVIDIA NVENC', available: true }, { id: 'amf', label: 'AMD AMF', available: false }, { id: 'qsv', label: 'Intel QuickSync', available: false }, { id: 'software', label: 'Software (x264)', available: true }],
        monitors: [{ index: 0, name: 'DELL G2724D', width: 2560, height: 1440, hz: 165, gpu: 'RTX 4070', primary: true }, { index: 1, name: 'Generic PnP', width: 1920, height: 1080, hz: 60, gpu: 'RTX 4070', primary: false }] }, 150); },
      selfcheck: function () { return delay({ ok: true, ffmpeg: true, adb: true, receiver: true, goggles_connected: goggles, goggles_name: goggles ? 'DJI Goggles 3' : null,
        lines: ['PASS ffmpeg found', 'PASS adb found', 'INFO goggles ' + (goggles ? 'present' : 'not present')] }, 200); },
      refresh_devices: function () { if (!goggles) detect(); return delay({ ok: true, monitors: [{ index: 0, name: 'DELL G2724D', width: 2560, height: 1440, hz: 165, primary: true }, { index: 1, name: 'Generic PnP', width: 1920, height: 1080, hz: 60 }], goggles_connected: goggles, goggles_name: goggles ? 'DJI Goggles 3' : null }, 300); },
      start: function (s) {
        if (running) return delay({ ok: false, error: 'busy' }, 50);
        running = true; stat = { keys: 0, dropped: 0, late: 0 };
        var fps = (s && s.fps) || 60, br = (s && s.bitrate_mbps) || 20;
        log('info', 'start() settings: ' + JSON.stringify(s));
        emit('status', { state: 'starting', step: 'service', text: 'Service mode is on.' });
        later(1200, function () { emit('status', { state: 'installing', step: 'install', text: 'Installing the receiver...' }); log('info', 'Installing the receiver...'); });
        later(2800, function () { emit('status', { state: 'waiting', step: 'receiver', text: 'Receiver is running. Starting the picture...' }); log('warn', 'Waiting for the goggles to answer...'); });
        later(4000, function () {
          streaming = true;
          emit('status', { state: 'streaming', step: 'ready', text: 'READY: the goggles are showing your screen' });
          log('info', 'Streaming with NVIDIA (ddagrab), ' + fps + ' frames per second.');
          var n = 0;
          statsTimer = setInterval(function () {
            n++; stat.keys += 1; if (Math.random() < 0.15) stat.dropped++; if (Math.random() < 0.08) stat.late++;
            var f = fps * rnd(0.95, 1.0);
            emit('stats', { send_fps: +f.toFixed(1), shown_fps: +(f * rnd(0.99, 1.0)).toFixed(1), bitrate_mbps: +(br * rnd(0.6, 0.95)).toFixed(2), keys: stat.keys,
              dropped: stat.dropped, late_dropped: stat.late, decode_us: Math.round(rnd(3000, 3800)), lat_p50_ms: +rnd(3, 4).toFixed(1), lat_p95_ms: +rnd(4.5, 9).toFixed(1), rx_fps: +(f * rnd(0.97, 1)).toFixed(1) });
            if (n === 5) log('error', 'Problem: goggles link hiccup (Permission denied on usb endpoint), retrying');
            if (n === 8) log('info', '[goggles] rx ' + f.toFixed(1) + ' fps, dropped ' + stat.dropped);
            if (n === 20) end(true, 'Mock demo finished');
          }, 1000);
        });
        return delay({ ok: true }, 100);
      },
      stop: function () { if (running) { emit('status', { state: 'stopping', step: null, text: 'Stopping...' }); later(500, function () { end(true, 'Stopped by user'); }); } return delay({ ok: true }, 50); }
    } };

    // Let app.js boot against the mock exactly as it would against pywebview.
    try { window.dispatchEvent(new Event('pywebviewready')); } catch (e) {}

    // Scripted connection timeline: disconnected -> detecting -> connected.
    log('info', 'Mock mode: no pywebview backend detected');
    emit('connection', { state: 'disconnected', goggles: null });
    setTimeout(function () { detect(); }, 1200);
  }
})();
