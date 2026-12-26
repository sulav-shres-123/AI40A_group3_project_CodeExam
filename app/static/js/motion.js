/* CodeExam motion: the dotted character field, the python boards and the exam card.
 *
 * Loaded once from base.html on every page. Everything it draws is decoration on an aria-hidden canvas:
 * the page reads and works the same without it, and without script nothing is drawn. It pauses off screen
 * and in hidden tabs, shows one still frame under prefers-reduced-motion, and never runs during an exam:
 * in the exam workspace only practice, homework and practice sets (".workspace.is-practice") get motion.
 *
 * Hosts are plain markup:
 *   .field-host[data-field="right|bottom|top|fill"]  a field of characters behind the host's content
 *     data-calm             a quieter field inside the app (page heads, error pages)
 *     data-motion="…"       the pattern: tests, rings, tide, slope, cursor, scan, contour, snake, tick,
 *                           clock, needles, words or water (heads without one get their role's pattern:
 *                           students the tide, teachers the slope, admins contour lines)
 *     data-field-cell="s"   small cells, for panels; data-field-scale shrinks the pattern
 *     data-once="6"         play for that many seconds, then hold the last frame
 *     data-running          an exam clock that sweeps (an attempt is under way)
 *     [data-field-clear]    words the field must stay clear of
 *     [data-field-center]   where the ripples start (a results strip: one pulse per test)
 *     [data-field-stop]     the field ends before this (a head's button)
 *     [data-field-target]   where the needles point when the pointer is away
 *   .empty                  students: a quiet field beside the message; teachers and admins: a python asleep
 *   .skeleton, .hint-out, .py-line[data-py]   the practice workspace's boards (loading, a hint, tests)
 *   .feature                the dark exam card: the countdown in characters, the window as a python
 * Elements added later by the pages' own scripts get the same treatment.
 */
