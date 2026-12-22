/* 日落之前 · 2026 — reference implementation
 * Hand-built SVG (dial, year sunset chart, analemma), a small playback engine,
 * compare mode, URL state, SVG/CSV export. No libraries, no network, no build.
 * Data: window.SUNSET_DATA (generated from input/data/* by scripts/build_data.py).
 */
(function () {
  'use strict';

  var D = window.SUNSET_DATA;
  var CITIES = D.cities;
  var CITY = {};
  CITIES.forEach(function (c) { CITY[c.id] = c; });
  var CITY_IDS = CITIES.map(function (c) { return c.id; });
  var TERMS = D.solarTerms;
  var TERM_BY_DAY = {};
  TERMS.forEach(function (t) { TERM_BY_DAY[t.day] = t; });
  var DAYS = D.days;
  var YEAR = D.year;

  var DEFAULT = { city: 'shanghai', day: 172, compare: false };
  var DURATION = 24000;        // ms for 364 day steps at 1x
  var MORPH_MS = 600;          // city switch interpolation
  var Y_MIN = 930;             // 15:30
  var Y_MAX = 1180;            // 19:40
  var MONTH_STARTS = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335];

  var PALETTE = {
    bg: '#0A0E22', panel: '#141A3C', ink: '#F6F0E4', muted: '#A7AFD0', faint: '#6F78A2',
    sun: '#FFB454', sun2: '#FF7A45', amber: '#FFD27A', dusk: '#F27E9D'
  };
  // SVG attributes need quoted family names; these strings are used inside attributes only.
  var SERIF = '&quot;Noto Serif SC&quot;,&quot;Songti SC&quot;,&quot;STSong&quot;,&quot;SimSun&quot;,Georgia,serif';
  var SANS = '&quot;PingFang SC&quot;,&quot;Microsoft YaHei&quot;,&quot;Segoe UI&quot;,system-ui,sans-serif';

  // ------------------------------------------------------------------ state
  var state = { city: DEFAULT.city, day: DEFAULT.day, compare: DEFAULT.compare, speed: 1, playing: false, dayFloat: DEFAULT.day };
  var morph = null;            // { from, to, t0 }
  var morphRaf = 0, playRaf = 0, lastTs = 0, lastHashAt = 0;
  var reduceMotion = false;
  var chartL = null;

  // --------------------------------------------------------------- utilities
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function fmtHM(min) {
    min = Math.round(min);
    var m = ((min % 1440) + 1440) % 1440;
    return pad2(Math.floor(m / 60)) + ':' + pad2(m % 60);
  }
  function fmtDur(min) {
    min = Math.round(min);
    return Math.floor(min / 60) + ' 时 ' + pad2(min % 60) + ' 分';
  }
  function dateOf(day) {
    return new Date(Date.UTC(YEAR, 0, 1) + (day - 1) * 86400000);
  }
  function fmtDate(day) {
    var d = dateOf(day);
    return (d.getUTCMonth() + 1) + '月' + d.getUTCDate() + '日';
  }
  function md(day) {
    var d = dateOf(day);
    return (d.getUTCMonth() + 1) + '/' + d.getUTCDate();
  }
  function fmtRange(a, b) { return a === b ? md(a) : md(a) + '–' + md(b); }
  function fmtDelta(delta) {
    if (delta === null || delta === undefined) return '—';
    return (delta >= 0 ? '+' : '-') + Math.abs(delta) + ' 分';
  }
  function setText(sel, text) {
    var el = $(sel);
    if (el) el.textContent = text;
  }
  function polar(cx, cy, r, deg) {
    var a = (deg - 90) * Math.PI / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  }
  function angleOf(min) { return (min / 1440) * 360; }
  function arcPath(cx, cy, r, a0, a1) {
    var p0 = polar(cx, cy, r, a0), p1 = polar(cx, cy, r, a1);
    var large = (a1 - a0) > 180 ? 1 : 0;
    return 'M ' + p0[0].toFixed(2) + ' ' + p0[1].toFixed(2) +
      ' A ' + r + ' ' + r + ' 0 ' + large + ' 1 ' + p1[0].toFixed(2) + ' ' + p1[1].toFixed(2);
  }
  function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }

  // ------------------------------------------------------- derived annual facts
  // Tie-break rule (same as input/data/README.md): a plateau of equal minute-rounded
  // values is reported as the full [first, last] date window.
  function computeExtremes(rows) {
    var minS = Infinity, maxS = -Infinity, minD = Infinity, maxD = -Infinity;
    rows.forEach(function (r) {
      if (r.sunset < minS) minS = r.sunset;
      if (r.sunset > maxS) maxS = r.sunset;
      if (r.dayLength < minD) minD = r.dayLength;
      if (r.dayLength > maxD) maxD = r.dayLength;
    });
    function win(pred) {
      var days = rows.filter(pred).map(function (r) { return r.day; });
      return { start: days[0], end: days[days.length - 1], count: days.length };
    }
    return {
      earliest: Object.assign(win(function (r) { return r.sunset === minS; }), { value: minS, time: fmtHM(minS) }),
      latest: Object.assign(win(function (r) { return r.sunset === maxS; }), { value: maxS, time: fmtHM(maxS) }),
      longest: Object.assign(win(function (r) { return r.dayLength === maxD; }), { value: maxD, dur: fmtDur(maxD) }),
      shortest: Object.assign(win(function (r) { return r.dayLength === minD; }), { value: minD, dur: fmtDur(minD) })
    };
  }
  var EXTREMES = {};
  CITIES.forEach(function (c) { EXTREMES[c.id] = computeExtremes(D.rows[c.id]); });

  // ------------------------------------------------------------- interpolation
  // Monotone cubic Hermite (PCHIP): smooth, never overshoots, passes through every day.
  function smoothPath(points) {
    var n = points.length;
    if (n < 2) return '';
    var h = [], d = [], m = new Array(n), i;
    for (i = 0; i < n - 1; i++) {
      h[i] = points[i + 1].x - points[i].x;
      d[i] = (points[i + 1].y - points[i].y) / h[i];
    }
    m[0] = d[0];
    m[n - 1] = d[n - 2];
    for (i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] <= 0) m[i] = 0;
      else {
        var w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1];
        m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
      }
    }
    var s = 'M ' + points[0].x.toFixed(2) + ' ' + points[0].y.toFixed(2);
    for (i = 0; i < n - 1; i++) {
      var hh = h[i];
      var c1x = points[i].x + hh / 3, c1y = points[i].y + m[i] * hh / 3;
      var c2x = points[i + 1].x - hh / 3, c2y = points[i + 1].y - m[i + 1] * hh / 3;
      s += ' C ' + c1x.toFixed(2) + ' ' + c1y.toFixed(2) + ' ' + c2x.toFixed(2) + ' ' + c2y.toFixed(2) +
        ' ' + points[i + 1].x.toFixed(2) + ' ' + points[i + 1].y.toFixed(2);
    }
    return s;
  }
  // Catmull-Rom spline for the non-monotone figure-8.
  function catmullPath(points) {
    var n = points.length;
    if (n < 2) return '';
    var s = 'M ' + points[0].x.toFixed(2) + ' ' + points[0].y.toFixed(2);
    for (var i = 0; i < n - 1; i++) {
      var p0 = points[Math.max(0, i - 1)], p1 = points[i], p2 = points[i + 1], p3 = points[Math.min(n - 1, i + 2)];
      var c1x = p1.x + (p2.x - p0.x) / 6, c1y = p1.y + (p2.y - p0.y) / 6;
      var c2x = p2.x - (p3.x - p1.x) / 6, c2y = p2.y - (p3.y - p1.y) / 6;
      s += ' C ' + c1x.toFixed(2) + ' ' + c1y.toFixed(2) + ' ' + c2x.toFixed(2) + ' ' + c2y.toFixed(2) +
        ' ' + p2.x.toFixed(2) + ' ' + p2.y.toFixed(2);
    }
    return s;
  }

  // -------------------------------------------------------------------- dial
  function dialMarkup(opts) {
    var day = opts.day, city = opts.city, compare = opts.compare, angles = opts.angles, term = opts.term, row = opts.row;
    var cx = 210, cy = 210, R = 148;
    var p = [];
    p.push('<defs>' +
      '<radialGradient id="dialBg" cx="38%" cy="28%" r="82%">' +
        '<stop offset="0%" stop-color="#252E69"/><stop offset="52%" stop-color="#161C48"/><stop offset="100%" stop-color="#0B1030"/>' +
      '</radialGradient>' +
      '<linearGradient id="dayGrad" x1="0%" y1="0%" x2="100%" y2="100%">' +
        '<stop offset="0%" stop-color="#FFE4AC"/><stop offset="52%" stop-color="#FFB454"/><stop offset="100%" stop-color="#FF7A45"/>' +
      '</linearGradient>' +
      '</defs>');
    p.push('<circle cx="' + cx + '" cy="' + cy + '" r="200" fill="url(#dialBg)" stroke="rgba(246,240,228,0.12)" stroke-width="1"/>');
    p.push('<circle cx="' + cx + '" cy="' + cy + '" r="148" fill="none" stroke="rgba(246,240,228,0.06)" stroke-width="15"/>');
    p.push('<circle cx="' + cx + '" cy="' + cy + '" r="112" fill="none" stroke="rgba(246,240,228,0.08)" stroke-width="1" stroke-dasharray="1 6"/>');
    // hour ticks + labels
    var h;
    for (h = 0; h < 24; h++) {
      var a = h * 15, major = h % 6 === 0;
      var t1 = polar(cx, cy, major ? 183 : 190, a), t2 = polar(cx, cy, 200, a);
      p.push('<line x1="' + t1[0].toFixed(1) + '" y1="' + t1[1].toFixed(1) + '" x2="' + t2[0].toFixed(1) + '" y2="' + t2[1].toFixed(1) +
        '" stroke="' + (major ? 'rgba(246,240,228,0.55)' : 'rgba(246,240,228,0.20)') + '" stroke-width="' + (major ? 2 : 1.3) + '" stroke-linecap="round"/>');
    }
    [0, 6, 12, 18].forEach(function (hh) {
      var pos = polar(cx, cy, 127, hh * 15);
      p.push('<text x="' + pos[0].toFixed(1) + '" y="' + (pos[1] + 4).toFixed(1) + '" text-anchor="middle" font-family="' + SANS +
        '" font-size="11.5" fill="rgba(167,175,208,0.82)" letter-spacing="1">' + pad2(hh) + ':00</text>');
    });
    // day / night arcs
    var radii = { shanghai: 148, harbin: 128, sanya: 108 };
    if (!compare) {
      var ang = angles[city];
      var sa = angleOf(ang.sunrise), ea = angleOf(ang.sunset);
      p.push('<path data-testid="dial-night-arc" data-city="' + city + '" data-start-angle="' + ea.toFixed(2) + '" data-end-angle="' + (sa + 360).toFixed(2) +
        '" d="' + arcPath(cx, cy, R, ea, sa + 360) + '" fill="none" stroke="#2C3468" stroke-width="14" stroke-linecap="round"/>');
      p.push('<path data-testid="dial-day-arc" data-city="' + city + '" data-start-angle="' + sa.toFixed(2) + '" data-end-angle="' + ea.toFixed(2) +
        '" d="' + arcPath(cx, cy, R, sa, ea) + '" fill="none" stroke="url(#dayGrad)" stroke-width="14" stroke-linecap="round"/>');
    } else {
      CITY_IDS.forEach(function (cid) {
        var a2 = angles[cid];
        var s2 = angleOf(a2.sunrise), e2 = angleOf(a2.sunset);
        var sel = cid === city;
        p.push('<path data-testid="dial-day-arc" data-city="' + cid + '" data-start-angle="' + s2.toFixed(2) + '" data-end-angle="' + e2.toFixed(2) +
          '" d="' + arcPath(cx, cy, radii[cid], s2, e2) + '" fill="none" stroke="' + CITY[cid].color + '" stroke-width="' + (sel ? 13 : 8) +
          '" stroke-linecap="round" opacity="' + (sel ? 1 : 0.6) + '"/>');
      });
    }
    // sunrise / sunset markers
    var cityList = compare ? CITY_IDS : [city];
    cityList.forEach(function (cid) {
      var a3 = angles[cid];
      var s3 = angleOf(a3.sunrise), e3 = angleOf(a3.sunset);
      var rr = compare ? radii[cid] : R;
      var sPos = polar(cx, cy, rr, s3), ePos = polar(cx, cy, rr, e3);
      p.push('<circle data-testid="dial-sunrise-marker" data-city="' + cid + '" data-angle="' + s3.toFixed(2) + '" cx="' + sPos[0].toFixed(2) +
        '" cy="' + sPos[1].toFixed(2) + '" r="' + (compare ? 4.4 : 5.4) + '" fill="#0B1030" stroke="' + (compare ? CITY[cid].color : PALETTE.amber) + '" stroke-width="2.2"/>');
      p.push('<circle data-testid="dial-sunset-marker" data-city="' + cid + '" data-angle="' + e3.toFixed(2) + '" cx="' + ePos[0].toFixed(2) +
        '" cy="' + ePos[1].toFixed(2) + '" r="' + (compare ? 4.8 : 6) + '" fill="' + (compare ? CITY[cid].color : PALETTE.sun) + '" stroke="#0B1030" stroke-width="2"/>');
    });
    // sun icon sits on the selected city's sunset point
    var sunAngle = angleOf(angles[city].sunset);
    var sunR = compare ? radii[city] : R;
    var u = polar(cx, cy, sunR, sunAngle);
    var rays = '';
    for (var k = 0; k < 8; k++) {
      var ra = k * 45 * Math.PI / 180;
      rays += '<line x1="' + (Math.cos(ra) * 12).toFixed(1) + '" y1="' + (Math.sin(ra) * 12).toFixed(1) +
        '" x2="' + (Math.cos(ra) * 16.5).toFixed(1) + '" y2="' + (Math.sin(ra) * 16.5).toFixed(1) +
        '" stroke="' + PALETTE.sun + '" stroke-width="2" stroke-linecap="round" opacity="0.85"/>';
    }
    p.push('<g data-testid="dial-sun" data-city="' + city + '" data-angle="' + sunAngle.toFixed(2) + '" transform="translate(' + u[0].toFixed(2) + ' ' + u[1].toFixed(2) + ')">' +
      '<circle class="sun-halo" data-testid="sun-halo" r="24" fill="' + PALETTE.sun + '" opacity="0.13"/>' +
      '<circle r="13" fill="' + PALETTE.sun + '" opacity="0.18"/>' + rays +
      '<circle r="7.5" fill="#FFE1A1"/><circle r="7.5" fill="none" stroke="' + PALETTE.sun + '" stroke-width="1.6"/></g>');
    // centre readout
    p.push('<text data-testid="readout-date" x="' + cx + '" y="178" text-anchor="middle" font-family="' + SERIF + '" font-size="27" font-weight="600" fill="' + PALETTE.ink + '" letter-spacing="2">' + esc(fmtDate(day)) + '</text>');
    p.push('<text data-testid="readout-term" x="' + cx + '" y="202" text-anchor="middle" font-family="' + SANS + '" font-size="12" fill="' + PALETTE.sun + '" letter-spacing="4">' + (term ? esc(term.name) : '') + '</text>');
    p.push('<text x="' + cx + '" y="230" text-anchor="middle" font-family="' + SANS + '" font-size="10.5" fill="' + PALETTE.faint + '" letter-spacing="3">昼 长</text>');
    p.push('<text data-testid="readout-daylength" x="' + cx + '" y="261" text-anchor="middle" font-family="' + SERIF + '" font-size="29" font-weight="600" fill="' + PALETTE.ink + '" letter-spacing="1">' + esc(fmtDur(row.dayLength)) + '</text>');
    return p.join('\n');
  }

  // ------------------------------------------------------------------- chart
  function chartLayout() {
    var narrow = window.innerWidth <= 720;
    if (narrow) {
      return { narrow: true, w: 380, h: 292, x0: 38, x1: 366, y0: 26, y1: 244, font: 11, monthStep: 2, yTicks: [960, 1020, 1080, 1140] };
    }
    return { narrow: false, w: 760, h: 340, x0: 58, x1: 736, y0: 38, y1: 292, font: 10.5, monthStep: 1, yTicks: [930, 960, 990, 1020, 1050, 1080, 1110, 1140, 1170] };
  }
  var DESKTOP_CHART = { narrow: false, w: 760, h: 340, x0: 58, x1: 736, y0: 38, y1: 292, font: 10.5, monthStep: 1, yTicks: [930, 960, 990, 1020, 1050, 1080, 1110, 1140, 1170] };
  function chartX(day, L) { return L.x0 + (day - 1) / (DAYS - 1) * (L.x1 - L.x0); }
  function chartY(min, L) { return L.y0 + (Y_MAX - min) / (Y_MAX - Y_MIN) * (L.y1 - L.y0); }

  function chartMarkup(opts) {
    var L = opts.layout, day = opts.day, city = opts.city, compare = opts.compare;
    var sunsetArr = opts.sunsetArr, ext = opts.ext, showCallouts = opts.showCallouts;
    var p = [];
    p.push('<defs><linearGradient id="chartFill" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="#FFB454" stop-opacity="0.30"/><stop offset="55%" stop-color="#FF8A4C" stop-opacity="0.10"/>' +
      '<stop offset="100%" stop-color="#FF8A4C" stop-opacity="0"/></linearGradient></defs>');
    p.push('<rect data-testid="chart-plot" data-x0="' + L.x0 + '" data-x1="' + L.x1 + '" data-y0="' + L.y0 + '" data-y1="' + L.y1 +
      '" data-y-min="' + Y_MIN + '" data-y-max="' + Y_MAX + '" x="' + L.x0 + '" y="' + L.y0 + '" width="' + (L.x1 - L.x0) + '" height="' + (L.y1 - L.y0) +
      '" fill="rgba(246,240,228,0.025)" rx="6"/>');
    // horizontal grid + y labels
    L.yTicks.forEach(function (v) {
      var y = chartY(v, L);
      p.push('<line x1="' + L.x0 + '" y1="' + y.toFixed(2) + '" x2="' + L.x1 + '" y2="' + y.toFixed(2) + '" stroke="rgba(246,240,228,0.08)" stroke-width="1" stroke-dasharray="' + (L.narrow ? '2 5' : '3 6') + '"/>');
      p.push('<text data-testid="y-tick" x="' + (L.x0 - 8) + '" y="' + (y + 3.6).toFixed(2) + '" text-anchor="end" font-family="' + SANS +
        '" font-size="' + L.font + '" fill="' + PALETTE.faint + '" font-variant-numeric="tabular-nums">' + fmtHM(v) + '</text>');
    });
    // baseline + month ticks
    p.push('<line x1="' + L.x0 + '" y1="' + L.y1 + '" x2="' + L.x1 + '" y2="' + L.y1 + '" stroke="rgba(246,240,228,0.22)" stroke-width="1"/>');
    for (var m = 1; m <= 12; m++) {
      if (L.monthStep === 2 && m % 2 === 0) continue;
      var mx = chartX(MONTH_STARTS[m - 1], L);
      p.push('<line x1="' + mx.toFixed(2) + '" y1="' + L.y1 + '" x2="' + mx.toFixed(2) + '" y2="' + (L.y1 + 4) + '" stroke="rgba(246,240,228,0.22)" stroke-width="1"/>');
      p.push('<text data-testid="month-label" x="' + mx.toFixed(2) + '" y="' + (L.y1 + 17) + '" text-anchor="middle" font-family="' + SANS +
        '" font-size="' + L.font + '" fill="' + PALETTE.faint + '">' + m + '月</text>');
    }
    // solar-term reference lines
    TERMS.forEach(function (t) {
      var tx = chartX(t.day, L);
      p.push('<line data-testid="term-line" data-term="' + t.id + '" data-day="' + t.day + '" data-date="' + t.date + '" x1="' + tx.toFixed(2) +
        '" y1="' + L.y0 + '" x2="' + tx.toFixed(2) + '" y2="' + L.y1 + '" stroke="rgba(246,240,228,0.17)" stroke-width="1" stroke-dasharray="2 5"/>');
      var label = L.narrow ? t.name : t.name + ' ' + md(t.day);
      var anchor = t.id === 'winter' ? 'end' : 'middle';
      var lx = t.id === 'winter' ? tx - 2 : tx;
      p.push('<text data-testid="term-label" data-term="' + t.id + '" x="' + lx.toFixed(2) + '" y="' + (L.y0 - 9) + '" text-anchor="' + anchor +
        '" font-family="' + SANS + '" font-size="10.5" fill="rgba(246,240,228,0.62)" paint-order="stroke" stroke="#141A3C" stroke-width="3">' + esc(label) + '</text>');
    });
    // curves
    var drawOrder = compare ? CITY_IDS.slice().sort(function (a, b) { return (a === city ? 1 : 0) - (b === city ? 1 : 0); }) : [city];
    if (!compare) {
      var pts = [];
      for (var d = 1; d <= DAYS; d++) pts.push({ x: chartX(d, L), y: chartY(sunsetArr[d - 1], L) });
      var lineD = smoothPath(pts);
      var areaD = lineD + ' L ' + pts[DAYS - 1].x.toFixed(2) + ' ' + L.y1 + ' L ' + pts[0].x.toFixed(2) + ' ' + L.y1 + ' Z';
      p.push('<path data-testid="chart-glow" d="' + areaD + '" fill="url(#chartFill)" stroke="none"/>');
      p.push('<path data-testid="chart-sunset-line" data-city="' + city + '" d="' + lineD + '" fill="none" stroke="' + CITY[city].color +
        '" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>');
    } else {
      drawOrder.forEach(function (cid) {
        var rws = D.rows[cid];
        var cpts = [];
        for (var dd = 1; dd <= DAYS; dd++) cpts.push({ x: chartX(dd, L), y: chartY(rws[dd - 1].sunset, L) });
        var sel = cid === city;
        p.push('<path data-testid="chart-sunset-line" data-city="' + cid + '" d="' + smoothPath(cpts) + '" fill="none" stroke="' + CITY[cid].color +
          '" stroke-width="' + (sel ? 2.8 : 1.7) + '" stroke-linecap="round" stroke-linejoin="round" opacity="' + (sel ? 1 : 0.7) + '"/>');
      });
    }
    // earliest / latest sunset windows (selected city only, hidden while morphing or comparing)
    if (!compare && showCallouts && ext) {
      var es = chartX(ext.earliest.start, L), ee = chartX(ext.earliest.end, L), ey = chartY(ext.earliest.value, L);
      var eText = '最早日落 ' + fmtRange(ext.earliest.start, ext.earliest.end) + ' · ' + ext.earliest.time;
      p.push('<g data-testid="annotation-earliest" data-start-day="' + ext.earliest.start + '" data-end-day="' + ext.earliest.end + '" data-time="' + ext.earliest.time + '">' +
        '<line x1="' + es.toFixed(2) + '" y1="' + ey.toFixed(2) + '" x2="' + ee.toFixed(2) + '" y2="' + ey.toFixed(2) + '" stroke="' + PALETTE.amber + '" stroke-width="2"/>' +
        '<line x1="' + es.toFixed(2) + '" y1="' + (ey - 4).toFixed(2) + '" x2="' + es.toFixed(2) + '" y2="' + (ey + 4).toFixed(2) + '" stroke="' + PALETTE.amber + '" stroke-width="2"/>' +
        '<line x1="' + ee.toFixed(2) + '" y1="' + (ey - 4).toFixed(2) + '" x2="' + ee.toFixed(2) + '" y2="' + (ey + 4).toFixed(2) + '" stroke="' + PALETTE.amber + '" stroke-width="2"/>' +
        '<text x="' + L.x1.toFixed(2) + '" y="' + (ey + 17).toFixed(2) + '" text-anchor="end" font-family="' + SANS + '" font-size="' + (L.narrow ? 10.5 : 11) +
        '" font-weight="600" fill="' + PALETTE.amber + '" paint-order="stroke" stroke="#141A3C" stroke-width="3.5">' + esc(eText) + '</text></g>');
      var ls = chartX(ext.latest.start, L), le = chartX(ext.latest.end, L), ly = chartY(ext.latest.value, L);
      var lText = '最晚日落 ' + fmtRange(ext.latest.start, ext.latest.end) + ' · ' + ext.latest.time;
      p.push('<g data-testid="annotation-latest" data-start-day="' + ext.latest.start + '" data-end-day="' + ext.latest.end + '" data-time="' + ext.latest.time + '">' +
        '<line x1="' + ls.toFixed(2) + '" y1="' + ly.toFixed(2) + '" x2="' + le.toFixed(2) + '" y2="' + ly.toFixed(2) + '" stroke="#FF9A6B" stroke-width="2"/>' +
        '<line x1="' + ls.toFixed(2) + '" y1="' + (ly - 4).toFixed(2) + '" x2="' + ls.toFixed(2) + '" y2="' + (ly + 4).toFixed(2) + '" stroke="#FF9A6B" stroke-width="2"/>' +
        '<line x1="' + le.toFixed(2) + '" y1="' + (ly - 4).toFixed(2) + '" x2="' + le.toFixed(2) + '" y2="' + (ly + 4).toFixed(2) + '" stroke="#FF9A6B" stroke-width="2"/>' +
        '<text x="' + ls.toFixed(2) + '" y="' + (ly + 18).toFixed(2) + '" text-anchor="start" font-family="' + SANS + '" font-size="' + (L.narrow ? 10.5 : 11) +
        '" font-weight="600" fill="#FFB98A" paint-order="stroke" stroke="#141A3C" stroke-width="3.5">' + esc(lText) + '</text></g>');
    }
    // current-day cursor + dots
    var xd = chartX(day, L);
    p.push('<line data-testid="chart-cursor" data-day="' + day + '" x1="' + xd.toFixed(2) + '" y1="' + L.y0 + '" x2="' + xd.toFixed(2) + '" y2="' + L.y1 +
      '" stroke="rgba(246,240,228,0.40)" stroke-width="1" stroke-dasharray="2 4"/>');
    var dotCities = compare ? CITY_IDS : [city];
    dotCities.forEach(function (cid) {
      var val = (!compare && sunsetArr) ? sunsetArr[day - 1] : D.rows[cid][day - 1].sunset;
      var sel = cid === city;
      p.push('<circle data-testid="chart-dot" data-city="' + cid + '" data-day="' + day + '" cx="' + xd.toFixed(2) + '" cy="' + chartY(val, L).toFixed(2) +
        '" r="' + (sel ? 4.8 : 3.5) + '" fill="' + CITY[cid].color + '" stroke="#10152F" stroke-width="2" opacity="' + (sel ? 1 : 0.85) + '"/>');
    });
    p.push('<g data-testid="hover-layer"></g>');
    return p.join('\n');
  }

  // ---------------------------------------------------------------- analemma
  function analemmaMarkup(opts) {
    var day = opts.day, city = opts.city, compare = opts.compare, showTerms = opts.showTerms;
    var L = { w: 420, h: 320, x0: 48, x1: 398, y0: 22, y1: 270, font: 10 };
    var yMin = -25, yMax = 25;
    var cityList = compare ? CITY_IDS : [city];
    var offsets = [];
    cityList.forEach(function (cid) {
      D.rows[cid].forEach(function (r) { offsets.push(r.solarNoon - 720); });
    });
    var lo = Math.min.apply(null, offsets), hi = Math.max.apply(null, offsets);
    var range = hi - lo;
    var step = range > 70 ? 20 : 10;
    var xMin = Math.floor((lo - 4) / step) * step;
    var xMax = Math.ceil((hi + 4) / step) * step;
    var ax = function (v) { return L.x0 + (v - xMin) / (xMax - xMin) * (L.x1 - L.x0); };
    var ay = function (v) { return L.y0 + (yMax - v) / (yMax - yMin) * (L.y1 - L.y0); };
    var p = [];
    p.push('<rect data-testid="analemma-plot" data-x0="' + L.x0 + '" data-x1="' + L.x1 + '" data-y0="' + L.y0 + '" data-y1="' + L.y1 +
      '" data-x-min="' + xMin + '" data-x-max="' + xMax + '" data-y-min="' + yMin + '" data-y-max="' + yMax +
      '" x="' + L.x0 + '" y="' + L.y0 + '" width="' + (L.x1 - L.x0) + '" height="' + (L.y1 - L.y0) + '" fill="rgba(246,240,228,0.025)" rx="6"/>');
    var yTicks = [-20, -10, 0, 10, 20];
    yTicks.forEach(function (v) {
      var y = ay(v);
      p.push('<line x1="' + L.x0 + '" y1="' + y.toFixed(2) + '" x2="' + L.x1 + '" y2="' + y.toFixed(2) + '" stroke="' + (v === 0 ? 'rgba(246,240,228,0.20)' : 'rgba(246,240,228,0.08)') + '" stroke-width="1" stroke-dasharray="' + (v === 0 ? '0' : '3 6') + '"/>');
      p.push('<text data-testid="ana-y-tick" x="' + (L.x0 - 7) + '" y="' + (y + 3.4).toFixed(2) + '" text-anchor="end" font-family="' + SANS + '" font-size="' + L.font + '" fill="' + PALETTE.faint + '">' + v + '°</text>');
    });
    for (var xv = xMin; xv <= xMax + 1e-9; xv += step) {
      var xx = ax(xv);
      p.push('<line x1="' + xx.toFixed(2) + '" y1="' + L.y0 + '" x2="' + xx.toFixed(2) + '" y2="' + L.y1 + '" stroke="' + (xv === 0 ? 'rgba(246,240,228,0.20)' : 'rgba(246,240,228,0.07)') + '" stroke-width="1" stroke-dasharray="' + (xv === 0 ? '0' : '3 6') + '"/>');
      p.push('<text data-testid="ana-x-tick" x="' + xx.toFixed(2) + '" y="' + (L.y1 + 15) + '" text-anchor="middle" font-family="' + SANS + '" font-size="' + L.font + '" fill="' + PALETTE.faint + '">' + (xv > 0 ? '+' + xv : String(xv)) + '</text>');
    }
    p.push('<text x="' + ((L.x0 + L.x1) / 2).toFixed(1) + '" y="' + (L.y1 + 36) + '" text-anchor="middle" font-family="' + SANS + '" font-size="9.5" fill="' + PALETTE.faint + '">太阳正午 · 比 12:00 早 / 晚（分钟）</text>');
    p.push('<text x="12" y="' + ((L.y0 + L.y1) / 2).toFixed(1) + '" text-anchor="middle" font-family="' + SANS + '" font-size="9.5" fill="' + PALETTE.faint + '" transform="rotate(-90 12 ' + ((L.y0 + L.y1) / 2).toFixed(1) + ')">太阳直射纬度（°）</text>');
    // figure-8 lines
    var drawOrder = compare ? CITY_IDS.slice().sort(function (a, b) { return (a === city ? 1 : 0) - (b === city ? 1 : 0); }) : [city];
    drawOrder.forEach(function (cid) {
      var pts = D.rows[cid].map(function (r) { return { x: ax(r.solarNoon - 720), y: ay(r.declination) }; });
      var sel = cid === city;
      p.push('<path data-testid="analemma-line" data-city="' + cid + '" d="' + catmullPath(pts) + '" fill="none" stroke="' + CITY[cid].color +
        '" stroke-width="' + (sel ? 2.2 : 1.5) + '" stroke-linecap="round" stroke-linejoin="round" opacity="' + (sel ? 1 : 0.62) + '"/>');
    });
    // solar-term markers (selected city, single mode)
    if (showTerms) {
      TERMS.forEach(function (t) {
        var r = D.rows[city][t.day - 1];
        var x = ax(r.solarNoon - 720), y = ay(r.declination);
        var off = { vernal: [8, -6, 'start'], summer: [9, -6, 'start'], autumn: [-8, 14, 'end'], winter: [-8, 4, 'end'] }[t.id];
        p.push('<g data-testid="analemma-term" data-term="' + t.id + '" data-day="' + t.day + '">' +
          '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="3.4" fill="' + PALETTE.amber + '" stroke="#141A3C" stroke-width="1.6"/>' +
          '<text x="' + (x + off[0]).toFixed(2) + '" y="' + (y + off[1]).toFixed(2) + '" text-anchor="' + off[2] + '" font-family="' + SANS +
          '" font-size="10" fill="' + PALETTE.ink + '" paint-order="stroke" stroke="#141A3C" stroke-width="3">' + esc(t.name) + '</text></g>');
      });
    }
    // current-day dots
    (compare ? CITY_IDS : [city]).forEach(function (cid) {
      var r = D.rows[cid][day - 1];
      var x = ax(r.solarNoon - 720), y = ay(r.declination);
      var sel = cid === city;
      p.push('<g data-testid="analemma-dot" data-city="' + cid + '" data-day="' + day + '" data-offset="' + (r.solarNoon - 720) + '" data-declination="' + r.declination + '">' +
        (sel ? '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="9.5" fill="none" stroke="' + CITY[cid].color + '" stroke-width="1.2" opacity="0.5"/>' : '') +
        '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="' + (sel ? 5 : 4) + '" fill="' + CITY[cid].color + '" stroke="#10152F" stroke-width="2"/></g>');
    });
    return p.join('\n');
  }

  // ------------------------------------------------------------ displayed values
  function displayedValues() {
    var rows = D.rows[state.city];
    if (!morph) {
      return {
        sunset: rows.map(function (r) { return r.sunset; }),
        sunrise: rows[state.day - 1].sunrise,
        sunsetDay: rows[state.day - 1].sunset
      };
    }
    var t = easeOutCubic(Math.min(1, (performance.now() - morph.t0) / MORPH_MS));
    var out = new Array(DAYS);
    for (var i = 0; i < DAYS; i++) out[i] = morph.from.sunset[i] + (morph.to.sunset[i] - morph.from.sunset[i]) * t;
    return {
      sunset: out,
      sunrise: morph.from.sunrise + (morph.to.sunrise - morph.from.sunrise) * t,
      sunsetDay: morph.from.sunsetDay + (morph.to.sunsetDay - morph.from.sunsetDay) * t
    };
  }

  // ------------------------------------------------------------------- render
  function render() {
    var rows = D.rows[state.city];
    var row = rows[state.day - 1];
    var term = TERM_BY_DAY[state.day] || null;
    var ext = EXTREMES[state.city];
    var disp = displayedValues();
    var prev = state.day > 1 ? rows[state.day - 2] : null;
    var delta = prev ? row.dayLength - prev.dayLength : null;

    // HTML readouts
    setText('[data-testid="readout-sunrise"]', fmtHM(row.sunrise));
    setText('[data-testid="readout-sunset"]', fmtHM(row.sunset));
    var deltaEl = $('[data-testid="readout-delta"]');
    if (deltaEl) {
      deltaEl.textContent = fmtDelta(delta);
      deltaEl.classList.toggle('is-up', delta !== null && delta > 0);
      deltaEl.classList.toggle('is-down', delta !== null && delta < 0);
    }
    var dayLabel = $('[data-testid="day-label"]');
    if (dayLabel) dayLabel.innerHTML = esc(fmtDate(state.day)) + (term ? ' <em>' + esc(term.name) + '</em>' : '');
    var slider = $('[data-testid="timeline"]');
    if (slider) {
      slider.value = String(state.day);
      slider.setAttribute('aria-valuetext', fmtDate(state.day) + (term ? ' ' + term.name : ''));
    }

    // city tabs / strip
    $all('[data-testid="city-tabs"] button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.city === state.city ? 'true' : 'false');
    });
    $all('[data-testid="strip-row"]').forEach(function (b) {
      var cid = b.dataset.city;
      var r = D.rows[cid][state.day - 1];
      b.dataset.selected = cid === state.city ? 'true' : 'false';
      b.dataset.compared = state.compare ? 'true' : 'false';
      b.setAttribute('aria-pressed', cid === state.city ? 'true' : 'false');
      var ss = $('[data-testid="strip-sunset"]', b);
      var dl = $('[data-testid="strip-daylength"]', b);
      if (ss) ss.textContent = fmtHM(r.sunset);
      if (dl) dl.textContent = fmtDur(r.dayLength);
    });
    setText('[data-testid="facts-city"]', CITY[state.city].name + ' · ' + YEAR);
    setText('[data-testid="fact-earliest"]', fmtRange(ext.earliest.start, ext.earliest.end) + ' · ' + ext.earliest.time);
    setText('[data-testid="fact-latest"]', fmtRange(ext.latest.start, ext.latest.end) + ' · ' + ext.latest.time);
    setText('[data-testid="fact-longest"]', fmtRange(ext.longest.start, ext.longest.end) + ' · ' + ext.longest.dur);
    setText('[data-testid="fact-shortest"]', fmtRange(ext.shortest.start, ext.shortest.end) + ' · ' + ext.shortest.dur);
    var daySunsets = CITY_IDS.map(function (cid) { return D.rows[cid][state.day - 1].sunset; });
    setText('[data-testid="strip-spread"]', '今日三城日落相差 ' + (Math.max.apply(null, daySunsets) - Math.min.apply(null, daySunsets)) + ' 分钟');

    // controls
    var playBtn = $('[data-testid="play"]');
    if (playBtn) {
      playBtn.setAttribute('aria-pressed', state.playing ? 'true' : 'false');
      playBtn.setAttribute('aria-label', state.playing ? '暂停年度动画' : '播放年度动画');
      var pt = $('.play-text', playBtn);
      if (pt) pt.textContent = state.playing ? '暂停' : '播放';
    }
    $all('.speeds button').forEach(function (b) {
      b.setAttribute('aria-pressed', Number(b.dataset.speed) === state.speed ? 'true' : 'false');
    });
    var cmpBtn = $('[data-testid="compare-toggle"]');
    if (cmpBtn) cmpBtn.setAttribute('aria-pressed', state.compare ? 'true' : 'false');
    var legend = $('[data-testid="compare-legend"]');
    if (legend) legend.hidden = !state.compare;

    // dial
    var angles = {};
    if (state.compare) {
      CITY_IDS.forEach(function (cid) {
        var r = D.rows[cid][state.day - 1];
        angles[cid] = { sunrise: r.sunrise, sunset: r.sunset };
      });
    } else {
      angles[state.city] = { sunrise: disp.sunrise, sunset: disp.sunsetDay };
    }
    var dialSvg = $('[data-testid="dial-svg"]');
    if (dialSvg) {
      dialSvg.innerHTML = dialMarkup({ day: state.day, city: state.city, compare: state.compare, angles: angles, term: term, row: row });
      dialSvg.setAttribute('aria-label', '24 小时日落时钟：' + CITY[state.city].name + ' ' + fmtDate(state.day) +
        '，日出 ' + fmtHM(row.sunrise) + '，日落 ' + fmtHM(row.sunset) + '，昼长 ' + fmtDur(row.dayLength));
    }

    // chart
    var L = chartLayout();
    chartL = L;
    var chartSvg = $('[data-testid="chart-svg"]');
    if (chartSvg) {
      chartSvg.setAttribute('viewBox', '0 0 ' + L.w + ' ' + L.h);
      chartSvg.innerHTML = chartMarkup({
        layout: L, day: state.day, city: state.city, compare: state.compare,
        sunsetArr: state.compare ? null : disp.sunset, ext: ext,
        showCallouts: !state.compare && !morph
      });
      chartSvg.setAttribute('aria-label', '2026 年' + CITY[state.city].name + '日落时刻曲线，' + fmtDate(state.day) + '日落 ' + fmtHM(row.sunset));
    }

    // analemma
    var anaSvg = $('[data-testid="analemma-svg"]');
    if (anaSvg) {
      anaSvg.innerHTML = analemmaMarkup({ day: state.day, city: state.city, compare: state.compare, showTerms: !state.compare });
      anaSvg.setAttribute('aria-label', '日行迹：' + CITY[state.city].name + ' ' + fmtDate(state.day) + '，太阳正午 ' + fmtHM(row.solarNoon) +
        '，太阳直射纬度 ' + row.declination.toFixed(2) + '°');
    }

    writeHash();
    if (!state.playing) updateLive();
  }

  function updateLive() {
    var el = $('[data-testid="live-region"]');
    if (!el) return;
    var row = D.rows[state.city][state.day - 1];
    var term = TERM_BY_DAY[state.day];
    el.textContent = fmtDate(state.day) + (term ? ' ' + term.name : '') + '，' + CITY[state.city].name +
      '日落 ' + fmtHM(row.sunset) + '，昼长 ' + fmtDur(row.dayLength) + '。';
  }

  // ---------------------------------------------------------------- URL state
  function hashString() {
    return 'city=' + state.city + '&day=' + state.day + '&compare=' + (state.compare ? '1' : '0');
  }
  function writeHash() {
    var now = performance.now();
    if (state.playing && now - lastHashAt < 400) return;
    lastHashAt = now;
    var h = '#' + hashString();
    if (location.hash === h) return;
    try { history.replaceState(null, '', h); }
    catch (e) { location.hash = h; }
  }
  function applyHash() {
    stopPlayback(false);
    cancelMorph();
    var p = new URLSearchParams(location.hash.replace(/^#/, ''));
    var cid = p.get('city');
    if (!CITY[cid]) cid = DEFAULT.city;
    var day = parseInt(p.get('day'), 10);
    if (!isFinite(day) || day < 1 || day > DAYS) day = DEFAULT.day;
    var cmp = p.get('compare');
    state.city = cid;
    state.day = day;
    state.dayFloat = day;
    state.compare = (cmp === '1' || cmp === 'true');
    state.playing = false;
    state.speed = state.speed || 1;
    morph = null;
    render();
  }

  // ----------------------------------------------------------------- playback
  function play() {
    if (state.playing) return;
    if (state.day >= DAYS) { state.day = 1; state.dayFloat = 1; }
    state.playing = true;
    lastTs = performance.now();
    render();
    playRaf = requestAnimationFrame(playTick);
  }
  function pause() {
    if (!state.playing) return;
    state.playing = false;
    if (playRaf) { cancelAnimationFrame(playRaf); playRaf = 0; }
    state.dayFloat = state.day;
    render();
  }
  function stopPlayback(renderNow) {
    if (state.playing) {
      state.playing = false;
      if (playRaf) { cancelAnimationFrame(playRaf); playRaf = 0; }
      state.dayFloat = state.day;
    }
    if (renderNow) render();
  }
  function togglePlay() { if (state.playing) pause(); else play(); }
  function playTick(ts) {
    if (!state.playing) { playRaf = 0; return; }
    var dt = Math.max(0, Math.min(ts - lastTs, 150));
    lastTs = ts;
    state.dayFloat += (dt / DURATION) * (DAYS - 1) * state.speed;
    if (state.dayFloat >= DAYS) {
      state.dayFloat = DAYS;
      state.day = DAYS;
      state.playing = false;
      playRaf = 0;
      render();
      return;
    }
    var nd = clamp(Math.round(state.dayFloat), 1, DAYS);
    if (nd !== state.day) {
      state.day = nd;
      render();
    }
    playRaf = requestAnimationFrame(playTick);
  }
  function setDay(day) {
    var d = clamp(Math.round(Number(day) || 1), 1, DAYS);
    stopPlayback(false);
    state.day = d;
    state.dayFloat = d;
    clearLinkStatus();
    hideTooltip();
    render();
  }
  function setSpeed(v) {
    state.speed = v;
    render();
  }

  // -------------------------------------------------------------- city / compare
  function clearLinkStatus() {
    var st = $('[data-testid="link-status"]');
    if (st) { st.textContent = ''; st.classList.remove('is-on'); }
  }
  function cancelMorph() {
    if (morphRaf) { cancelAnimationFrame(morphRaf); morphRaf = 0; }
    morph = null;
  }
  function switchCity(id) {
    if (!CITY[id] || id === state.city) return;
    stopPlayback(false);
    cancelMorph();
    hideTooltip();
    clearLinkStatus();
    if (reduceMotion || state.compare) {
      state.city = id;
      morph = null;
      render();
      return;
    }
    var from = displayedValues();
    var toRows = D.rows[id];
    var toRow = toRows[state.day - 1];
    state.city = id;
    morph = {
      from: from,
      to: { sunset: toRows.map(function (r) { return r.sunset; }), sunrise: toRow.sunrise, sunsetDay: toRow.sunset },
      t0: performance.now()
    };
    render();
    if (!morphRaf) morphRaf = requestAnimationFrame(morphStep);
  }
  function morphStep() {
    if (!morph) { morphRaf = 0; return; }
    var t = (performance.now() - morph.t0) / MORPH_MS;
    if (t >= 1) {
      morph = null;
      morphRaf = 0;
      render();
      return;
    }
    render();
    morphRaf = requestAnimationFrame(morphStep);
  }
  function toggleCompare() {
    stopPlayback(false);
    cancelMorph();
    hideTooltip();
    clearLinkStatus();
    state.compare = !state.compare;
    render();
  }

  // ------------------------------------------------------------------- tooltip
  function tooltipHtml(day) {
    var term = TERM_BY_DAY[day];
    var html = '<div class="tt-date">' + esc(fmtDate(day)) + (term ? ' · ' + esc(term.name) : '') + '</div>';
    var list = state.compare ? CITY_IDS : [state.city];
    list.forEach(function (cid) {
      var r = D.rows[cid][day - 1];
      html += '<div class="tt-row"><i class="legend-dot" style="background:' + CITY[cid].color + '"></i>' +
        '<span class="tt-city">' + esc(CITY[cid].name) + '</span><span>日落</span><b>' + fmtHM(r.sunset) + '</b>' +
        '<span>· 昼长</span><b>' + esc(fmtDur(r.dayLength)) + '</b></div>';
    });
    return html;
  }
  function chartDayFromEvent(e) {
    if (!chartL) return null;
    var L = chartL;
    var svg = $('[data-testid="chart-svg"]');
    if (!svg) return null;
    var pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    var m = svg.getScreenCTM();
    if (!m) return null;
    var u = pt.matrixTransform(m.inverse());
    if (u.x < L.x0 - 8 || u.x > L.x1 + 8 || u.y < L.y0 - 14 || u.y > L.y1 + 12) return null;
    var day = Math.round(1 + (u.x - L.x0) / (L.x1 - L.x0) * (DAYS - 1));
    return clamp(day, 1, DAYS);
  }
  function hideTooltip() {
    var tip = $('[data-testid="chart-tooltip"]');
    if (tip) tip.hidden = true;
    var layer = $('[data-testid="hover-layer"]');
    if (layer) layer.innerHTML = '';
  }
  function onChartMove(e) {
    var day = chartDayFromEvent(e);
    if (day === null) { hideTooltip(); return; }
    var L = chartL;
    var tip = $('[data-testid="chart-tooltip"]');
    var wrap = $('.chart-wrap');
    if (!tip || !wrap) return;
    tip.innerHTML = tooltipHtml(day);
    tip.dataset.day = String(day);
    tip.hidden = false;
    var wr = wrap.getBoundingClientRect();
    var tr = tip.getBoundingClientRect();
    var left = e.clientX - wr.left + 14;
    var top = e.clientY - wr.top - tr.height - 10;
    if (left + tr.width > wr.width - 4) left = e.clientX - wr.left - tr.width - 14;
    if (left < 4) left = 4;
    if (top < 4) top = e.clientY - wr.top + 14;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
    var layer = $('[data-testid="hover-layer"]');
    if (layer) {
      var x = chartX(day, L);
      var list = state.compare ? CITY_IDS : [state.city];
      var html = '<line data-testid="hover-line" data-day="' + day + '" x1="' + x.toFixed(2) + '" y1="' + L.y0 + '" x2="' + x.toFixed(2) + '" y2="' + L.y1 +
        '" stroke="rgba(255,210,122,0.55)" stroke-width="1" stroke-dasharray="2 3"/>';
      list.forEach(function (cid) {
        html += '<circle data-testid="hover-dot" data-city="' + cid + '" cx="' + x.toFixed(2) + '" cy="' + chartY(D.rows[cid][day - 1].sunset, L).toFixed(2) +
          '" r="3.2" fill="' + CITY[cid].color + '" stroke="#10152F" stroke-width="1.5"/>';
      });
      layer.innerHTML = html;
    }
  }
  function onChartLeave() { hideTooltip(); }
  function onChartClick(e) {
    var day = chartDayFromEvent(e);
    if (day === null) return;
    hideTooltip();
    setDay(day);
  }

  // -------------------------------------------------------------------- export
  function download(name, text, mime) {
    var blob = new Blob([text], { type: mime });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { a.remove(); URL.revokeObjectURL(url); }, 1500);
  }
  function buildCsv() {
    var rows = D.rows[state.city];
    var cityName = CITY[state.city].name;
    var lines = ['date,city,sunrise,sunset,day_length_minutes,change_minutes,solar_noon,equation_of_time_minutes,declination_deg'];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var change = i === 0 ? 0 : r.dayLength - rows[i - 1].dayLength;
      lines.push([r.date, cityName, fmtHM(r.sunrise), fmtHM(r.sunset), r.dayLength, change,
        fmtHM(r.solarNoon), r.eot.toFixed(1), r.declination.toFixed(2)].join(','));
    }
    return lines.join('\r\n') + '\r\n';
  }
  function exportCsv() {
    download('sunset-2026-' + state.city + '.csv', '\ufeff' + buildCsv(), 'text/csv;charset=utf-8');
  }
  function posterSvg() {
    var rows = D.rows[state.city];
    var row = rows[state.day - 1];
    var term = TERM_BY_DAY[state.day] || null;
    var ext = EXTREMES[state.city];
    var L = DESKTOP_CHART;
    var angles = {};
    if (state.compare) {
      CITY_IDS.forEach(function (cid) {
        var r = D.rows[cid][state.day - 1];
        angles[cid] = { sunrise: r.sunrise, sunset: r.sunset };
      });
    } else {
      angles[state.city] = { sunrise: row.sunrise, sunset: row.sunset };
    }
    var dial = dialMarkup({ day: state.day, city: state.city, compare: state.compare, angles: angles, term: term, row: row });
    var chart = chartMarkup({
      layout: L, day: state.day, city: state.city, compare: state.compare,
      sunsetArr: rows.map(function (r) { return r.sunset; }), ext: ext, showCallouts: !state.compare
    });
    var ana = analemmaMarkup({ day: state.day, city: state.city, compare: state.compare, showTerms: !state.compare });
    var delta = state.day > 1 ? row.dayLength - rows[state.day - 2].dayLength : null;
    var W = 1200, H = 960;
    var p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<title>日落之前 · ' + esc(CITY[state.city].name) + ' · ' + esc(fmtDate(state.day)) + '</title>');
    p.push('<defs>' +
      '<radialGradient id="posterGlowA" cx="8%" cy="0%" r="72%"><stop offset="0%" stop-color="#FF9650" stop-opacity="0.24"/><stop offset="100%" stop-color="#FF9650" stop-opacity="0"/></radialGradient>' +
      '<radialGradient id="posterGlowB" cx="96%" cy="0%" r="66%"><stop offset="0%" stop-color="#6876E0" stop-opacity="0.26"/><stop offset="100%" stop-color="#6876E0" stop-opacity="0"/></radialGradient>' +
      '</defs>');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#0A0E22"/>');
    p.push('<rect width="' + W + '" height="' + H + '" fill="url(#posterGlowA)"/>');
    p.push('<rect width="' + W + '" height="' + H + '" fill="url(#posterGlowB)"/>');
    // header
    p.push('<text x="60" y="60" font-family="' + SANS + '" font-size="11" fill="#FFB454" letter-spacing="3">2026 · 三座城市的 365 次日落</text>');
    p.push('<text x="60" y="112" font-family="' + SERIF + '" font-size="46" font-weight="600" fill="#F6F0E4" letter-spacing="5">日落之前</text>');
    p.push('<text x="60" y="142" font-family="' + SANS + '" font-size="12.5" fill="#A7AFD0">同一天，上海、哈尔滨与三亚的日落最多相差近三小时。</text>');
    var headRight = (state.compare ? '三城对比' : CITY[state.city].name) + ' · ' + fmtDate(state.day) + (term ? ' · ' + term.name : '');
    p.push('<text x="1140" y="86" text-anchor="end" font-family="' + SERIF + '" font-size="23" font-weight="600" fill="#F6F0E4" letter-spacing="1">' + esc(headRight) + '</text>');
    p.push('<text x="1140" y="114" text-anchor="end" font-family="' + SANS + '" font-size="12.5" fill="#A7AFD0">日落 ' + fmtHM(row.sunset) + ' · 日出 ' + fmtHM(row.sunrise) + ' · 昼长 ' + esc(fmtDur(row.dayLength)) + '</text>');
    p.push('<text x="1140" y="138" text-anchor="end" font-family="' + SANS + '" font-size="10" fill="#6F78A2" letter-spacing="2">日晷 SUN-DIAL · 2026 年度数据动画</text>');
    p.push('<line x1="60" y1="158" x2="1140" y2="158" stroke="rgba(246,240,228,0.12)" stroke-width="1"/>');
    // dial
    p.push('<g transform="translate(54 176) scale(0.74)">' + dial + '</g>');
    p.push('<text x="64" y="522" font-family="' + SANS + '" font-size="10.5" fill="#6F78A2" letter-spacing="2">日出</text>');
    p.push('<text x="64" y="547" font-family="' + SERIF + '" font-size="21" font-weight="600" fill="#F6F0E4">' + fmtHM(row.sunrise) + '</text>');
    p.push('<text x="170" y="522" font-family="' + SANS + '" font-size="10.5" fill="#6F78A2" letter-spacing="2">日落</text>');
    p.push('<text x="170" y="547" font-family="' + SERIF + '" font-size="21" font-weight="600" fill="#F6F0E4">' + fmtHM(row.sunset) + '</text>');
    p.push('<text x="276" y="522" font-family="' + SANS + '" font-size="10.5" fill="#6F78A2" letter-spacing="2">较昨日</text>');
    p.push('<text x="276" y="547" font-family="' + SERIF + '" font-size="21" font-weight="600" fill="#F6F0E4">' + esc(fmtDelta(delta)) + '</text>');
    // chart
    p.push('<g transform="translate(368 170) scale(0.98)">' + chart + '</g>');
    // analemma
    p.push('<text x="60" y="600" font-family="' + SERIF + '" font-size="17" font-weight="600" fill="#F6F0E4" letter-spacing="2">日行迹</text>');
    p.push('<text x="60" y="618" font-family="' + SANS + '" font-size="10" fill="#6F78A2">太阳正午的钟表偏差 × 太阳直射纬度；一年画出一个 8 字。</text>');
    p.push('<g transform="translate(48 634) scale(0.8)">' + ana + '</g>');
    // annual facts
    p.push('<text x="400" y="606" font-family="' + SERIF + '" font-size="17" font-weight="600" fill="#F6F0E4" letter-spacing="2">年度档案 · ' + esc(CITY[state.city].name) + '</text>');
    p.push('<line x1="400" y1="620" x2="1140" y2="620" stroke="rgba(246,240,228,0.10)" stroke-width="1"/>');
    var facts = [
      ['最早日落', fmtRange(ext.earliest.start, ext.earliest.end) + ' · ' + ext.earliest.time],
      ['最晚日落', fmtRange(ext.latest.start, ext.latest.end) + ' · ' + ext.latest.time],
      ['最长昼', fmtRange(ext.longest.start, ext.longest.end) + ' · ' + ext.longest.dur],
      ['最短昼', fmtRange(ext.shortest.start, ext.shortest.end) + ' · ' + ext.shortest.dur]
    ];
    facts.forEach(function (f, i) {
      var fx = i % 2 === 0 ? 400 : 770;
      var fy = i < 2 ? 652 : 710;
      p.push('<text x="' + fx + '" y="' + fy + '" font-family="' + SANS + '" font-size="10.5" fill="#6F78A2" letter-spacing="2">' + esc(f[0]) + '</text>');
      p.push('<text x="' + fx + '" y="' + (fy + 24) + '" font-family="' + SERIF + '" font-size="16" font-weight="600" fill="#F6F0E4">' + esc(f[1]) + '</text>');
    });
    p.push('<text x="400" y="776" font-family="' + SANS + '" font-size="11" fill="#A7AFD0">日落跨度 ' + esc(fmtDur(ext.latest.value - ext.earliest.value)) +
      ' · 昼长跨度 ' + esc(fmtDur(ext.longest.value - ext.shortest.value)) + '</text>');
    p.push('<text x="400" y="800" font-family="' + SANS + '" font-size="9.5" fill="#6F78A2">极值按分钟取整后的并列日期区间统计；最早日落并不在冬至。</text>');
    // footer
    p.push('<line x1="60" y1="912" x2="1140" y2="912" stroke="rgba(246,240,228,0.12)" stroke-width="1"/>');
    p.push('<text x="60" y="936" font-family="' + SANS + '" font-size="10" fill="#6F78A2">数据：2026 年逐日太阳位置计算（NOAA 近似，UTC+8，含 -0.833° 折射修正）；合成数据，不含真实观测与个人信息。</text>');
    p.push('<text x="1140" y="936" text-anchor="end" font-family="' + SANS + '" font-size="10" fill="#6F78A2" letter-spacing="1">日晷 SUN-DIAL · 2026</text>');
    p.push('</svg>');
    return p.join('\n');
  }
  function exportSvg() {
    var row = D.rows[state.city][state.day - 1];
    var stamp = row.date.slice(5, 7) + row.date.slice(8, 10);
    download('sunset-2026-' + state.city + '-' + stamp + '.svg', posterSvg(), 'image/svg+xml;charset=utf-8');
  }
  function copyLink() {
    var url = location.href.split('#')[0] + '#' + hashString();
    var st = $('[data-testid="link-status"]');
    function done(ok) {
      if (!st) return;
      st.textContent = (ok ? '已复制：' : '请手动复制：') + url;
      st.classList.add('is-on');
    }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = url;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      ta.remove();
      done(ok);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { done(true); }, fallback);
    } else {
      fallback();
    }
  }

  // ------------------------------------------------------------------- events
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('button') : null;
    if (!t) return;
    if (t.closest('[data-testid="city-tabs"]') && t.dataset.city) { switchCity(t.dataset.city); return; }
    if (t.matches('[data-testid="strip-row"]')) { switchCity(t.dataset.city); return; }
    if (t.matches('[data-testid="compare-toggle"]')) { toggleCompare(); return; }
    if (t.matches('[data-testid="play"]')) { togglePlay(); return; }
    if (t.dataset.speed) { setSpeed(Number(t.dataset.speed)); return; }
    if (t.matches('[data-testid="export-svg"]')) { exportSvg(); return; }
    if (t.matches('[data-testid="export-csv"]')) { exportCsv(); return; }
    if (t.matches('[data-testid="copy-link"]')) { copyLink(); return; }
  });

  var sliderEl = $('[data-testid="timeline"]');
  if (sliderEl) {
    sliderEl.addEventListener('input', function () { setDay(Number(sliderEl.value)); });
  }
  window.addEventListener('keydown', function (e) {
    var t = e.target || {};
    var tag = (t.tagName || '').toLowerCase();
    var isRange = tag === 'input' && t.type === 'range';
    var isButton = tag === 'button';
    if (e.key === ' ' || e.code === 'Space') {
      if (isButton || isRange || tag === 'input' || tag === 'textarea' || tag === 'select') return;
      e.preventDefault();
      togglePlay();
      return;
    }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      if (isRange) return;
      e.preventDefault();
      setDay(state.day + (e.key === 'ArrowRight' ? 1 : -1));
      return;
    }
    if (e.key === 'Home' || e.key === 'End') {
      if (isRange) return;
      e.preventDefault();
      setDay(e.key === 'Home' ? 1 : DAYS);
    }
  });

  var chartSvgEl = $('[data-testid="chart-svg"]');
  if (chartSvgEl) {
    chartSvgEl.addEventListener('mousemove', onChartMove);
    chartSvgEl.addEventListener('mouseleave', onChartLeave);
    chartSvgEl.addEventListener('click', onChartClick);
  }

  var resizeTimer = 0;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () { hideTooltip(); render(); }, 120);
  });
  window.addEventListener('hashchange', applyHash);

  var rmq = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  if (rmq) {
    reduceMotion = rmq.matches;
    if (rmq.addEventListener) rmq.addEventListener('change', function (e) { reduceMotion = e.matches; });
    else if (rmq.addListener) rmq.addListener(function (e) { reduceMotion = e.matches; });
  }

  // -------------------------------------------------------------------- boot
  // Month ticks under the slider follow real day-of-year positions (months differ in length).
  $all('.month-ticks span').forEach(function (el, i) {
    var pct = ((MONTH_STARTS[i] - 1) / (DAYS - 1)) * 100;
    el.style.left = pct + '%';
    el.style.transform = i === 0 ? 'none' : 'translateX(-50%)';
  });
  applyHash();
})();
