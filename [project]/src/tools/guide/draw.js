// Draws a stage's geometry (window.GEO) as an ink map on parchment, on <canvas id=c>.
(function () {
	var G = window.GEO, V = G.v, F = G.f;
	var seed = 11;
	function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
	function rr(a, b) { return a + rnd() * (b - a); }

	// ---- faces that count, and the part of the map they cover --------------------------
	var faces = F.filter(function (f) { return G.vis[f[3]] && f[4] <= 4096; });	// no ceilings
	var minx = 1e9, maxx = -1e9, minz = 1e9, maxz = -1e9;
	faces.forEach(function (f) {
		for (var k = 0; k < 3; k++) { var v = V[f[k]]; minx = Math.min(minx, v[0]); maxx = Math.max(maxx, v[0]); minz = Math.min(minz, v[2]); maxz = Math.max(maxz, v[2]); }
	});
	var pad = (maxx - minx) * G.pad;
	minx -= pad; maxx += pad; minz -= pad; maxz += pad;
	var W = 2200, S = W / (maxx - minx), H = Math.round((maxz - minz) * S);
	function px(v) { return (v[0] - minx) * S; }
	function py(v) { return (maxz - v[2]) * S; }

	// ---- height buffer (top view, highest wins) ----------------------------------------
	var N = W * H, Z = new Float32Array(N).fill(-1e9), Mt = new Int16Array(N);
	faces.forEach(function (f) {
		var a = V[f[0]], b = V[f[1]], c = V[f[2]];
		var x0 = px(a), y0 = py(a), x1 = px(b), y1 = py(b), x2 = px(c), y2 = py(c);
		var d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
		if (Math.abs(d) < 1e-6) return;
		var lx = Math.max(0, Math.floor(Math.min(x0, x1, x2))), hx = Math.min(W - 1, Math.ceil(Math.max(x0, x1, x2)));
		var ly = Math.max(0, Math.floor(Math.min(y0, y1, y2))), hy = Math.min(H - 1, Math.ceil(Math.max(y0, y1, y2)));
		for (var y = ly; y <= hy; y++) for (var x = lx; x <= hx; x++) {
			var w0 = ((y1 - y2) * (x + .5 - x2) + (x2 - x1) * (y + .5 - y2)) / d;
			var w1 = ((y2 - y0) * (x + .5 - x2) + (x0 - x2) * (y + .5 - y2)) / d;
			var w2 = 1 - w0 - w1;
			if (w0 < -.002 || w1 < -.002 || w2 < -.002) continue;
			var h = w0 * a[1] + w1 * b[1] + w2 * c[1], i = y * W + x;
			if (h > Z[i]) { Z[i] = h; Mt[i] = f[3]; }
		}
	});
	var land = new Uint8Array(N);
	for (var i = 0; i < N; i++) land[i] = Z[i] > -1e8 ? 1 : 0;
	// the usual ground height: the most frequent one
	var hist = {};
	for (i = 0; i < N; i += 7) if (land[i]) { var k = Math.round(Z[i] / 8); hist[k] = (hist[k] || 0) + 1; }
	var ground = 8 * +Object.keys(hist).sort(function (a, b) { return hist[b] - hist[a]; })[0];

	var rock = new Uint8Array(N);
	for (i = 0; i < N; i++) rock[i] = land[i] && G.rock[Mt[i]] && Z[i] > ground + 25 ? 1 : 0;

	// ---- canvas, paper -----------------------------------------------------------------
	var cv = document.getElementById('c'); cv.width = W; cv.height = H;
	var g = cv.getContext('2d');
	function noise(cell) {
		var gw = Math.ceil(W / cell) + 2, gh = Math.ceil(H / cell) + 2, t = new Float32Array(gw * gh);
		for (var i = 0; i < t.length; i++) t[i] = rnd();
		return function (x, y) {
			var fx = x / cell, fy = y / cell, ix = fx | 0, iy = fy | 0, tx = fx - ix, ty = fy - iy, j = iy * gw + ix;
			tx = tx * tx * (3 - 2 * tx); ty = ty * ty * (3 - 2 * ty);
			return (t[j] * (1 - tx) + t[j + 1] * tx) * (1 - ty) + (t[j + gw] * (1 - tx) + t[j + gw + 1] * tx) * ty;
		};
	}
	var n1 = noise(260), n2 = noise(70), n3 = noise(3), grain = noise(2), grain2 = noise(5);
	var kv = (H - 1) / ((W + H) * .7072);		// the diagonal, squeezed into the noise's range
	function streak(n, x, y) { return n((x + H - y) * .022, (x + y) * .7071 * kv) - .5; }
	var img = g.createImageData(W, H), D = img.data;
	for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) {
		i = y * W + x;
		var t = 1 + (n1(x, y) - .5) * .20 + (n2(x, y) - .5) * .09 + (n3(x, y) - .5) * .06 + streak(grain, x, y) * .12 + streak(grain2, x, y) * .06;
		var r = 212, gr = 184, bl = 128;
		if (land[i]) {
			var up = Math.max(-1, Math.min(1, (Z[i] - ground) / 260));
			// ground is the lightest paper; what stands above it gets a warm wash
			if (rock[i]) { r = 217; gr = 189; bl = 132; }
			else {
				var mix = Math.max(0, Math.min(1, (up - .2) / .22));
				r = 226 - (20 + 16 * up) * mix; gr = 201 - (27 + 18 * up) * mix; bl = 147 - (31 + 16 * up) * mix;
			}
			// soft light from the north-west
			if (x > 2 && y > 2 && land[i - 2 * W - 2] && !rock[i]) t *= 1 + Math.max(-.14, Math.min(.12, (Z[i] - Z[i - 2 * W - 2]) / 420));
		}
		if (rock[i] && x > 9 && y > 9 && land[i - 9 * W - 9]) t *= 1 + Math.max(-.20, Math.min(.10, (Z[i] - Z[i - 9 * W - 9]) / 420));
		// worn, darker edge of the sheet
		var rim = Math.min(x, y, W - 1 - x, H - 1 - y) + (n2(x, y) - .5) * 70;
		if (rim < 70) t *= 1 - (70 - Math.max(rim, 0)) / 70 * .24;
		var vg = Math.hypot((x - W / 2) / (W / 2), (y - H / 2) / (H / 2));
		t *= 1 - Math.max(0, vg - .7) * .28;
		D[4 * i] = r * t; D[4 * i + 1] = gr * t; D[4 * i + 2] = bl * t; D[4 * i + 3] = 255;
	}
	g.putImageData(img, 0, 0);

	// ---- strokes -----------------------------------------------------------------------
	var INK = '#1f1308';
	g.lineCap = 'round'; g.lineJoin = 'round';
	// a pen stroke: the line, slightly unsteady
	function pen(pts, width, alpha, wob) {
		g.strokeStyle = INK; g.globalAlpha = alpha; g.lineWidth = width;
		g.beginPath();
		for (var i = 0; i < pts.length; i++) {
			var x = pts[i][0] + rr(-wob, wob), y = pts[i][1] + rr(-wob, wob);
			if (i) g.lineTo(x, y); else g.moveTo(x, y);
		}
		g.stroke(); g.globalAlpha = 1;
	}
	// a brush stroke: swells and thins, wanders a little, and ends in points when tapered
	function brush(pts, width, alpha, wob, taper) {
		var p = [], total = 0, d = [0];
		for (var i = 1; i < pts.length; i++) {
			var a = pts[i - 1], b = pts[i], n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 5));
			for (var k = i > 1 ? 1 : 0; k <= n; k++) p.push([a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]);
		}
		for (i = 1; i < p.length; i++) d.push(total += Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]));
		if (total < 2) return;
		var f1 = rr(0, 7), f2 = rr(0, 7), f3 = rr(0, 7), l = [], r = [];
		for (i = 0; i < p.length; i++) {
			var q = p[Math.max(0, i - 1)], s = p[Math.min(p.length - 1, i + 1)], m = Math.hypot(s[0] - q[0], s[1] - q[1]) || 1;
			var nx = -(s[1] - q[1]) / m, ny = (s[0] - q[0]) / m;
			var off = wob * (Math.sin(d[i] / 31 + f1) * .7 + Math.sin(d[i] / 11 + f2) * .4) + rr(-.35, .35);
			var w = width / 2 * (.78 + .34 * Math.sin(d[i] / 19 + f3) + rr(-.1, .1));
			if (taper) w *= Math.pow(Math.max(.02, taper === 1 ? 1 - d[i] / total : Math.sin(Math.PI * d[i] / total)), .6);
			l.push([p[i][0] + nx * (off + w), p[i][1] + ny * (off + w)]);
			r.push([p[i][0] + nx * (off - w), p[i][1] + ny * (off - w)]);
		}
		g.fillStyle = INK; g.globalAlpha = alpha; g.beginPath();
		l.concat(r.reverse()).forEach(function (q, i) { if (i) g.lineTo(q[0], q[1]); else g.moveTo(q[0], q[1]); });
		g.closePath(); g.fill(); g.globalAlpha = 1;
	}
	// hatched shadow on the far side of everything tall (light from the north-west)
	var shade = new Uint8Array(N);
	for (y = 0; y < H; y++) for (x = 0; x < W; x++) {
		i = y * W + x;
		if (!land[i]) continue;
		for (var s = 3; s <= 27; s += 3) {
			if (x < s || y < s) break;
			var j = i - s * W - s;
			if (land[j] && Z[j] - Z[i] > 45 + s * 3.2) { shade[i] = 1; break; }
		}
	}
	for (var c = 0; c < W + H; c += 9) {		// 45 degree hatch lines
		var from = null;
		for (x = Math.max(0, c - H + 1); x <= Math.min(W, c); x++) {
			y = c - x;
			var on = x < W && y >= 0 && y < H && shade[y * W + x];
			if (on && !from) from = [x, y];
			if (!on && from) { if (Math.abs(x - from[0]) > 2) brush([from, [x, y]], rr(1.6, 2.8), rr(.42, .62), .8, 1); from = null; }
		}
	}

	// ---- creases of the mesh that can be seen from above ---------------------------------
	function normal(f) {
		var a = V[f[0]], b = V[f[1]], c = V[f[2]];
		var ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
		var nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, l = Math.hypot(nx, ny, nz) || 1;
		return [nx / l, ny / l, nz / l];
	}
	var edges = new Map();
	faces.forEach(function (f) {
		var n = normal(f);
		for (var k = 0; k < 3; k++) {
			var a = V[f[k]], b = V[f[(k + 1) % 3]];
			var ka = Math.round(a[0]) + ',' + Math.round(a[1]) + ',' + Math.round(a[2]), kb = Math.round(b[0]) + ',' + Math.round(b[1]) + ',' + Math.round(b[2]);
			var key = ka < kb ? ka + '|' + kb : kb + '|' + ka, e = edges.get(key);
			if (!e) edges.set(key, { a: a, b: b, n: n, m: f[3], faces: 1, sharp: 0 });
			else {
				e.faces++;
				var dot = Math.abs(n[0] * e.n[0] + n[1] * e.n[1] + n[2] * e.n[2]);
				e.sharp = Math.max(e.sharp, 1 - dot);
				if (f[3] !== e.m) e.mat = 1;
			}
		}
	});
	function zAt(x, y) { x |= 0; y |= 0; return x < 0 || y < 0 || x >= W || y >= H ? -1e9 : Z[y * W + x]; }
	var drawn = new Set();
	edges.forEach(function (e) {
		if ((e.faces > 1 && e.sharp < .22 && !e.mat)) return;
		var ax = px(e.a), ay = py(e.a), bx = px(e.b), by = py(e.b), len = Math.hypot(bx - ax, by - ay);
		if (len < 5) return;
		var pk = [ax, ay, bx, by].map(function (v) { return Math.round(v / 3); }).join(',');
		if (drawn.has(pk)) return;
		drawn.add(pk);
		var nx = -(by - ay) / len, ny = (bx - ax) / len, run = [], step = 0;
		var steps = Math.ceil(len / 3);
		function flush() {
			if (run.length > 1) {
				var w = step > 130 ? 5.2 : step > 45 ? 3.6 : 1.6, al = step > 45 ? .92 : step > 12 ? .6 : .2;
				var ends = [run[0], run[run.length - 1]];
				if (!G.rock[e.m]) brush(ends, w, al, 1.3, 0);
				else if (e.sharp > .1 && len > 16) brush(ends, 1.6 + Math.min(3.4, e.sharp * 7), .8, 5, 2);	// a crag's rib
			}
			run = []; step = 0;
		}
		for (var s = 0; s <= steps; s++) {
			var t = s / steps, x = ax + (bx - ax) * t, y = ay + (by - ay) * t, h = e.a[1] + (e.b[1] - e.a[1]) * t;
			var top = Math.max(zAt(x, y), -1e9), l = zAt(x + nx * 3, y + ny * 3), r = zAt(x - nx * 3, y - ny * 3);
			// seen if nothing lies clearly above it on at least one side
			if (Math.min(top, l, r) > h + 14) { flush(); continue; }
			run.push([x, y]);
			step = Math.max(step, Math.abs(Math.max(l, ground - 200) - Math.max(r, ground - 200)));
		}
		flush();
	});

	// ---- rock: hachures running downhill, and the foot of the cliff --------------------
	function smooth(x, y) {
		var sum = 0, n = 0;
		for (var yy = -8; yy <= 8; yy += 4) for (var xx = -8; xx <= 8; xx += 4) { var v = zAt(x + xx, y + yy); if (v > -1e8) { sum += v; n++; } }
		return n ? sum / n : ground;
	}
	for (y = 6; y < H - 6; y += 17) for (x = 6; x < W - 6; x += 17) {
		var hx = x + rr(-7, 7), hy = y + rr(-7, 7);
		if (!rock[(hy | 0) * W + (hx | 0)]) continue;
		var gx = smooth(hx + 7, hy) - smooth(hx - 7, hy), gy = smooth(hx, hy + 7) - smooth(hx, hy - 7), m = Math.hypot(gx, gy);
		if (m < 4) continue;
		var dx = -gx / m, dy = -gy / m, len = Math.min(44, 12 + m * .5);
		if (dx + dy < .2 && rnd() < .8) continue;		// lit side: mostly bare paper
		brush([[hx - dx * len / 2, hy - dy * len / 2], [hx + rr(-3, 3), hy + rr(-3, 3)], [hx + dx * len / 2, hy + dy * len / 2]], rr(1.8, 3.2), .62, 1.5, 1);
	}
	for (y = 2; y < H - 2; y += 2) for (x = 2; x < W - 2; x += 2) {
		i = y * W + x;
		if (rock[i] && (!rock[i - 2] || !rock[i + 2] || !rock[i - 2 * W] || !rock[i + 2 * W])) {
			g.fillStyle = INK; g.globalAlpha = .8; g.beginPath(); g.arc(x + rr(-.6, .6), y + rr(-.6, .6), rr(1.1, 2.5), 0, 7); g.fill(); g.globalAlpha = 1;
		}
	}

	// ---- outline of the land -----------------------------------------------------------
	var C = 4, gw = Math.floor(W / C), gh = Math.floor(H / C);
	function solid(x, y) { return x >= 0 && y >= 0 && x < gw && y < gh && land[(y * C) * W + x * C] ? 1 : 0; }
	var segs = new Map();
	for (y = -1; y < gh; y++) for (x = -1; x < gw; x++) {
		var code = solid(x, y) | solid(x + 1, y) << 1 | solid(x + 1, y + 1) << 2 | solid(x, y + 1) << 3;
		var T = [x + .5, y], R = [x + 1, y + .5], B = [x + .5, y + 1], L = [x, y + .5];
		var list = { 1: [[L, T]], 2: [[T, R]], 3: [[L, R]], 4: [[R, B]], 5: [[L, T], [R, B]], 6: [[T, B]], 7: [[L, B]], 8: [[B, L]], 9: [[B, T]], 10: [[T, R], [B, L]], 11: [[B, R]], 12: [[R, L]], 13: [[R, T]], 14: [[T, L]] }[code];
		(list || []).forEach(function (s) {
			s.forEach(function (p, i) { var k = p[0] + ',' + p[1]; if (!segs.has(k)) segs.set(k, []); segs.get(k).push(s[1 - i]); });
		});
	}
	var seen = new Set();
	segs.forEach(function (_, start) {
		if (seen.has(start)) return;
		var chain = [], cur = start;
		while (cur && !seen.has(cur)) {
			seen.add(cur);
			var p = cur.split(',').map(Number); chain.push([(p[0]) * C + 1, p[1] * C + 1]);
			var next = segs.get(cur).find(function (q) { return !seen.has(q[0] + ',' + q[1]); });
			cur = next && next[0] + ',' + next[1];
		}
		if (chain.length < 12) return;
		// smooth, then draw: a heavy line, a thin echo outside and short rock strokes
		var sm = chain.map(function (p, i) {
			var a = chain[Math.max(0, i - 2)], b = chain[Math.min(chain.length - 1, i + 2)];
			return [(a[0] + 2 * p[0] + b[0]) / 4, (a[1] + 2 * p[1] + b[1]) / 4];
		});
		sm.push(sm[0]);
		var thin = sm.filter(function (_, i) { return i % 2 === 0 || i === sm.length - 1; });
		brush(thin, 7.5, .95, 2.5, 0);
		brush(thin, 2, .55, 6, 0);
		for (var i = 2; i < thin.length - 2; i += 2) {
			var a = thin[i - 1], b = thin[i + 1], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1;
			var nx = -dy / l, ny = dx / l;
			if (zAt(thin[i][0] + nx * 9, thin[i][1] + ny * 9) > -1e8) { nx = -nx; ny = -ny; }
			if (rnd() < .22) {
				var len = rr(14, 46);
				brush([[thin[i][0] + nx * 3, thin[i][1] + ny * 3], [thin[i][0] + nx * len + rr(-3, 3), thin[i][1] + ny * len + rr(2, 12)]], rr(2, 4.5), .75, 2, 1);
			}
		}
	});

	// ---- mountains on the empty paper: a few large ones, ridges running down and forking ---
	function free(x, y, r) {
		for (var yy = y - r * .25; yy <= y + r; yy += 12) for (var xx = x - r; xx <= x + r; xx += 12)
			if (xx >= 0 && yy >= 0 && xx < W && yy < H && land[(yy | 0) * W + (xx | 0)]) return false;
		return true;
	}
	function open(x, y) { x |= 0; y |= 0; return x < 0 || y < 0 || x >= W || y >= H || !land[y * W + x]; }
	function ridge(x, y, dir, len, width, depth) {
		var pts = [[x, y]], step = 16, turn = 0;
		for (var s = 0; s < len; s += step) {
			turn = turn * .5 + rr(-.42, .42);
			dir += turn * .55 + (Math.PI / 2 - dir) * .015;
			x += Math.cos(dir) * step; y += Math.sin(dir) * step * .8;
			if (!open(x + Math.cos(dir) * 26, y + Math.sin(dir) * 26)) break;		// stops short of the land
			pts.push([x, y]);
			if (depth < 2 && s > len * .15 && rnd() < (depth ? .06 : .15)) {
				var side = rnd() < .5 ? -1 : 1;
				ridge(x, y, dir + side * rr(.45, .95), (len - s) * rr(.35, .7), width * .62, depth + 1);
			}
		}
		if (pts.length > 2) brush(pts, width, .88, 2, 1);
	}
	var peaks = [];
	for (var tries = 0; tries < 6000 && peaks.length < 11; tries++) {
		var p = { x: rr(W * .02, W * .98), y: rr(H * .03, H * .93), r: tries < 4000 ? rr(260, 420) : rr(130, 200) };
		if (!free(p.x, p.y, p.r * .62)) continue;
		if (peaks.some(function (q) { return Math.hypot(q.x - p.x, (q.y - p.y) * 1.2) < (q.r + p.r) * .82; })) continue;
		peaks.push(p);
	}
	peaks.forEach(function (p) {
		var n = p.r > 200 ? 5 : 4, big = p.r > 200 ? 9 : 6;
		for (var k = 0; k < n; k++) {
			var shoulder = k === 0 || k === n - 1;
			ridge(p.x, p.y, .3 + (Math.PI - .6) * (k + (shoulder ? .5 * (k ? 1.7 : .3) : rr(.2, .8))) / n, p.r * (shoulder ? rr(1.1, 1.5) : rr(.45, .9)), shoulder ? big : big * .7, 0);
		}
		for (k = 0; k < p.r / 9; k++) {		// strokes under the summit, on the dark side
			var a = rr(.35, 1.25), d = rr(.08, .5) * p.r, x = p.x + Math.cos(a) * d, y = p.y + Math.sin(a) * d * .8, l = rr(14, 46);
			brush([[x, y], [x + l * .55, y + l]], rr(1.5, 2.6), .5, 1.5, 1);
		}
	});
	// pebbles and paper fibres
	for (i = 0; i < 2600; i++) {
		x = rr(0, W); y = rr(0, H);
		if (land[(y | 0) * W + (x | 0)]) { if (Math.abs(Z[(y | 0) * W + (x | 0)] - ground) < 20 && rnd() < .5) pen([[x, y], [x + rr(1, 4), y + rr(-1, 1)]], 1.4, .25, 0); }
		else pen([[x, y], [x + rr(8, 26), y - rr(5, 18)]], .7, .16, .4);
	}
	document.title = 'done ' + W + 'x' + H + ' ' + JSON.stringify([minx, minz, maxx, maxz]);
	window.BOUNDS = [minx, minz, maxx, maxz];
})();