(function () {
  "use strict";

  var workspace = document.querySelector(".workspace");
  if (workspace && !workspace.classList.contains("is-practice")) return;   // an exam: nothing moves
  if (!window.requestAnimationFrame || !document.createElement("canvas").getContext) return;

  var motionOK = !workspace || workspace.classList.contains("is-practice");
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var role = document.body.getAttribute("data-role") || "";
  var staff = role === "teacher" || role === "admin";
  var ROLE_MOTION = { student: "tide", teacher: "slope", admin: "contour" };
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  // the element itself when it matches, then every match inside it
  function pick(root, sel) {
    var a = root.matches && root.matches(sel) ? [root] : [];
    return a.concat($$(sel, root));
  }
  var started = typeof WeakSet === "function" ? new WeakSet() : { has: function (e) { return !!e.__motion; }, add: function (e) { e.__motion = 1; } };

  // ---------- the ASCII field: raw characters drift on the far side of the words and resolve into ordered marks ----------
  // 8 by 16 cells, 30 frames a second, a lens under the pointer, paused off screen; under reduced motion one still frame
  var RAMP = ' .:-=+*#%@';
  function smooth(a, b, x) { var t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); }
  var motion = 'water', fieldRedraws = [];
  var WORDS = [['def solve(n):', 92, 3], ['for i in range(n):', 120, 5], ['return True', 160, 9], ['while', 84, 27], ['import sys', 158, 15], ['if not x:', 90, 32], ['len(s)', 162, 21], ['print(ans)', 158, 27], ['input()', 130, 33], ['sorted(a)', 98, 6], ['else:', 168, 6], ['break', 88, 24], ['lambda x: x', 104, 34], ['[::-1]', 161, 31], ['try:', 112, 11], ['class Exam:', 96, 14], ['yield x', 128, 17], ['max(scores)', 112, 22], ['and', 140, 12], ['str(n)', 136, 25]];
  var GLY = 'abcdefghijklmnopqrstuvwxyz_()[]:=.0123', TAU = Math.PI * 2;
  function hash2(a, b) { var s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); }
  function noise2(x, y) {
    var i = Math.floor(x), j = Math.floor(y), u = smooth(0, 1, x - i), v = smooth(0, 1, y - j);
    return (hash2(i, j) * (1 - u) + hash2(i + 1, j) * u) * (1 - v) + (hash2(i, j + 1) * (1 - u) + hash2(i + 1, j + 1) * u) * v;
  }
  // the tick: two boxes swung about a vertical axis, measured by signed distance
  function tickDist(px, py, pz, ph) {
    var ca = Math.cos(ph), sa = Math.sin(ph), X = (px - 1050) * ca + pz * sa + 1050, Z = -(px - 1050) * sa + pz * ca, m = 1e9;
    var segs = [[738, 392, 900, 520], [900, 520, 1352, 78]];
    for (var s = 0; s < 2; s++) {
      var ax = segs[s][0], ay = segs[s][1], vx = segs[s][2] - ax, vy = segs[s][3] - ay, l = Math.sqrt(vx * vx + vy * vy);
      var hh = ((X - ax) * vx + (py - ay) * vy) / l, q = ((X - ax) * vy - (py - ay) * vx) / l;
      var e = Math.abs(hh - l / 2) - l / 2 - 26, f = Math.abs(q) - 30, g = Math.abs(Z) - 42;
      var ex = Math.max(e, 0), fx = Math.max(f, 0), gz = Math.max(g, 0);
      m = Math.min(m, Math.sqrt(ex * ex + fx * fx + gz * gz) + Math.min(Math.max(e, f, g), 0));
    }
    return m;
  }
  function startField(host) {
    if (started.has(host)) return; started.add(host);
    var cv = document.createElement('canvas');
    var ctx = cv.getContext && cv.getContext('2d');
    if (!ctx) return;
    cv.className = 'field'; cv.setAttribute('aria-hidden', 'true');
    host.insertBefore(cv, host.firstChild);
    host.classList.add('field-on');
    var cs = getComputedStyle(document.documentElement);
    var tints = ['--glyph-1', '--glyph-2', '--glyph-3', '--glyph-4', '--glyph-5'].map(function (n) { return cs.getPropertyValue(n).trim(); });
    // a host may name its own pattern (data-motion), use small cells (data-field-cell="s") for panels,
    // scale the pattern down (data-field-scale), and play it once then hold its last frame (data-once, seconds)
    var own = host.dataset.motion || '', once = parseFloat(host.dataset.once) || 0, sc = parseFloat(host.dataset.fieldScale) || 1;
    var small = host.dataset.fieldCell === 's', fill = host.dataset.field === 'fill';
    // panels and the quiet bands in the app lay words on their own cells; the landing keeps the canvas's grid
    var grid = fill || ('calm' in host.dataset && host.dataset.field === 'right');
    var font = (small ? '10px ' : '12px ') + cs.getPropertyValue('--font-code').trim();
    var hang = host.dataset.field === 'top', zl = 0, zr = 1, stop = 1.02, calm = host.hasAttribute('data-calm'), ox = 0, oy = 0, lt = 0.3;
    var SLANT = 0.2, CW = small ? 6 : 8, CH = small ? 12 : 16, w = 0, h = 0, cols = 0, rows = 0, lens = null, on = false, last = 0, raf = 0, clock = 0, start = 0.38;
    // per-host state for the motions: an eased follow point, the water grid, the words on show, the tick's swing
    var gx = 0, gy = 0, gSet = false, wat = null, watP = null, watKey = '', dropN = -1, lastDrop = null, wordMap = null, ph = 0;
    // panels: soft holes under their words; needles: where they point when the pointer is away; tests: one letter per test, p or f
    var holes = [], tgx = -1, tgy = -1, tpat = 'pfpp', spin0 = -1, held = false;
    // inside the exam workspace nothing moves during an exam: only practice and homework get motion
    function gated() { return !!host.closest('.ws') && !motionOK; }
    function size() {
      var r = host.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = r.width; h = r.height; cols = Math.ceil(w / CW); rows = Math.ceil(h / CH);
      // the field begins just past the words it must not sit under (data-field-clear), so it fills the rest of the band
      // across the band it starts past the right edge of those words; down the panel, past their foot
      var clear = host.querySelector('[data-field-clear]'), cr = clear && clear.getBoundingClientRect();
      holes = $$('[data-field-clear]', host).map(function (el) { return el.getBoundingClientRect(); }).filter(function (b) { return b.width; })
        .map(function (b) { return { l: b.left - r.left, r: b.right - r.left, t: b.top - r.top, b: b.bottom - r.top }; });
      // across a band the field may also have to end before something on its right (data-field-stop: the page's buttons)
      // on the public pages the field ripples out from one point: the centre of the first visible data-field-center, else right of centre
      var mid = $$('[data-field-center]', host).filter(function (el) { return el.getBoundingClientRect().width; })[0], mr = mid && mid.getBoundingClientRect();
      if (mr && mr.width) { ox = mr.left - r.left + mr.width / 2; oy = mr.top - r.top + mr.height / 2; }
      else if (fill) { ox = w * 0.5; oy = h * 0.5; } else { ox = w * 0.78; oy = h * 0.5; }
      // a results strip says how many tests there were and which failed: one pulse each, failures in dots
      if (mid && mid.children.length) tpat = [].map.call(mid.children, function (i) { return i.classList.contains('f') ? 'f' : 'p'; }).join('');
      var tg = host.querySelector('[data-field-target]'), tr = tg && tg.getBoundingClientRect();
      if (tr && tr.width) { tgx = tr.left - r.left + tr.width / 2; tgy = tr.top - r.top + tr.height / 2; } else { tgx = -1; }
      // the ripple reaches into the words on a slant: at the top as far as their middle, at the foot only to their end
      lt = cr && cr.width && w ? (cr.left - r.left + cr.width * 0.5) / w : 0.3;
      var halt = host.querySelector('[data-field-stop]'), hr = halt && halt.getBoundingClientRect();
      stop = hr && hr.width && w ? (hr.left - r.left - 24) / w : 1.02;
      var down = !hang && !fill && (host.dataset.field === 'bottom' || w < 860);
      // hanging from the top: the hills stop short of the form's head; beside the form they may reach half way down
      if (hang) {
        if (cr && cr.height && w && h) { zl = (cr.left - r.left - 32) / w; zr = (cr.right - r.left + 32) / w; start = Math.max(0.06, (cr.top - r.top - 28) / h); }
        else { zl = 0; zr = 1; start = 0.2; }
      }
      // down a panel the top edge is a bevel rising to the right: its middle sits at half height,
      // lowered only as far as it takes to pass under the far corner of the words
      else if (cr && cr.height && w && h) start = down
        ? Math.min(0.9, Math.max(0.5, (cr.bottom - r.top + 24) / h + SLANT * ((cr.right - r.left) / w - 0.5)))
        : Math.min(0.6, (cr.right - r.left + 24) / w);
      else start = down ? 0.5 : 0.38;
      if (fill) start = 0;
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    // canvas frame → hero: the canvas drew its cards centred on (1013, 288); here that point is the centre of data-field-center,
    // and a panel draws the same picture smaller (sc)
    function hx(X) { return ox + (X - 1013) * sc; }
    function hy(Y) { return oy + (Y - 288) * sc; }
    // a panel's field: soft at its edges, and down to a trace under its words
    function fillBase(px, py) {
      var b = smooth(0, 20, Math.min(px, w - px, py, h - py));
      for (var k = 0; k < holes.length; k++) {
        var o = holes[k], dx = Math.max(o.l - px, 0, px - o.r), dy = Math.max(o.t - py, 0, py - o.b);
        b *= 0.08 + 0.92 * smooth(0, 18, Math.sqrt(dx * dx + dy * dy));
      }
      return b;
    }
    function watFlow() {
      var q = new Float32Array(cols * rows), H = wat, P = watP;
      for (var r = 0; r < rows; r++) for (var c = 0; c < cols; c++) {
        var i = r * cols + c, hi = H[i];
        var L = c > 0 ? H[i - 1] : hi, R = c < cols - 1 ? H[i + 1] : hi, U = r > 0 ? H[i - cols] : hi, D = r < rows - 1 ? H[i + cols] : hi;
        q[i] = (2 * hi - P[i] + 0.3 * (L + R - 2 * hi) + 0.075 * (U + D - 2 * hi)) * 0.986;
      }
      watP = wat; wat = q;
    }
    function watDrop(x, y, a) {
      for (var r = 0; r < rows; r++) for (var c = 0; c < cols; c++) {
        var dx = c * CW + CW / 2 - x, dy = r * CH + CH / 2 - y, dd = Math.sqrt(dx * dx + dy * dy);
        if (dd < 70) wat[r * cols + c] += a * Math.exp(-dd * dd / 420);
      }
    }
    // once a frame, before the cells: ease the follow point, step the water, pick the words on show, swing the tick
    function prep(motion, ts) {
      if (motion === 'cursor' || motion === 'needles') {
        var tx, ty;
        if (lens) { tx = lens.x; ty = lens.y; }
        else if (motion === 'cursor') { tx = hx(1330); ty = hy(250); }
        // when the pointer is away the needles point at the page's way out (data-field-target), drifting a little
        else if (tgx >= 0) { tx = tgx + 14 * Math.cos(ts * 0.6); ty = tgy + 8 * Math.sin(ts * 0.45); }
        else { tx = hx(1310 + 60 * Math.cos(ts * 0.5)); ty = hy(260 + 150 * Math.sin(ts * 0.37)); }
        if (!gSet) { gx = tx; gy = ty; gSet = true; }
        var k = motion === 'cursor' ? 0.14 : 0.09;
        gx += (tx - gx) * k; gy += (ty - gy) * k;
      } else if (motion === 'water' && calm) {
        // inside the app the water only moves when something happens: a new event (fieldPulse) or the pointer
        var key0 = cols + 'x' + rows;
        if (!wat || watKey !== key0) { watKey = key0; wat = new Float32Array(cols * rows); watP = new Float32Array(cols * rows); watDrop(ox, oy, 1.6); for (var n0 = 0; n0 < 12; n0++) watFlow(); }
        if (reduce) return;
        if (lens && (!lastDrop || lastDrop.x !== lens.x || lastDrop.y !== lens.y)) { watDrop(lens.x, lens.y, 0.45); lastDrop = { x: lens.x, y: lens.y }; }
        watFlow();
      } else if (motion === 'water') {
        var key = cols + 'x' + rows;
        if (!wat || watKey !== key) {
          watKey = key; wat = new Float32Array(cols * rows); watP = new Float32Array(cols * rows); dropN = -1;
          watDrop(hx(1310), hy(210), 2.2);
          for (var n = 0; n < 26; n++) watFlow();
        }
        if (reduce) return;
        if (lens && (!lastDrop || lastDrop.x !== lens.x || lastDrop.y !== lens.y)) { watDrop(lens.x, lens.y, 0.55); lastDrop = { x: lens.x, y: lens.y }; }
        var spot = Math.floor(ts / 2.6);
        if (spot !== dropN) { dropN = spot; var s = [[1330, 420], [800, 450], [1190, 100], [760, 70], [1340, 180]][spot % 5]; watDrop(hx(s[0]), hy(s[1]), 2.2); }
        watFlow(); watFlow();
      } else if (motion === 'words') {
        wordMap = {};
        WORDS.forEach(function (wd, i) {
          var p = (ts * 0.16 + i * 0.381) % 1, a = Math.min(smooth(0, 0.16, p), 1 - smooth(0.42, 0.62, p));
          // on a panel each word keeps its place in proportion but sits on the panel's own cells, letters side by side
          // in a calm band they stay in the open stretch between the heading's words and the buttons
          var c0 = fill ? 0 : Math.ceil(start * cols) + 2, c1 = fill ? cols : Math.floor(Math.min(stop, 1) * cols) - 1;
          var wr = grid ? Math.round((wd[2] - 3) * (rows - 1) / 31) : wd[2], wc = grid ? c0 + Math.round((wd[1] - 84) * Math.max(0, c1 - c0 - 16) / 96) : wd[1];
          if (a <= 0.02) return;
          // two words never run into each other: one that would touch a word already placed waits for its next turn
          if (grid) for (var k1 = -1; k1 <= wd[0].length; k1++) if (wordMap[wr + ',' + (wc + k1)]) return;
          for (var k2 = 0; k2 < wd[0].length; k2++) wordMap[wr + ',' + (wc + k2)] = [wd[0].charAt(k2), a];
        });
      // played once (a confirmation) the tick swings in from the side and settles facing you; otherwise it rocks
      } else if (motion === 'tick') ph = once ? 1.5 * Math.exp(-ts * 0.75) * Math.cos(ts * 2.3) : 0.72 * Math.sin(ts * 0.55);
    }
    // the exam clock. On the instructions panel it keeps the page's promise: it stands still until an attempt is running,
    // and turns once when the student ticks "I have read the instructions". Anywhere else it simply sweeps
    function clockAngle(ts) {
      var a = 0;
      if (!fill) a = ts / 12 * TAU;
      else if (host.hasAttribute('data-running')) a = (0.363 + ts / 60) * TAU;
      if (spin0 >= 0) a += TAU * smooth(0, 1, (ts - spin0) / 1.4);
      return a;
    }
    // one cell's strength on the canvas's 0..9 scale, or [strength, glyph]; u is how far the cell sits past the slanted edge
    // endX is where the field ends on the right (the page's buttons, inside the app)
    function motionValue(mode, px, py, cx, cy, ts, u, raw, slantX, endX) {
      // X, Y: the cell in the canvas's own frame; on a smaller panel one canvas pixel covers less (sc), so thin marks get wider (q)
      var X = (px - ox) / sc + 1013, Y = (py - oy) / sc + 288, q0 = 1 / sc, v, n, dd, i;
      switch (mode) {
        case 'tests': {
          // one pulse per test; a test that failed is drawn in dots
          dd = Math.sqrt((X - 1013) * (X - 1013) * 0.64 + (Y - 288) * (Y - 288));
          var pp = once ? ts : ts % 8; v = 2.2 * Math.exp(-dd / 240);
          for (i = 0; i < tpat.length; i++) {
            var a = pp - 0.4 - i * 0.75; if (a < 0) continue;
            var q = (dd - a * 210) / (26 * Math.sqrt(q0)), wv = Math.exp(-q * q) * Math.exp(-dd / 600) * 7.6;
            // a failed test is a broken ring: every other cell, so it still reads at a glance
            if (tpat.charAt(i) === 'f') { if ((cx + cy) % 2 === 0) v = Math.max(v, wv * 0.8); } else v = Math.max(v, wv);
          }
          return Math.max(v, 0.9 + 0.9 * raw);
        }
        case 'rings': {
          var rx = px - ox, ry = py - oy, rr = Math.sqrt(rx * rx + ry * ry), ring = 0.5 + 0.5 * Math.sin(rr * 0.05 - ts * 3);
          return 9 * (0.08 + 0.56 * ring * ring * ring + 0.1 * raw);
        }
        case 'tide': {
          // the slanted edge itself comes in and out like water
          var e = 30 + 34 * Math.sin(py * 0.011 + ts * 0.38) + 20 * Math.sin(py * 0.026 - ts * 0.27);
          n = noise2(px * 0.018 - ts * 0.12, py * 0.012 + ts * 0.05);
          // full strength along the moving edge, then it thins towards the cards so it never turns into a solid block
          return Math.pow(smooth(0, 210, u - e), 0.8) * (3.4 + 4.4 * n) * (1 - 0.6 * smooth(140, 520, u - e));
        }
        case 'slope': {
          var fx = u / Math.max(1, endX - slantX), lift = smooth(0, 0.15, fx);
          var top = h * 0.95 * Math.pow(smooth(0, 1, fx), 1.05) + (26 * Math.sin(px * 0.013 - ts * 0.34) + 12 * Math.sin(px * 0.031 + ts * 0.26)) * lift;
          dd = py - (h - top);
          if (dd < 0) return 0;
          n = noise2(px * 0.014 - ts * 0.1, py * 0.022);
          // it darkens with depth over 60% of the host's height, so a short band reaches full depth as the hero does
          return 1 + smooth(0, Math.max(80, h * 0.6), dd) * 4.6 + (n - 0.42) * 5 * smooth(10, Math.min(120, h * 0.4), dd);
        }
        case 'cursor': {
          n = noise2(px * 0.02, py * 0.03);
          var gdx = px - gx, gdy = py - gy;
          return 0.7 + 1.5 * n + Math.exp(-(gdx * gdx + gdy * gdy) / 11000) * (4 + 4.5 * n);
        }
        case 'scan': {
          // a bar sweeps from the slant to the right; behind it the noise is sorted into neat marks
          // the pass takes as long as the field is wide, then waits a moment and starts again
          var per = Math.max(2.4, (endX - slantX + 80) / 340 + 0.9);
          var s0 = slantX - 40 + Math.max(0, ts % per - 0.5) * 340, b = Math.exp(-Math.pow((px - s0) / 20, 2)) * 9;
          if (px > s0) return Math.max(b, 0.6 + 1.7 * hash2(cx, cy));
          var tidy = cx % 3 === 2 || cy % 4 === 3 ? 0 : 2.2 + 3.6 * noise2(px * 0.008, py * 0.01);
          return Math.max(b, tidy);
        }
        case 'contour': {
          var f = function (A, B) { return 2.6 * Math.sin(A * 0.0043 + 1.1 + ts * 0.09) + 1.9 * Math.sin(B * 0.0085 - ts * 0.07 + A * 0.0031) + 0.9 * Math.sin((A - B) * 0.0062 + ts * 0.05); };
          var p1 = f(X - 4, Y - 8), q1 = f(X + 4, Y - 8), u1 = f(X - 4, Y + 8), w1 = f(X + 4, Y + 8);
          var lo = Math.floor(Math.min(p1, q1, u1, w1)), k = Math.floor(Math.max(p1, q1, u1, w1));
          if (lo === k) return 0;
          var m = (w1 + q1 - p1 - u1) / (u1 + w1 - p1 - q1 || 1e-6), sm = Math.abs(m);
          return [k % 3 === 0 ? 7 : 4.4, sm < 0.35 ? '-' : sm > 2.8 ? '|' : m > 0 ? '/' : '\\'];
        }
        case 'snake': {
          var cxs = 1012, cys = 290, ex = 338, ey = 226, th = Math.atan2((Y - cys) / ey, (X - cxs) / ex), r0 = Math.sqrt(Math.pow((X - cxs) / ex, 2) + Math.pow((Y - cys) / ey, 2));
          var R = Math.sqrt(Math.pow(ex * Math.cos(th), 2) + Math.pow(ey * Math.sin(th), 2));
          var off = (r0 - 1 - 0.085 * Math.sin(th * 8)) * R, d = Math.abs(off), uu = (((ts * 0.2 - 0.6 - th) % TAU) + TAU) % TAU, sl = uu * R, far = 1.1;
          if (TAU - uu < 0.13 && d < 9 && Math.sin(ts * 5) > 0.2) return [8, '~'];
          if (uu > 4.3) return far;
          var wd = sl < 62 ? 13 + 13 * Math.sin(Math.min(1, sl / 48) * Math.PI * 0.62) : (17 + 8 * Math.sin(Math.min(1, uu / 3) * Math.PI)) * smooth(4.3, 2.6, uu);
          if (d > wd + 7) return far;
          if (d > wd) return 0;
          if (sl > 20 && sl < 36 && off > 5 && off < 19) return sl > 26 && sl < 33 ? [9, '@'] : 0;
          var sa = Math.sin(sl * 0.16 + off * 0.17), sb = Math.sin(sl * 0.16 - off * 0.17);
          return sl < 55 ? 7 : sa * sb > 0.12 ? 8.4 : 3.2 + (1 - d / wd) * 2.4;
        }
        case 'tick': {
          if (X < 650 || X > 1420 || Y < 20 || Y > 580) return 1.1;
          var z = -330, dz = 0;
          for (i = 0; i < 26; i++) { dz = tickDist(X, Y, z, ph); if (dz < 1.5) break; z += dz; if (z > 330) return 1.1; }
          if (dz > 4) return 1.1;
          var nx = tickDist(X + 2, Y, z, ph) - tickDist(X - 2, Y, z, ph), ny = tickDist(X, Y + 2, z, ph) - tickDist(X, Y - 2, z, ph), nz = tickDist(X, Y, z + 2, ph) - tickDist(X, Y, z - 2, ph);
          var nl = Math.sqrt(nx * nx + ny * ny + nz * nz) || 1;
          return 2.6 + 6.2 * Math.max(0, (nx * 0.72 - ny * 0.42 - nz * 0.4) / nl) + 3 * Math.max(0, -nz / nl);
        }
        case 'clock': {
          var cdx = X - 1030, cdy = Y - 288, c0 = Math.sqrt(cdx * cdx + cdy * cdy);
          if (c0 > 276) return 1.1 * smooth(276, 330, c0);
          var ang = (Math.atan2(cdx, -cdy) + TAU) % TAU, mn = ang / TAU * 60, near = Math.abs(mn - Math.round(mn)) * TAU / 60 * c0, five = Math.round(mn) % 5 === 0;
          var hand = (clockAngle(ts) % TAU + TAU) % TAU, hu = ((hand - ang) % TAU + TAU) % TAU;
          v = 0;
          // on a small dial the minute marks and the hand are widened so they still land on whole cells
          var thick = Math.max(1, q0 * 0.7);
          if (c0 > (five ? 222 : 250) - Math.max(0, 6 * q0 - 6) && near < (five ? 6 : 4.2) * thick) v = five ? 7 : 4;
          if (c0 > 60 && c0 < 246) v = Math.max(v, 7.6 * Math.pow(Math.max(0, 1 - hu / 2.1), 1.7));
          if (c0 < 262 && Math.min(hu, TAU - hu) * c0 < 5.5 * thick) v = 9;
          return v;
        }
        case 'needles': {
          if (cx % 2) return 0;
          var ndx = px - gx, ndy = py - gy; dd = Math.sqrt(ndx * ndx + ndy * ndy);
          var an = Math.atan2(ndy, ndx) + (noise2(px * 0.01 + ts * 0.12, py * 0.012) - 0.5) * 1.5 * smooth(60, 420, dd);
          var kk = ((Math.round(an / (Math.PI / 4)) % 4) + 4) % 4;
          return dd < 13 ? [9, 'o'] : [2.4 + 6.4 * Math.exp(-dd / (150 * sc)), '-\\|/'.charAt(kk)];
        }
        case 'words': {
          // a short band shows a few rows of the canvas's 36, spread out, so its words still come and go
          var dr = grid ? cy : rows < 30 ? Math.floor(cy * 36 / rows) : Math.round((Y - 8) / 16), dc = grid ? cx : Math.round((X - 4) / 8), wm = wordMap && wordMap[dr + ',' + dc];
          if (wm && (grid || hash2(dc, dr + 9) < wm[1] * 1.15)) return [3 + 6 * wm[1], wm[0]];
          if (wordMap && (wordMap[dr + ',' + (dc - 1)] || wordMap[dr + ',' + (dc + 1)])) return 0;
          var nn = Math.floor(ts * 0.35 + hash2(cy, cx) * 40), hv = hash2(cx + nn * 3, cy);
          // on a small panel stray letters beside real code read as typos, so the ground there is dots
          if (grid) return hv < 0.35 ? [1.1 + 1.2 * noise2(px * 0.012, py * 0.014), hv < 0.12 ? ':' : '.'] : 0;
          return hv < 0.5 ? [1.1 + 1.5 * noise2(px * 0.012, py * 0.014), GLY.charAt(Math.floor(hv * 2 * GLY.length))] : 0;
        }
        case 'water': {
          var wv2 = wat ? wat[cy * cols + cx] : 0;
          return 0.75 + Math.min(8, Math.abs(wv2) * 7) * (wv2 > 0 ? 1 : 0.55);
        }
      }
      return 0;
    }
    function draw(t) {
      ctx.clearRect(0, 0, w, h);
      if (!cols || !rows) return;
      if (gated()) return;
      ctx.font = font; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      var down = !hang && !fill && (host.dataset.field === 'bottom' || w < 860);
      var ripple = !down && !hang && !calm && !fill;
      // under reduced motion every field shows one still frame, chosen where each motion reads best
      var ts = reduce ? 6.5 : t / 1000;
      // the landing draws moving water unless it names its own pattern; every other host draws the pattern it names
      var mode = ripple ? (own || motion) : own;
      if (mode) prep(mode, ts);
      var appMode = calm && !down && !hang ? mode : '';
      // a clock or a tick has its own outline, so the calm fade at top and bottom would only cut it
      var shaped = mode === 'clock' || mode === 'tick';
      var lensR = Math.min(110, Math.max(48, h * 0.7));
      var buckets = [[], [], [], [], []];
      for (var cy = 0; cy < rows; cy++) {
        for (var cx = 0; cx < cols; cx++) {
          var px = cx * CW + CW / 2, py = cy * CH + CH / 2;
          var p = (down || hang) ? py / h : px / w, base;
          if (hang) {
            // hills hanging from the top edge: deepest at the outer edge, a smaller one on the near edge,
            // shallow over the form; the outline drifts a little and nothing is drawn below it
            var x = px / w, a = (x - 0.88) / 0.2, b = (x - 0.08) / 0.16;
            var dep = 0.2 + 0.32 * Math.exp(-a * a) + 0.22 * Math.exp(-b * b) + 0.02 * Math.sin(x * 7 + t * 0.0004);
            var over = smooth(zl - 0.05, zl, x) * (1 - smooth(zr, zr + 0.05, x));
            var crest = Math.min(dep, start + (0.56 - start) * (1 - over));
            if (p > crest) continue;
            base = smooth(-0.04, 0.3, (crest - p) / 0.55);
          } else if (down) {
            // a clean diagonal cut: nothing above the edge, not even under the lens
            var edge = start + SLANT * (0.5 - px / w);
            if (p < edge) continue;
            base = 0.45 + 0.55 * smooth(edge, edge + 0.2, p);
          } else if (fill) {
            // a panel: the whole of it, soft at the edges, a trace under its words
            base = fillBase(px, py);
            if (base < 0.02 && !lens) continue;
          } else if (ripple) {
            // the slanted left edge: nothing left of it but the pointer's glow, then a short ramp
            var slant = lt + (start - lt) * (py / h);
            if (p < slant && !lens) continue;
            base = p < slant ? 0 : smooth(slant, slant + 0.05, p) * (1 - smooth(stop - 0.1, stop, p));
          } else {
            base = smooth(start, start + 0.14, p) * (1 - smooth(stop - 0.1, stop, p));
            // inside the app the field has no hard top or bottom: it fades in from both, and stays lighter
            // the slope rests on the foot of the band, so its foot only half fades
            if (calm) base *= shaped ? 0.78 : 0.78 * smooth(0, 0.34, py / h) * (1 - (appMode === 'slope' ? 0.5 : 1) * smooth(0.8, 1, py / h));
            if (base <= 0 && !lens) continue;
          }
          var raw = 0.5 + 0.32 * Math.sin(cx * 0.29 + t * 0.0009) * Math.cos(cy * 0.53 - t * 0.0007) + 0.18 * Math.sin((cx + cy * 2) * 0.11 + t * 0.0005);
          var bx = Math.floor(cx / 3), by = Math.floor(cy / 4);
          var mark = (cx % 3 < 2 && cy % 4 < 3) ? ((((bx * 73856093) ^ (by * 19349663)) & 7) === 0 ? 0.45 : 0.95) : 0.04;
          // across the landing band the field settles into paired test marks soon after it starts; the wave still moves through it
          var r = hang ? 1 - smooth(0.03, 0.14, p) : down ? smooth(0.72, 0.96, p) : 0.82 * smooth(start, start + 0.28, p);
          var d, glyph = '';
          if (ripple) {
            // the chosen landing motion, inside the slant: it fills everything right of the edge, words' half included
            var sx = slant * w, mv = base > 0 ? motionValue(motion, px, py, cx, cy, ts, px - sx, raw, sx, w) : 0;
            if (typeof mv !== 'number') { glyph = mv[1]; mv = mv[0]; }
            // the same strength everywhere inside the slant, the part beside the words included: no seam where the words end
            d = base * Math.max(0, mv) / 9;
          } else if (mode) {
            // inside the app, in panels and on the error pages each host draws its own pattern, lighter than the landing
            // the slope reaches its top before the fade in front of the page's buttons
            var ax = appMode ? start * w : 0, ex = appMode ? (Math.min(stop, 1) - (mode === 'slope' ? 0.1 : 0)) * w : w;
            var mv2 = base > 0 ? motionValue(mode, px, py, cx, cy, ts, px - ax, raw, ax, ex) : 0;
            if (typeof mv2 !== 'number') { glyph = mv2[1]; mv2 = mv2[0]; }
            d = base * (mode === 'contour' ? 0.85 : down ? 0.9 : fill ? 0.95 : 1.05) * Math.max(0, mv2) / 9;
          } else d = base * (raw * (1 - r) + mark * r);
          // the first rows under the cut are kept firm, so the slant reads as an edge, not a fade
          if (down && p < edge + 0.05) d = Math.max(d, 0.34);
          if (lens) {
            var dx = px - lens.x, dy = py - lens.y, dist = Math.sqrt(dx * dx + dy * dy);
            if (dist < lensR) d += (1 - dist / lensR) * 0.55 * Math.max(base, 0.2);
          }
          var i = Math.round(Math.min(1, d) * (RAMP.length - 1));
          if (i < 1) continue;
          buckets[d < 0.24 ? 0 : d < 0.42 ? 1 : d < 0.6 ? 2 : d < 0.8 ? 3 : 4].push(glyph || RAMP.charAt(i), px, py);
        }
      }
      buckets.forEach(function (b, k) {
        ctx.fillStyle = tints[k];
        for (var j = 0; j < b.length; j += 3) ctx.fillText(b[j], b[j + 1], b[j + 2]);
      });
    }
    function frame(now) {
      raf = 0;
      if (!on) return;
      // inside the app (data-calm) the field moves at under half speed: texture, not a show
      if (now - last >= 33) { clock += Math.min(now - last, 66) * (calm ? 0.45 : 1); last = now; draw(clock); }
      // a moment that plays once (a result landing, a confirmation) holds its last frame
      if (once && clock >= once * 1000) { held = true; pause(); return; }
      raf = requestAnimationFrame(frame);
    }
    function play() { if (on || reduce || held) return; on = true; last = performance.now(); raf = requestAnimationFrame(frame); }
    function pause() { on = false; if (raf) cancelAnimationFrame(raf); raf = 0; }
    function show() {
      if (gated()) { pause(); ctx.clearRect(0, 0, cv.width, cv.height); return; }
      // a moment that plays once starts again each time it comes into view
      if (once) { clock = 0; held = false; }
      spin0 = -1;
      size(); draw(clock); play();
    }
    // things that happen on the page can move the field: a new event drops into the water, a ticked box turns the clock
    host.fieldPulse = function () {
      if (!wat) return;
      var x = (start + (Math.min(stop, 1) - start) * (0.25 + 0.5 * Math.random())) * w, y = h * (0.3 + 0.4 * Math.random());
      watDrop(x, y, 2.4);
    };
    host.fieldSpin = function () { if (reduce) return; spin0 = clock / 1000; if (!on && host.offsetParent) play(); };
    if (!reduce) {
      host.addEventListener('pointermove', function (e) { var r = host.getBoundingClientRect(); lens = { x: e.clientX - r.left, y: e.clientY - r.top }; if (held) draw(clock); });
      host.addEventListener('pointerleave', function () { lens = null; });
    }
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) { es.forEach(function (en) { if (en.isIntersecting) show(); else pause(); }); }).observe(host);
    } else { show(); }
    if ('ResizeObserver' in window) new ResizeObserver(function () { if (host.offsetParent) { size(); draw(clock); } }).observe(host);
    fieldRedraws.push(function () { wat = null; gSet = false; if (host.offsetParent) { size(); draw(clock); } });
    document.addEventListener('visibilitychange', function () { if (document.hidden) pause(); else if (host.offsetParent) play(); });
  }

  // empty states carry a quiet field to the right of their message for students (never in the workspace);
  // teachers' and admins' empty states get the sleeping python instead, further down
  function fields(root) {
    if (!staff) pick(root, ".empty").forEach(function (el) {
      if (el.closest(".ws") || el.classList.contains("field-host")) return;
      var msg = el.querySelector("p:not(.empty-title)");
      el.classList.add("field-host"); el.setAttribute("data-field", "right"); el.setAttribute("data-calm", "");
      if (msg) msg.setAttribute("data-field-clear", "");
    });
    pick(root, '.field-host[data-calm][data-field="right"]').forEach(function (el) {
      if (!el.getAttribute("data-motion") && ROLE_MOTION[role]) el.setAttribute("data-motion", ROLE_MOTION[role]);
    });
    pick(root, ".field-host").forEach(startField);
  }

  // Practice workspace: two tests wait on the line (ready), the lines are made of characters (running, and every loading
  // state), the python has not left the start (a failed sample), the hint types itself once, the python stops at the gap
  // (no hint). Teachers and admins: the python sleeps on its line (empty), and stops at the gap in red or amber (an error,
  // a warning). One painter per canvas, 16 frames a second, paused off screen, one still frame under reduced motion;
  // inside the workspace they move only in practice and homework. Without script none of it is drawn
  var PYCS = getComputedStyle(document.documentElement), PYMONO = PYCS.getPropertyValue('--font-code').trim();
  var PYTONE = [0, 0, 0, 1, 1, 2, 2, 3, 3, 3, 4], PYSET = {};
  [['light', '--py-'], ['red', '--py-red-'], ['amber', '--py-amber-']].forEach(function (s) {
    PYSET[s[0]] = [1, 2, 3, 4, 5].map(function (n) { return PYCS.getPropertyValue(s[1] + n).trim(); });
  });
  // play for a while, then hold still; the time returned is how far the play has got
  function pyRest(t, play, hold) { var c = play + hold, n = Math.floor(t / c); return n * play + Math.min(play, t - n * c); }
  function pyPath(pts) {
    var L = [0], n = pts.length;
    for (var i = 1; i < n; i++) L.push(L[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    return { L: L[n - 1], at: function (s) {
      var a = 0, b = n - 1; while (b - a > 1) { var m = (a + b) >> 1; if (L[m] <= s) a = m; else b = m; }
      var k = (s - L[a]) / (L[b] - L[a] || 1), p = pts[a], q = pts[b]; return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k];
    } };
  }
  function pyLine(x0, x1, y) { return pyPath([[x0, y], [x1, y]]); }
  function pySpline(P) {
    var o = [];
    for (var i = 0; i < P.length - 1; i++) {
      var a = P[i - 1] || P[i], b = P[i], c = P[i + 1], d = P[i + 2] || c;
      for (var k = 0; k < 16; k++) { var u = k / 16; o.push([0, 1].map(function (j) { return 0.5 * (2 * b[j] + (c[j] - a[j]) * u + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * u * u + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * u * u * u); })); }
    }
    o.push(P[P.length - 1]); return o;
  }
  function PyPainter(w, h, cw, ch, fs, set) {
    this.w = w; this.h = h; this.cw = cw; this.ch = ch; this.fs = fs; this.set = set;
    this.cols = Math.ceil(w / cw); this.rows = Math.ceil(h / ch);
    var n = this.cols * this.rows; this.lv = new Float32Array(n); this.gl = new Array(n); this.st = new Array(n); this.own = new Float32Array(n); this.ds = new Float32Array(n); this.cov = [];
  }
  PyPainter.prototype = {
    clear: function () { this.lv.fill(0); this.own.fill(-1); this.cov = []; },
    cover: function (x, y, w, h, c) { this.cov.push([x, y, w, h, c]); },
    idx: function (x, y) { var c = Math.floor(x / this.cw), r = Math.floor(y / this.ch); return c < 0 || r < 0 || c >= this.cols || r >= this.rows ? -1 : r * this.cols + c; },
    put: function (x, y, lv, ch, set) { var i = this.idx(x, y); if (i >= 0) { this.lv[i] = lv; this.gl[i] = ch || ''; this.st[i] = set || this.set; } },
    each: function (f) {
      for (var r = 0; r < this.rows; r++) for (var c = 0; c < this.cols; c++) {
        var v = f((c + 0.5) * this.cw, (r + 0.5) * this.ch, c, r);
        if (v) { var i = r * this.cols + c; this.lv[i] = v; this.gl[i] = ''; this.st[i] = this.set; }
      }
    },
    track: function (path, from, to, every, lv, set) { for (var s = from; s <= to; s += every || 15) { var q = path.at(s); this.put(q[0], q[1], lv || 1.4, '.', set); } },
    mark: function (x, y, set) { var self = this; [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]].forEach(function (d) { self.put(x + d[0] * self.cw, y + d[1] * self.ch, 9, 'x', set); }); },
    // the python: a body that widens from the tail, waves, has an O for an eye and flicks a ~ tongue; asleep it has a - and breathes z's
    snake: function (o) {
      var self = this, path = o.path, t = o.t || 0, amp = o.amp === undefined ? 5 : o.amp, set = o.set || this.set, s0 = o.s0 || 0, s1 = o.s1, r = o.r || 8, len = s1 - s0, B = [], step = Math.max(1.6, r / 4);
      function at(s) {
        var q = path.at(s), a = path.at(s - 2), b = path.at(s + 2), d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, nx = -(b[1] - a[1]) / d, ny = (b[0] - a[0]) / d, u = s - s0;
        var wv = amp * Math.sin(u * 0.085 - t * 2.4) * smooth(0, 40, u) * smooth(-4, r * 4, s1 - s); return [q[0] + nx * wv, q[1] + ny * wv, nx, ny];
      }
      var br = 1 + (o.breathe || 0) * Math.sin(t * 1.7);
      for (var s = s0; s <= s1; s += step) {
        var q = at(s), u = s - s0, hd = s1 - s;
        B.push([q[0], q[1], q[2], q[3], hd < r * 2.9 ? r * (0.5 + 0.72 * Math.sin(Math.min(1, hd / (r * 2.2)) * 2.15)) : r * br * (0.34 + 0.62 * smooth(0, Math.min(90, len * 0.45), u)), u, hd]);
      }
      B.forEach(function (e) {
        var x = e[0], y = e[1], nx = e[2], ny = e[3], R = e[4], u = e[5], hd = e[6];
        var c0 = Math.max(0, Math.floor((x - R) / self.cw)), c1 = Math.min(self.cols - 1, Math.floor((x + R) / self.cw)), r0 = Math.max(0, Math.floor((y - R) / self.ch)), r1 = Math.min(self.rows - 1, Math.floor((y + R) / self.ch));
        for (var k = r0; k <= r1; k++) for (var c = c0; c <= c1; c++) {
          var i = k * self.cols + c, X = (c + 0.5) * self.cw - x, Y = (k + 0.5) * self.ch - y, d = Math.hypot(X, Y);
          if (d > R) continue;
          var other = self.own[i] >= 0 && Math.abs(self.own[i] - u) > r * 4;
          if (!other && self.own[i] >= 0 && self.ds[i] <= d) continue;
          var off = X * nx + Y * ny;
          self.own[i] = u; self.ds[i] = d; self.st[i] = set; self.gl[i] = '';
          self.lv[i] = hd < r * 2.7 ? 7.4 : Math.sin(u * 0.33 + off * 0.3) * Math.sin(u * 0.33 - off * 0.3) > 0.1 ? 8.4 : 4.4;
        }
      });
      var e = at(s1 - r * 1.05), sg = e[3] > 0 ? -1 : 1;
      this.put(e[0] + e[2] * sg * r * 0.38, e[1] + e[3] * sg * r * 0.38, 10, o.asleep ? '-' : 'O', set);
      if (!o.asleep && Math.sin(t * 4) > 0.1) for (var k2 = 0; k2 < 2; k2++) { var p2 = at(s1 + r * 0.3 + k2 * this.cw), i2 = this.idx(p2[0], p2[1]); if (i2 >= 0 && !this.lv[i2]) this.put(p2[0], p2[1], 8, '~', set); }
      if (o.asleep) for (var k3 = 0; k3 < 3; k3++) { var v = (t * 0.28 + k3 / 3) % 1, p3 = at(s1); this.put(p3[0] + 12 + v * 26 + 4 * Math.sin(v * 7), p3[1] - 10 - v * 34, 2.6 + 4 * Math.sin(v * Math.PI), v > 0.55 ? 'Z' : 'z', set); }
    },
    paint: function (g, dpr, draw, t) {
      this.clear(); draw(this, t);
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, this.w, this.h);
      this.cov.forEach(function (q) { g.fillStyle = q[4]; g.fillRect(q[0], q[1], q[2], q[3]); });
      g.font = '500 ' + this.fs + 'px ' + PYMONO; g.textBaseline = 'middle'; g.textAlign = 'left';
      var lay = {};
      for (var i = 0; i < this.lv.length; i++) {
        var k = this.lv[i]; if (!k) continue;
        k = k >= 10 ? 10 : Math.min(9, Math.round(k)); if (k < 1) continue;
        var col = PYSET[this.st[i]][PYTONE[k]]; (lay[col] = lay[col] || []).push(this.gl[i] || RAMP.charAt(Math.min(9, k)), i);
      }
      for (var col2 in lay) { g.fillStyle = col2; var a = lay[col2]; for (var n = 0; n < a.length; n += 2) g.fillText(a[n], (a[n + 1] % this.cols) * this.cw, (Math.floor(a[n + 1] / this.cols) + 0.5) * this.ch); }
    }
  };
  // one board on one host: o.box places the canvas inside the host (else it covers it), o.prep measures, o.draw paints a frame,
  // o.once gives a run time after which the board clears itself, o.on is a class the host wears while the board is drawn
  function pyStart(host, o) {
    if (started.has(host)) return; started.add(host);
    var cv = document.createElement('canvas'), g = cv.getContext && cv.getContext('2d');
    if (!g) return;
    cv.className = 'py-cv'; cv.setAttribute('aria-hidden', 'true'); host.classList.add('py-host'); host.appendChild(cv);
    var p = null, t = 0, last = 0, acc = 0, on = false, raf = 0, dpr = 1, ended = false, t0 = 0;
    function gated() { return !!host.closest('.ws') && !motionOK; }
    function blank() { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cv.width, cv.height); if (o.on) host.classList.remove(o.on); }
    function size() {
      var r = host.getBoundingClientRect(); p = null;
      if (!r.width || !r.height) return;
      var b = o.box ? o.box(r) : { x: 0, y: 0, w: r.width, h: r.height };
      if (!b || b.w < (o.min || 40) || b.h < 8) { cv.style.display = 'none'; return; }
      cv.style.display = '';
      if (o.box) { cv.style.left = b.x + 'px'; cv.style.top = b.y + 'px'; cv.style.width = b.w + 'px'; cv.style.height = b.h + 'px'; }
      dpr = Math.min(window.devicePixelRatio || 1, 2); cv.width = Math.round(b.w * dpr); cv.height = Math.round(b.h * dpr);
      p = new PyPainter(b.w, b.h, o.cw || 5, o.ch || 7, o.fs || 9, o.set || 'light');
      if (o.prep) o.prep(p, r, b);
    }
    function draw() {
      if (!p || ended) return;
      if (gated()) { pause(); blank(); return; }
      if (o.on) host.classList.add(o.on);
      p.paint(g, dpr, o.draw, t);
    }
    function step(now) {
      if (!on) return; raf = requestAnimationFrame(step);
      var dt = Math.min(0.1, (now - (last || now)) / 1000); last = now; t += dt; acc += dt;
      // a board that runs once keeps to the clock, so a slow frame rate cannot stretch it
      if (o.once) t = (performance.now() - t0) / 1000;
      if (acc < 1 / 16) return; acc = 0;
      if (o.once && p && t > o.once(p)) { ended = true; pause(); blank(); return; }
      draw();
    }
    function play() { if (on || reduce || ended || gated()) return; on = true; last = 0; raf = requestAnimationFrame(step); }
    function pause() { on = false; if (raf) cancelAnimationFrame(raf); raf = 0; }
    function show() {
      if (o.once) { t = 0; t0 = performance.now(); ended = reduce; }
      size(); if (ended) { blank(); return; }
      draw(); play();
    }
    if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { es.forEach(function (en) { if (en.isIntersecting) show(); else pause(); }); }).observe(host);
    else show();
    if ('ResizeObserver' in window) new ResizeObserver(function () { if (host.offsetParent && !ended) { size(); draw(); } }).observe(host);
    document.addEventListener('visibilitychange', function () { if (document.hidden) pause(); else if (host.offsetParent) play(); });
  }
  // the tests on show in a results strip, in order: p passed, f failed, '' not run
  function pyTests(scope) {
    var st = $$('.strip', scope).filter(function (s) { return s.getClientRects().length; })[0];
    return st ? [].filter.call(st.children, function (i) { return i.getClientRects().length; })
      .map(function (i) { return i.classList.contains('f') ? 'f' : i.classList.contains('p') ? 'p' : ''; }) : [];
  }
  // where test k of n sits along a line: the last at its end, the others closing up behind it (0.6 of the way for two)
  function pyAt(k, n) { return n < 2 ? 1 : 1 - 0.4 * (n - 1 - k) / (n - 1); }

  // the dark exam card, as canvas board D14: the countdown is made of characters (D4) that water runs through,
  // and the exam window is a python (D11) that has eaten the time already gone, with the days still to come ahead of it.
  // A drop lands on the countdown every 3 seconds; the pointer leaves small ripples anywhere on the card
  function inkCard(card) {
    if (started.has(card)) return; started.add(card);
    var figEl = card.querySelector('.figure'), barEl = null;
    if (!figEl) return;
    var cs = getComputedStyle(document.documentElement), mono = cs.getPropertyValue('--font-code').trim();
    var TONE = [0, 0, 0, 1, 1, 2, 2, 3, 3, 3], INK = [1, 2, 3, 4].map(function (k) { return cs.getPropertyValue('--ink-glyph-' + k).trim(); });
    // drop points, measured from the countdown's top left corner as on the board
    var DROPS = [[56, 33], [306, 43], [176, 23]];
    var parts = [], t = 0, last = 0, acc = 0, n = 0, mx = null, on = false, raf = 0, C = 0, M = 0, hgt = null, prv = null;
    var cr = { x: 0, y: 0 }, fr = { x: 0, y: 0 };
    function add(el, CW, CH, FS, cell) {
      var cv = document.createElement('canvas'), g = cv.getContext && cv.getContext('2d'); if (!g) return null;
      cv.className = 'ink-field'; cv.setAttribute('aria-hidden', 'true'); el.classList.add('ascii'); el.appendChild(cv);
      var p = { el: el, cv: cv, g: g, CW: CW, CH: CH, FS: FS, cell: cell, w: 0, h: 0 }; parts.push(p); return p;
    }
    var fig = add(figEl, 4, 6, 7, countCell), mask = [], mcols = 0;
    var bar = null, done = 0, hours = 0;
    // the page's own script fills the card after it loads: it writes the countdown with textContent, which takes the
    // canvas out of the figure, and it gives the window bar its data-hours only then. So each size puts the canvases
    // back, finds the bar once it has its hours and reads how much of the window has gone
    function attach() {
      parts.forEach(function (p) { if (p.cv.parentNode !== p.el) p.el.appendChild(p.cv); });
      if (!bar) { barEl = card.querySelector('.meter[data-hours]'); if (barEl) bar = add(barEl, 5, 7, 9, python); }
      if (barEl) { var b0 = barEl.querySelector('span'); done = b0 ? parseFloat(b0.style.getPropertyValue('--v')) / 100 || 0 : 0; hours = parseFloat(barEl.dataset.hours) || 0; }
    }
    // the countdown's letters, set once off screen in the page's own face at the board's 86px, smaller only if the column is narrow
    function makeMask(p) {
      var m = document.createElement('canvas'), g = m.getContext('2d'), fam = getComputedStyle(p.el).fontFamily, F = 86;
      g.font = '700 86px ' + fam; var tw = g.measureText(p.el.textContent).width; if (tw > p.w - 4) F = Math.max(30, 86 * (p.w - 4) / tw);
      m.width = Math.ceil(p.w * 2); m.height = Math.ceil(p.h * 2); g = m.getContext('2d'); g.scale(2, 2);
      g.font = '700 ' + F + 'px ' + fam; g.textBaseline = 'alphabetic'; g.fillText(p.el.textContent, 0, 74 * F / 86 + (p.h - 78 * F / 86) / 2);
      var d = g.getImageData(0, 0, m.width, m.height).data, rows = Math.ceil(p.h / p.CH); mcols = Math.ceil(p.w / p.CW); mask = [];
      for (var i = 0; i < mcols * rows; i++) {
        var px = Math.round((i % mcols + 0.5) * p.CW * 2), py = Math.round((Math.floor(i / mcols) + 0.5) * p.CH * 2);
        mask.push(px < m.width && py < m.height && d[(py * m.width + px) * 4 + 3] > 110);
      }
    }
    function size() {
      attach();
      var r = card.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2); cr = r;
      parts.forEach(function (p) {
        var b = p.el.getBoundingClientRect(); p.w = b.width; p.h = b.height; p.x = b.left - r.left; p.y = b.top - r.top;
        p.cv.width = Math.round(p.w * dpr); p.cv.height = Math.round(p.h * dpr); p.g.setTransform(dpr, 0, 0, dpr, 0, 0);
      });
      fr = { x: fig.x, y: fig.y };
      if (fig.w) makeMask(fig);
      // the water: one cell per 8 x 16 pixels over the whole card, as on the board
      var c2 = Math.ceil(r.width / 8) + 1, m2 = Math.ceil(r.height / 16) + 1;
      if (c2 !== C || m2 !== M) { C = c2; M = m2; hgt = new Float32Array(C * M); prv = new Float32Array(C * M); drop(fr.x + DROPS[0][0], fr.y + DROPS[0][1], 1.8); for (var k = 0; k < 14; k++) flow(); }
    }
    function drop(x, y, a) { for (var r = 0; r < M; r++) for (var c = 0; c < C; c++) { var d = Math.hypot(c * 8 + 4 - x, r * 16 + 8 - y); if (d < 70) hgt[r * C + c] += a * Math.exp(-d * d / 420); } }
    function flow() {
      var q = new Float32Array(C * M), h = hgt, p = prv;
      for (var r = 0; r < M; r++) for (var c = 0; c < C; c++) {
        var i = r * C + c, l = c > 0 ? h[i - 1] : h[i], rt = c < C - 1 ? h[i + 1] : h[i], up = r > 0 ? h[i - C] : h[i], dn = r < M - 1 ? h[i + C] : h[i];
        q[i] = (2 * h[i] - p[i] + 0.3 * (l + rt - 2 * h[i]) + 0.075 * (up + dn - 2 * h[i])) * 0.985;
      }
      prv = h; hgt = q;
    }
    function wave(x, y) { return hgt ? hgt[Math.max(0, Math.min(M - 1, Math.floor(y / 16))) * C + Math.max(0, Math.min(C - 1, Math.floor(x / 8)))] : 0; }
    function countCell(x, y, c, r) {
      if (!mask[r * mcols + c]) return 0;
      // the board's own coordinates for the drift, so it moves the same way
      var nz = noise2((x + 944) * 0.018 - t * 0.35, (y + 297) * 0.03 + t * 0.12);
      return [5.6 + nz * 3.6 + Math.abs(wave(fr.x + x, fr.y + y)) * 4, ''];
    }
    function python(x, y, c) {
      var L = bar.w, u = x - 3, head = done * L + 2.5 * Math.sin(t * 1.1), cy = 22, w0 = 5.4 * Math.sin(u * 0.085 - t * 2.4) * smooth(0, 40, u), off = y - cy - w0;
      // a day still to come is an o on the line, counted from the moment the exam opened
      for (var k = 24; hours && k < hours; k += 24) { var dx = k / hours * L; if (dx > head + 14 && Math.abs(u - dx) < bar.CW / 2 && Math.abs(y - cy) < 4) return [8, 'o']; }
      if (u > head && u < head + 11 && Math.abs(off) < 3.5 && Math.sin(t * 4) > 0.1) return [8, '~'];
      if (u < 0 || u > head) return Math.abs(y - cy) < 4 && u > head + 14 && c % 3 === 0 ? [1.4, '.'] : 0;
      var hd = head - u, wd = hd < 22 ? 5 + 7 * Math.sin(Math.min(1, hd / 18) * 2.2) : 4 + 5 * smooth(0, 60, u);
      if (Math.abs(off) > wd) return 0;
      if (hd > 7 && hd < 12 && off < -1 && off > -8) return [9, '@'];
      return [hd < 22 ? 7.4 : Math.sin(u * 0.33 + off * 0.3) * Math.sin(u * 0.33 - off * 0.3) > 0.1 ? 8.4 : 4.4, ''];
    }
    function paint(p) {
      if (!p || !p.w) return;
      var g = p.g, lay = [[], [], [], []];
      g.clearRect(0, 0, p.w, p.h); g.font = '500 ' + p.FS + 'px ' + mono; g.textBaseline = 'middle'; g.textAlign = 'left';
      for (var r = 0; r * p.CH < p.h; r++) for (var c = 0; c * p.CW < p.w; c++) {
        var o = p.cell((c + 0.5) * p.CW, (r + 0.5) * p.CH, c, r); if (!o) continue;
        var k = Math.min(9, Math.round(o[0])); if (k < 1) continue;
        lay[TONE[k]].push(o[1] || RAMP.charAt(k), c * p.CW, (r + 0.5) * p.CH);
      }
      lay.forEach(function (l, i) { g.fillStyle = INK[i]; for (var j = 0; j < l.length; j += 3) g.fillText(l[j], l[j + 1], l[j + 2]); });
    }
    function draw() { paint(fig); paint(bar); }
    function step(now) {
      if (!on) return; raf = requestAnimationFrame(step);
      var dt = Math.min(0.1, (now - (last || now)) / 1000); last = now;
      t += dt; acc += dt; if (acc < 1 / 20) return; acc = 0;
      var k = Math.floor(t / 3); if (k !== n) { n = k; var d = DROPS[k % DROPS.length]; drop(fr.x + d[0], fr.y + d[1], 1.8); }
      flow(); flow(); draw();
    }
    function play() { if (on || reduce) return; on = true; last = 0; raf = requestAnimationFrame(step); }
    function pause() { on = false; if (raf) cancelAnimationFrame(raf); raf = 0; }
    function show() { size(); draw(); play(); }
    if (!reduce) {
      card.addEventListener('pointermove', function (e) { var r = card.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; if (mx !== null && hgt) drop(x, y, 0.4); mx = x; });
      card.addEventListener('pointerleave', function () { mx = null; });
    }
    if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { es.forEach(function (en) { if (en.isIntersecting) show(); else pause(); }); }).observe(card);
    else show();
    if ('ResizeObserver' in window) new ResizeObserver(function () { if (card.offsetParent) { size(); draw(); } }).observe(card);
    // a new countdown, a new exam or the bar's hours arriving: measure again on the next frame (once for a burst of changes)
    if ('MutationObserver' in window) {
      var queued = 0;
      new MutationObserver(function () {
        if (queued) return;
        queued = requestAnimationFrame(function () { queued = 0; if (card.offsetParent) { size(); draw(); } else attach(); });
      }).observe(card, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['data-hours', 'hidden'] });
    }
    document.addEventListener('visibilitychange', function () { if (document.hidden) pause(); else if (card.offsetParent) play(); });
  }

  function boards(root) {
    // Ready, A: the tests wait on the line as o's and a short python wriggles at the start, then rests
    pick(root, '.py-line[data-py="ready"]').forEach(function (el) {
      pyStart(el, {
        prep: function (p) { p.n = Math.max(1, pyTests(el.parentElement).length); },
        draw: function (p, t) {
          var W = p.w, pa = pyLine(8, W - 16, 22);
          p.track(pa, 142, pa.L);
          for (var k = 0; k < p.n; k++) p.put(6 + pyAt(k, p.n) * (W - 26), 22, 8, 'o');
          p.snake({ path: pa, s1: 126, r: 8.6, amp: 4, t: pyRest(t, 4, 6) });
        }
      });
    });
    // Sample results, A: a failed test is a red x on the line and the python has not got past it; a passed test it has
    // already reached is eaten, one still ahead is an o
    pick(root, '.py-line[data-py="results"]').forEach(function (el) {
      pyStart(el, {
        prep: function (p) { p.tests = pyTests(el.parentElement); },
        draw: function (p, t) {
          var W = p.w, pa = pyLine(8, W - 26, 22), n = p.tests.length, f = p.tests.indexOf('f');
          var s1 = f < 0 ? pa.L - 24 : f === 0 ? 84 : Math.max(84, pyAt(f, n) * (W - 30) - 140);
          p.track(pa, s1 + 16, pa.L - 16);
          for (var k = 0; k < n; k++) { var x = 8 + pyAt(k, n) * (W - 30); if (p.tests[k] === 'f') p.mark(x, 22, 'red'); else if (x - 8 > s1 + 14) p.put(x, 22, 8, 'o'); }
          p.snake({ path: pa, s1: s1, r: 8.6, amp: 3, t: pyRest(t, 4, 6) });
        }
      });
    });
    // Running tests and hint loading, C: every loading bar is a row of characters with a bright pass running along it
    pick(root, '.skeleton').forEach(function (el) {
      pyStart(el, { cw: 4, ch: 6, fs: 7, on: 'py-on',
        prep: function (p, r) { p.bars = $$('span', el).map(function (s) { var b = s.getBoundingClientRect(); return [b.left - r.left, b.right - r.left, b.top - r.top, b.bottom - r.top]; }); },
        draw: function (p, t) {
          // the pass is sized to the board (about 600 pixels); a wider panel gets more passes, not a longer one
          var W = Math.min(p.w, 600), per = 1.48 * W, sp = 0.475 * W, tick = Math.floor(t * 3);
          p.each(function (x, y, c, r) {
            for (var i = 0; i < p.bars.length; i++) {
              var b = p.bars[i];
              if (y > b[2] - 1 && y < b[3] + 1 && x > b[0] && x < b[1]) { var w = (x - b[0] + i * 60 - t * sp) / per, k = w - Math.floor(w); return 1.8 + 7 * smooth(0.78, 1, k) + 0.8 * hash2(c, r + tick); }
            }
            return 0;
          });
        }
      });
    });
    // Hint shown, C: the hint types itself once, line by line, behind a short cursor of characters; then the board clears
    pick(root, '.hint-out').forEach(function (el) {
      pyStart(el, { cw: 4, ch: 6, fs: 7,
        prep: function (p, r) {
          var rows = [];
          $$('p', el).forEach(function (pe) {
            var rg = document.createRange(); rg.selectNodeContents(pe);
            [].forEach.call(rg.getClientRects(), function (q) {
              if (!q.width) return;
              var y0 = q.top - r.top, row = rows.filter(function (o) { return Math.abs(o[2] - y0) < 6; })[0];
              if (row) { row[0] = Math.min(row[0], q.left - r.left); row[1] = Math.max(row[1], q.right - r.left); row[2] = Math.min(row[2], y0); row[3] = Math.max(row[3], q.bottom - r.top); }
              else rows.push([q.left - r.left, q.right - r.left, y0, q.bottom - r.top]);
            });
          });
          rows.sort(function (a, b) { return a[2] - b[2]; });
          // each cover is a whole line tall, centred on the line's text, so no ascender or descender shows through
          var lh = parseFloat(getComputedStyle($('p', el) || el).lineHeight) || 21;
          rows.forEach(function (o) { var m = (o[2] + o[3]) / 2; o[2] = m - lh / 2; o[3] = m + lh / 2; });
          p.rows = rows; p.bg = getComputedStyle(el).backgroundColor; p.speed = 1.45 * p.w;
          p.total = rows.reduce(function (s, o) { return s + o[1] - o[0]; }, 0);
        },
        once: function (p) { return p.total / p.speed + 0.2; },
        draw: function (p, t) {
          var s = t * p.speed;
          p.rows.forEach(function (o) {
            var lw = o[1] - o[0], x = Math.max(0, Math.min(lw, s)); s -= lw;
            if (x >= lw) return;
            p.cover(o[0] + x - 1, o[2] - 2, lw - x + 3, o[3] - o[2] + 4, p.bg);
            if (x > 0) for (var k = 0; k < 7; k++) for (var j = 0; 3 + j * 6 < o[3] - o[2]; j++) p.put(o[0] + x + k * 4, o[2] + 3 + j * 6, 9 - k * 1.2, '');
          });
        }
      });
    });
    // Hint error, A: a red python creeps up to a gap of two x's and backs away
    pick(root, '.py-line[data-py="gap"]').forEach(function (el) {
      pyStart(el, { cw: 4, ch: 6, fs: 7, set: 'red',
        draw: function (p, t) {
          var W = p.w, f = (W - 22) / 268, u = pyRest(t, 5, 5), pa = pyLine(8, W - 14, 20), h = (116 + 22 * smooth(0, 1.6, u % 5) - 22 * smooth(2.4, 4.6, u % 5)) * f;
          p.track(pa, 226 * f, 268 * f, 12, 2.6); p.mark(8 + 166 * f, 20); p.mark(8 + 206 * f, 20);
          p.snake({ path: pa, s0: 0, s1: h, r: 6.8, amp: 2.4, t: u });
        }
      });
    });
    // Teachers and admins, empty: the python sleeps on its line to the right of the message, breathing z's
    pick(root, '.empty').forEach(function (el) {
      if (el.closest('.ws') || !staff) return;
      if (/^\s*Loading/.test(el.textContent)) return;   // a list still loading is not empty
      pyStart(el, { min: 240,
        box: function (r) {
          var xr = 0; [].forEach.call(el.children, function (c) { if (c.tagName !== 'CANVAS') xr = Math.max(xr, c.getBoundingClientRect().right - r.left); });
          return { x: xr + 48, y: 0, w: r.width - xr - 72, h: r.height };
        },
        prep: function (p) {
          var X = [10, 90, 170, 250, 340, 430, 545], Y = [-3, 17, -16, 12, -14, 10, -4], H = p.h / 2 + 10;
          p.K = pyPath(pySpline(X.map(function (x, i) { return [x / 552 * p.w, H + Y[i]]; })));
        },
        draw: function (p, t) { var K = p.K; p.track(K, 10, K.L, 15, 1.6); p.snake({ path: K, s0: K.L * 0.11, s1: K.L * 0.66, r: 11, amp: 0, t: t, breathe: 0.08, asleep: true }); }
      });
    });
    // Teachers and admins, a warning: in the alert's free room, a python stops at the gap (amber).
    // Never on an error: an error message stays still so it can be read (#64).
    pick(root, '.alert-warn').forEach(function (el) {
      if (el.closest('.ws') || !staff) return;
      var txt = el.querySelector(':scope > div');
      if (!txt) return;
      pyStart(el, { min: 200, set: el.classList.contains('alert-warn') ? 'amber' : 'red',
        box: function (r) { var rg = document.createRange(); rg.selectNodeContents(txt); var x = rg.getBoundingClientRect().right - r.left + 32; return { x: x, y: Math.round((r.height - 32) / 2), w: r.width - x - 16, h: 32 }; },
        draw: function (p, t) {
          var W = p.w, f = (W - 12) / 580, u = pyRest(t, 5, 5), pa = pyLine(6, W - 6, 16), h = (262 + 46 * smooth(0, 1.6, u % 5) - 46 * smooth(2.4, 4.6, u % 5)) * f;
          p.track(pa, h + 16, 300 * f, 15, 2.6); p.track(pa, 400 * f, 580 * f, 15, 2.6); p.mark(6 + 318 * f, 16); p.mark(6 + 384 * f, 16);
          p.snake({ path: pa, s0: h - 200 * f, s1: h, r: 7, amp: 2.6, t: u });
        }
      });
    });

    pick(root, ".feature").forEach(inkCard);
  }

  fields(document.body);
  boards(document.body);
  // lists, hints, alerts and loading bars drawn later by the pages' own scripts get the same treatment
  if ("MutationObserver" in window) {
    new MutationObserver(function (ms) {
      ms.forEach(function (m) {
        Array.prototype.forEach.call(m.addedNodes, function (n) {
          if (n.nodeType !== 1 || n.tagName === "CANVAS") return;
          fields(n); boards(n);
        });
      });
    }).observe(document.body, { childList: true, subtree: true });
  }

  // the instructions page: the still exam clock turns once when the student ticks "I have read the instructions"
  var confirmStart = document.getElementById("confirm-start");
  if (confirmStart) confirmStart.addEventListener("change", function () {
    var c = $(".clock-slot"); if (confirmStart.checked && c && c.fieldSpin) c.fieldSpin();
  });
  // the live monitor: a refresh sends one pulse through the head's water
  var refresh = document.getElementById("refreshBtn");
  if (refresh) refresh.addEventListener("click", function () {
    var band = $(".head-band.field-host"); if (band && band.fieldPulse) band.fieldPulse();
  });
})();
