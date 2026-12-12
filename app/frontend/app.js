/* FPV Sim -> DJI Goggles 3 bridge: UI logic. Vanilla JS, no network. See ../CONTRACT.md */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var S = { conn: 'disconnected', run: 'idle', goggles: null, busy: false, codec: 'h264', inited: false };
  var ACTIVE = { starting: 1, installing: 1, waiting: 1, streaming: 1, stopping: 1 };
  var MAX_LOG = 500;

  function api() { return (window.pywebview && window.pywebview.api) || null; }
  function call(name, a) {
    try {
      var p = api() && api()[name];
      if (!p) return Promise.resolve({ ok: false, error: 'API ' + name + ' unavailable' });
      return Promise.resolve(p.apply(null, a || [])).catch(function (e) { return { ok: false, error: String(e) }; });
    } catch (e) { return Promise.resolve({ ok: false, error: String(e) }); }
  }
  function num(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }
  function fmt(v, d) { v = num(v); return v === null ? '--' : v.toFixed(d); }
  function text(id, t) { var e = $(id); if (e) e.textContent = t; }
  function pad(n) { return (n < 10 ? '0' : '') + n; }

  // ---- log ----
  function addLog(level, line, ts) {
    var box = $('log'); if (!box) return;
    level = (level === 'warn' || level === 'error') ? level : 'info';
    var d = new Date(num(ts) || Date.now());
    var stick = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
    var row = document.createElement('div'); row.className = level;
    var t = document.createElement('span'); t.className = 'ts';
    t.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
    row.appendChild(t); row.appendChild(document.createTextNode('[' + level.toUpperCase() + '] ' + String(line == null ? '' : line)));
    box.appendChild(row);
    while (box.childNodes.length > MAX_LOG) box.removeChild(box.firstChild);
    if (stick) box.scrollTop = box.scrollHeight;
  }

  // ---- state -> enablement ----
  // selResolution is intentionally omitted: it is locked to 1080p (Goggles 3
  // panel) and must stay disabled, so the run-state loop must not re-enable it.
  var SETTING_IDS = ['selMonitor', 'selFps', 'selBitrate', 'selEncoder', 'selBframes', 'selKeyint', 'selQueue', 'chkLowLat'];
  function render() {
    var active = !!ACTIVE[S.run];
    var connected = S.conn === 'connected';
    $('btnConnect').disabled = !(S.conn === 'disconnected') || S.busy || active;
    $('btnDisconnect').disabled = !connected || active;
    $('btnStart').disabled = !(connected && !active) || S.busy;
    $('btnStop').disabled = !(S.run === 'starting' || S.run === 'installing' || S.run === 'waiting' || S.run === 'streaming');
    SETTING_IDS.forEach(function (id) { var e = $(id); if (e) e.disabled = active; });
    var b = $('connBadge');
    b.className = 'badge ' + S.conn;
    b.textContent = S.conn === 'connected' ? 'Connected' : S.conn === 'detecting' ? 'Detecting...' : 'Disconnected';
    text('connGoggles', S.goggles ? S.goggles : (S.conn === 'connected' ? 'Goggles' : 'No goggles'));
    text('runState', S.run);
  }
  function setConn(state, goggles) {
    if (state !== 'disconnected' && state !== 'detecting' && state !== 'connected') return;
    S.conn = state;
    S.goggles = state === 'disconnected' ? null : (goggles || S.goggles);
    render();
  }
  function setRun(state) { S.run = state || 'idle'; render(); }
  function resetStats() {
    text('fpsVal', '--'); text('fpsSub', 'shown -- \u00b7 goggles rx --'); text('latVal', '-- / --');
    text('dropVal', '--'); text('dropSub', 'dropped -- \u00b7 late --');
    text('miniBitrate', '--'); text('miniKeys', '--'); text('miniDecode', '--');
  }

  // ---- events from Python ----
  var handlers = {
    connection: function (p) { setConn(p.state, p.goggles); },
    status: function (p) {
      var st = p.state;
      if (['idle', 'starting', 'installing', 'waiting', 'streaming', 'stopping', 'error'].indexOf(st) < 0) return;
      setRun(st);
      var t = p.text || p.step || st;
      text('statusText', t.charAt ? t : String(t));
      if (st === 'idle' || st === 'error') S.busy = false, render();
    },
    stats: function (p) {
      text('fpsVal', fmt(p.send_fps, 1));
      text('fpsSub', 'shown ' + fmt(p.shown_fps, 1) + ' \u00b7 goggles rx ' + fmt(p.rx_fps, 1));
      text('latVal', fmt(p.lat_p50_ms, 1) + ' / ' + fmt(p.lat_p95_ms, 1));
      var d = num(p.dropped), l = num(p.late_dropped);
      text('dropVal', (d === null && l === null) ? '--' : String((d || 0) + (l || 0)));
      text('dropSub', 'dropped ' + (d === null ? '--' : d) + ' \u00b7 late ' + (l === null ? '--' : l));
      text('miniBitrate', fmt(p.bitrate_mbps, 1));
      text('miniKeys', num(p.keys) === null ? '--' : String(p.keys));
      text('miniDecode', num(p.decode_us) === null ? '--' : String(p.decode_us));
    },
    log: function (p) { addLog(p.level, p.line, p.ts); },
    ended: function (p) {
      S.busy = false;
      setRun(p.clean === false ? 'error' : 'idle');
      text('statusText', p.text || (p.clean === false ? 'Ended with error' : 'Stopped'));
      addLog(p.clean === false ? 'warn' : 'info', 'Stream ended: ' + (p.text || (p.clean === false ? 'not clean' : 'clean')));
    }
  };
  window.app = window.app || {};
  window.app.emit = function (name, payload) {
    try {
      if (typeof payload === 'string') { try { payload = JSON.parse(payload); } catch (e) { payload = {}; } }
      if (!payload || typeof payload !== 'object') payload = {};
      var h = handlers[name];
      if (h) h(payload);
    } catch (e) { try { console.warn('emit failed', name, e); } catch (_) {} }
  };

  // ---- selectors ----
  function fill(id, opts, def) {
    var s = $(id); if (!s) return;
    s.innerHTML = '';
    var has = false;
    opts.forEach(function (o) {
      var e = document.createElement('option');
      e.value = String(o.value); e.textContent = o.label; if (o.disabled) e.disabled = true;
      if (String(o.value) === String(def)) { e.selected = true; has = true; }
      s.appendChild(e);
    });
    if (!has && def !== undefined && def !== null) {
      var x = document.createElement('option'); x.value = String(def); x.textContent = String(def); x.selected = true; s.appendChild(x);
    }
  }
  function range(arr) { return arr.map(function (v) { return { value: v, label: String(v) }; }); }

  function populate(init) {
    init = init || {};
    var d = init.defaults || {};
    S.codec = d.codec || 'h264';
    if (init.version) text('version', 'v' + init.version);
    var mons = (init.monitors && init.monitors.length) ? init.monitors : [{ index: 0, name: 'Primary', width: 1920, height: 1080 }];
    populateMonitors(mons, d.monitor !== undefined ? d.monitor : 0);
    // DJI Goggles 3's panel is a fixed 1920x1080 with no scaler, so the stream
    // is always 1080p. Lock the control to 1080p rather than offer sizes that
    // have no effect on the goggles.
    fill('selResolution', [{ value: '1920x1080', label: '1920 x 1080 (Goggles 3 panel)' }], '1920x1080');
    var _resSel = $('selResolution');
    if (_resSel) { _resSel.disabled = true; _resSel.title = 'DJI Goggles 3 panel is fixed at 1920x1080'; }
    fill('selFps', range([30, 50, 60, 90, 100]), d.fps || 60);
    fill('selBitrate', range([5, 8, 10, 15, 20, 25, 30, 40, 50]), d.bitrate_mbps || 20);
    var encs = (init.encoders && init.encoders.length) ? init.encoders : [{ id: 'software', label: 'Software (x264)', available: true }];
    var firstAvail = null;
    var eo = encs.map(function (e) {
      if (e.available && firstAvail === null) firstAvail = e.id;
      return { value: e.id, label: (e.label || e.id) + (e.available ? '' : ' (unavailable)'), disabled: !e.available };
    });
    var defEnc = d.encoder;
    var ok = encs.some(function (e) { return e.id === defEnc && e.available; });
    fill('selEncoder', eo, ok ? defEnc : firstAvail);
    fill('selBframes', range([0, 1, 2, 3]), d.bframes !== undefined ? d.bframes : 0);
    fill('selKeyint', range([1, 2, 3, 5]), d.keyframe_interval_s || 1);
    fill('selQueue', range([1, 2, 3]), d.frame_queue || 2);
    $('chkLowLat').checked = d.low_latency !== false;
    S.inited = true;
  }
  function populateMonitors(mons, def) {
    fill('selMonitor', mons.map(function (m) {
      var l = m.index + ': ' + (m.name || 'Monitor') + (m.width ? ' ' + m.width + 'x' + m.height : '') + (m.hz ? ' @' + m.hz + 'Hz' : '') + (m.primary ? ' (primary)' : '');
      return { value: m.index, label: l };
    }), def);
  }

  function gather() {
    var res = ($('selResolution').value || '1920x1080').split('x');
    var iv = function (id, dflt) { var n = parseInt($(id).value, 10); return isNaN(n) ? dflt : n; };
    return {
      monitor: iv('selMonitor', 0),
      width: parseInt(res[0], 10) || 1920,
      height: parseInt(res[1], 10) || 1080,
      fps: iv('selFps', 60),
      bitrate_mbps: iv('selBitrate', 20),
      codec: S.codec,
      encoder: $('selEncoder').value || 'software',
      bframes: iv('selBframes', 0),
      keyframe_interval_s: iv('selKeyint', 1),
      frame_queue: iv('selQueue', 2),
      low_latency: !!$('chkLowLat').checked
    };
  }

  // ---- actions ----
  function applyDevices(r) {
    if (!r) return;
    if (r.monitors && r.monitors.length) populateMonitors(r.monitors, $('selMonitor').value);
    if (r.goggles_connected === true) setConn('connected', r.goggles_name);
    else if (r.goggles_connected === false) setConn('disconnected');
  }
  function doConnect() {
    S.busy = true; setConn('detecting');
    text('hint', '');
    call('refresh_devices').then(function (r) {
      if (!r.ok) { addLog('error', r.error || 'refresh_devices failed'); return; }
      applyDevices(r);
      return call('selfcheck').then(function (c) {
        if (c.ok) {
          (c.lines || []).forEach(function (l) { addLog(/^(FAIL|ERR)/i.test(l) ? 'error' : /^WARN/i.test(l) ? 'warn' : 'info', l); });
          if (c.goggles_connected) setConn('connected', c.goggles_name);
          else { setConn('disconnected'); addLog('warn', 'No goggles found. Plug in the goggles via USB and try again.'); }
        } else addLog('error', c.error || 'selfcheck failed');
      });
    }).then(function () { S.busy = false; render(); }, function () { S.busy = false; render(); });
  }
  // CONTRACT-NOTE: the contract has no disconnect API. Disconnect = stop() if streaming, then UI-only
  // reset to "disconnected" (Connect Goggles re-detects via refresh_devices/selfcheck).
  function doDisconnect() {
    var p = ACTIVE[S.run] ? call('stop') : Promise.resolve({ ok: true });
    p.then(function () { S.goggles = null; setConn('disconnected'); text('statusText', 'Idle'); });
  }
  function doStart() {
    var settings = gather();
    S.busy = true; setRun('starting'); text('statusText', 'Starting...'); resetStats();
    call('start', [settings]).then(function (r) {
      if (!r.ok) {
        S.busy = false; setRun('idle');
        addLog('error', 'Start failed: ' + (r.error || 'unknown'));
        text('statusText', 'Start failed');
      } else { S.busy = false; render(); }
    });
  }
  function doStop() {
    setRun('stopping'); text('statusText', 'Stopping...');
    call('stop').then(function (r) {
      if (!r.ok) addLog('error', 'Stop failed: ' + (r.error || 'unknown'));
    });
  }

  function init() {
    $('btnConnect').onclick = doConnect;
    $('btnDisconnect').onclick = doDisconnect;
    $('btnStart').onclick = doStart;
    $('btnStop').onclick = doStop;
    $('btnClear').onclick = function () { $('log').innerHTML = ''; };
    populate({});
    render();
    call('get_init').then(function (r) {
      if (r && r.ok) populate(r); else addLog('error', 'get_init failed: ' + ((r && r.error) || 'no response'));
      return call('selfcheck');
    }).then(function (c) {
      if (c && c.ok) {
        if (c.ffmpeg === false) addLog('warn', 'ffmpeg not found');
        if (c.adb === false) addLog('warn', 'adb not found');
        if (c.receiver === false) addLog('warn', 'receiver APK not found');
        if (c.goggles_connected) setConn('connected', c.goggles_name);
        else if (S.conn !== 'detecting') setConn('disconnected');
      }
      if (window.app.ready) try { window.app.ready(); } catch (e) {}
    });
  }
  window.app._debugState = function () { return { conn: S.conn, run: S.run }; };

  function boot() { if (api()) init(); else window.addEventListener('pywebviewready', init, { once: true }); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
