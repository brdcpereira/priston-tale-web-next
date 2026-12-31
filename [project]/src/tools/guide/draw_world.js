// Draws the world (window.LAND, made by export_world.py) as a painted map, on <canvas id=c>.
(function () {
	var L = window.LAND, U = L.unit, V = window.VIEW, W = window.PXW;		// VIEW: x0, z0, x1, z1 in game units
	var S = W / (V[2] - V[0]), H = Math.round((V[3] - V[1]) * S);
	var seed = 5;
	function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }
	function rr(a, b) { return a + rnd() * (b - a); }

	// how each area looks: ground colour, relief, what grows, how thick
	var B = {
		forest: { c: [104, 126, 70], rel: .5 }, town: { c: [122, 138, 78], rel: .3 }, ruin: { c: [128, 130, 92], rel: .5 },
		dead: { c: [98, 92, 90], rel: .7 }, sand: { c: [217, 188, 128], rel: .45 }, iron: { c: [138, 90, 56], rel: 1.1 },
		ice: { c: [222, 228, 236], rel: 1.15 }, fall: { c: [184, 128, 62], rel: .5 }, lake: { c: [112, 142, 84], rel: .45 },
		beach: { c: [212, 194, 140], rel: .35 }, dusk: { c: [120, 104, 122], rel: .8 }
	};
	var LOOK = {
		'fore-1': 'forest', 'fore-2': 'forest', 'fore-3': 'forest', 'village-2': 'town', 'ruin-4': 'ruin', 'ruin-3': 'ruin', 'ruin-2': 'ruin', 'ruin-1': 'dead',
		'de-1': 'sand', 'de-2': 'sand', 'de-3': 'sand', 'de-4': 'sand', 'village-1': 'sand', 'iron-1': 'iron', 'iron-2': 'iron', 'ice_ura': 'ice', 'ice1': 'ice', 'ice2': 'ice',
		'forever-fall-01': 'fall', 'forever-fall-02': 'fall', 'forever-fall-03': 'fall', 'forever-fall-04': 'fall', 'pilai': 'fall', 'greedy': 'lake',
		'lost': 'dead', 'losttemple': 'dead', 'castle': 'town', 'landofnurwn': 'dusk', 'oblivion': 'beach'
	};
	var ISLAND = { lost: 1, losttemple: 1, castle: 2, landofnurwn: 3, oblivion: 4 };	// land masses with water between them
	// stages whose water or backdrop fills a box: rounded instead of traced
	var BOX = { 'village-2': 1, 'pilai': 1, 'greedy': 1, 'ice2': 1, 'lost': 1, 'losttemple': 1, 'castle': 1, 'landofnurwn': 1, 'oblivion': 1 };
	var keys = Object.keys(L.land);

	function noise(cell) {
		var gw = Math.ceil(W / cell) + 3, gh = Math.ceil(H / cell) + 3, t = new Float32Array(gw * gh);
		for (var i = 0; i < t.length; i++) t[i] = rnd();
		return function (x, y) {
			x = Math.max(0, Math.min(W, x)); y = Math.max(0, Math.min(H, y));
			var fx = x / cell, fy = y / cell, ix = fx | 0, iy = fy | 0, tx = fx - ix, ty = fy - iy, j = iy * gw + ix;
			tx = tx * tx * (3 - 2 * tx); ty = ty * ty * (3 - 2 * ty);
			return (t[j] * (1 - tx) + t[j + 1] * tx) * (1 - ty) + (t[j + gw] * (1 - tx) + t[j + gw + 1] * tx) * ty;
		};
	}
	var a1 = noise(150), a2 = noise(60), a3 = noise(26), a4 = noise(11), a5 = noise(4);

	// ---- which area owns each cell, and how far the traced land is (cells of 4 pixels) ------
	var C = 4, cw = Math.ceil(W / C) + 1, ch = Math.ceil(H / C) + 1, groups = 5;
	var near = [], dist = [];
	for (var gI = 0; gI < groups; gI++) { near.push(new Int16Array(cw * ch).fill(-1)); dist.push(new Float32Array(cw * ch).fill(1e6)); }
	keys.forEach(function (key, k) {
		var m = L.land[key], gi = ISLAND[key] || 0, b = m.box;
		for (var cy = 0; cy < ch; cy++) for (var cx = 0; cx < cw; cx++) {
			var gx = (cx * C / S + V[0] - m.o[0]) / U, gz = (V[3] - cy * C / S - m.o[1]) / U;
			if (gx < b[0] || gx > b[2] + 1 || gz < b[1] || gz > b[3] + 1) continue;
			var on;
			if (BOX[key]) on = Math.pow(Math.abs((gx - (b[0] + b[2]) / 2) / (b[2] - b[0]) * 2.05), 2.8) + Math.pow(Math.abs((gz - (b[1] + b[3]) / 2) / (b[3] - b[1]) * 2.05), 2.8) < 1;
			else { var run = m.rows[Math.floor(gz) - b[1]] || []; on = false; for (var i = 0; i < run.length; i += 2) if (gx >= run[i] && gx < run[i] + run[i + 1]) { on = true; break; } }
			if (on && (dist[gi][cy * cw + cx] > 0 || BOX[key])) { dist[gi][cy * cw + cx] = 0; near[gi][cy * cw + cx] = k; }
		}
	});
	dist.forEach(function (d, gi) {		// spread outwards (two passes, 8 neighbours)
		var n = near[gi];
		function look(i, j, c) { if (d[j] + c < d[i]) { d[i] = d[j] + c; n[i] = n[j]; } }
		for (var pass = 0; pass < 2; pass++) {
			for (var y = 1; y < ch - 1; y++) for (var x = 1; x < cw - 1; x++) { var i = y * cw + x; look(i, i - 1, C); look(i, i - cw, C); look(i, i - cw - 1, C * 1.414); look(i, i - cw + 1, C * 1.414); }
			for (y = ch - 2; y > 0; y--) for (x = cw - 2; x > 0; x--) { i = y * cw + x; look(i, i + 1, C); look(i, i + cw, C); look(i, i + cw + 1, C * 1.414); look(i, i + cw - 1, C * 1.414); }
		}
	});
	function dAt(d, x, y) {
		var fx = Math.max(0, Math.min(cw - 1.01, x / C)), fy = Math.max(0, Math.min(ch - 1.01, y / C)), ix = fx | 0, iy = fy | 0, tx = fx - ix, ty = fy - iy, j = iy * cw + ix;
		return (d[j] * (1 - tx) + d[j + 1] * tx) * (1 - ty) + (d[j + cw] * (1 - tx) + d[j + cw + 1] * tx) * ty;
	}
	var REACH = 3300 * S;		// the coast lies this far outside what is traced

	// coast[i]: pixels inland (positive) or out at sea (negative); own[i]: the area
	var N = W * H, coast = new Float32Array(N), own = new Int16Array(N).fill(-1);
	for (var y = 0; y < H; y++) for (var x = 0; x < W; x++) {
		var i = y * W + x, wob = (a2(x, y) - .5) * 44 + (a3(x, y) - .5) * 26 + (a4(x, y) - .5) * 9, best = 1e9, second = 1e9, gi = 0;
		for (var q = 0; q < groups; q++) { var d = dAt(dist[q], x, y); if (d < best) { second = best; best = d; gi = q; } else if (d < second) second = d; }
		coast[i] = Math.min(REACH - best + wob, (second - best) / 2 - 13 + (a3(x, y) - .5) * 8);
		if (coast[i] > 0) {
			var jx = x + (a2(x, y) - .5) * 60 + (a4(x, y) - .5) * 14, jy = y + (a2(y * W / H, x * H / W) - .5) * 60 + (a4(y * W / H, x * H / W) - .5) * 14;
			own[i] = near[gi][Math.max(0, Math.min(ch - 1, Math.round(jy / C))) * cw + Math.max(0, Math.min(cw - 1, Math.round(jx / C)))];
		}
	}
	function areaAt(x, y) { x |= 0; y |= 0; return x < 0 || y < 0 || x >= W || y >= H ? -1 : own[y * W + x]; }
	function coastAt(x, y) { x |= 0; y |= 0; return x < 0 || y < 0 || x >= W || y >= H ? -99 : coast[y * W + x]; }

	// ---- ground --------------------------------------------------------------------------
	var cv = document.getElementById('c'); cv.width = W; cv.height = H;
	var g = cv.getContext('2d'), img = g.createImageData(W, H), D = img.data;
	var look = keys.map(function (k) { return B[LOOK[k]]; }), kind = keys.map(function (k) { return LOOK[k]; });
	function height(x, y, k) {
		if (k === 'sand' || k === 'beach') return a1(x, y) * 1.1 + a2(x, y) * .5 + Math.sin((x * .5 + y + a1(x, y) * 260 + a2(x, y) * 70) / 11) * .05;
		var h = a1(x, y) * .9 + a2(x, y) * .7 + a3(x, y) * .42 + a4(x, y) * .15;
		if (k === 'ice' || k === 'iron' || k === 'dusk') h += Math.abs(a3(x + 40, y) - .5) * .8 + Math.abs(a2(x, y + 50) - .5) * .9;
		return h;
	}
	for (y = 0; y < H; y++) for (x = 0; x < W; x++) {
		i = y * W + x;
		var r, gr, b, t, c = coast[i];
		if (c <= 0) {		// the sea is bare parchment, with lines echoing the coast
			t = 1 + (a1(x, y) - .5) * .16 + (a2(x, y) - .5) * .12 + (a4(x, y) - .5) * .05 + (a5(x, y) - .5) * .05;
			r = 226; gr = 211; b = 170;
			[7, 16, 27].forEach(function (at, n) { var o = Math.abs(-c - at); if (o < 1.6) t *= 1 - (.24 - n * .07) * (1 - o / 1.6); });
			t *= 1 - .22 * Math.exp(c / 14);
		} else {
			var a = own[i] < 0 ? 0 : own[i], p = look[a], k = kind[a];
			var h = height(x, y, k), slope = (height(x - 2, y - 2, k) - h) * p.rel;
			t = 1 + (a2(x, y) - .5) * .14 + (a5(x, y) - .5) * .09 - Math.max(-.30, Math.min(.34, slope * 3.1));
			r = p.c[0]; gr = p.c[1]; b = p.c[2];
			if (k === 'ice' && t < .93) { r -= 34; gr -= 22; b -= 4; }		// blue shade on snow
			if (c < 9) t *= .72 + c / 9 * .28;
		}
		var vg = Math.hypot((x - W / 2) / (W / 2), (y - H / 2) / (H / 2)); t *= 1 - Math.max(0, vg - .75) * .35;
		D[4 * i] = r * t; D[4 * i + 1] = gr * t; D[4 * i + 2] = b * t; D[4 * i + 3] = 255;
	}
	g.putImageData(img, 0, 0);
	g.lineCap = g.lineJoin = 'round';

	// coast line, and dashes between areas of one land mass
	for (y = 1; y < H - 1; y++) for (x = 1; x < W - 1; x++) {
		i = y * W + x;
		if (coast[i] > 0 && (coast[i - 1] <= 0 || coast[i + 1] <= 0 || coast[i - W] <= 0 || coast[i + W] <= 0)) { g.fillStyle = 'rgba(52,44,26,.8)'; g.fillRect(x - .8, y - .8, 2.2, 2.2); }
		else if (coast[i] > 4 && coast[i - W - 1] > 0 && (own[i] !== own[i + 1] || own[i] !== own[i + W]) && ((x + y) % 18 + 18) % 18 < 10 && ((x - y) % 18 + 18) % 18 < 14) { g.fillStyle = 'rgba(48,34,16,.55)'; g.fillRect(x - .7, y - .7, 2, 2); }
	}

	// ---- places --------------------------------------------------------------------------
	function X(x) { return (x - V[0]) * S; }
	function Y(z) { return (V[3] - z) * S; }
	function mid(key) { var m = L.land[key]; return [X((m.box[0] + m.box[2]) * U / 2 + m.o[0]), Y((m.box[1] + m.box[3]) * U / 2 + m.o[1])]; }

	// roads: from the middle of an area to its gate and on to the next middle
	var road = new Path2D(), taken = [];
	function lane(from, to, bend) {
		var n = Math.max(3, Math.round(Math.hypot(to[0] - from[0], to[1] - from[1]) / 34)), pts = [];
		for (var i = 0; i <= n; i++) {
			var t = i / n, s = Math.sin(t * Math.PI), x = from[0] + (to[0] - from[0]) * t, y = from[1] + (to[1] - from[1]) * t;
			var nx = -(to[1] - from[1]), ny = to[0] - from[0], l = Math.hypot(nx, ny) || 1, off = s * bend + (i && i < n ? rr(-9, 9) : 0);
			pts.push([x + nx / l * off, y + ny / l * off]);
		}
		road.moveTo(pts[0][0], pts[0][1]);
		for (i = 1; i < pts.length - 1; i++) road.quadraticCurveTo(pts[i][0], pts[i][1], (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2);
		road.lineTo(to[0], to[1]);
		for (i = 0; i < pts.length; i++) for (var j = 0; j < 3; j++) { var q = pts[Math.min(i + 1, pts.length - 1)]; taken.push([pts[i][0] + (q[0] - pts[i][0]) * j / 3, pts[i][1] + (q[1] - pts[i][1]) * j / 3, 17]); }
	}
	L.gates.forEach(function (e) {
		if (e[0] === 'ice2' || e[0] === 'forever-fall-01') return;		// the way back; and a gate whose place in the source is wrong
		var p = [X(e[2]), Y(e[3])];
		lane(mid(e[0]), p, rr(-26, 26)); lane(p, mid(e[1]), rr(-26, 26));
	});
	lane(mid('forever-fall-01'), [X(2000), Y(72907)], 14); lane([X(2000), Y(72907)], mid('pilai'), 8);

	// lakes
	function lake(x, y, w, h) {
		g.beginPath();
		for (var i = 0; i <= 28; i++) { var a = i / 28 * Math.PI * 2, k = 1 + .14 * Math.sin(a * 3 + 1) + .07 * Math.sin(a * 5); g[i ? 'lineTo' : 'moveTo'](x + Math.cos(a) * w * k, y + Math.sin(a) * h * k); }
		var f = g.createLinearGradient(0, y - h, 0, y + h); f.addColorStop(0, '#4f6f80'); f.addColorStop(1, '#7fa0a8');
		g.fillStyle = f; g.fill(); g.strokeStyle = 'rgba(40,40,26,.75)'; g.lineWidth = 2.5; g.stroke();
		g.strokeStyle = 'rgba(225,240,240,.35)'; g.lineWidth = 1.4;
		for (i = 0; i < 6; i++) { var yy = y + rr(-.5, .5) * h, xx = x + rr(-.5, .3) * w; g.beginPath(); g.moveTo(xx, yy); g.lineTo(xx + w * .25, yy); g.stroke(); }
		taken.push([x, y, Math.max(w, h) + 10]);
	}
	var o = mid('greedy'); lake(o[0] + 24, o[1] - 34, 62, 38);
	o = mid('de-2'); lake(o[0] - 34, o[1] + 40, 26, 15);
	o = mid('forever-fall-02'); lake(o[0] + 58, o[1] - 20, 24, 18);

	g.strokeStyle = 'rgba(58,38,14,.75)'; g.lineWidth = 9; g.stroke(road);
	g.strokeStyle = '#d8b56c'; g.lineWidth = 5.4; g.stroke(road);
	g.strokeStyle = 'rgba(255,238,184,.5)'; g.lineWidth = 1.6; g.stroke(road);

	// ---- things that stand on the ground ----------------------------------------------------
	function shadow(x, y, w) { g.fillStyle = 'rgba(30,22,10,.28)'; g.beginPath(); g.ellipse(x + w * .3, y + 1, w, w * .36, 0, 0, 7); g.fill(); }
	function ball(x, y, s, col) {		// a round tree
		shadow(x, y, s * .8);
		g.fillStyle = '#4a3218'; g.fillRect(x - 1, y - s * .5, 2, s * .5);
		g.fillStyle = 'rgb(' + col.map(function (v) { return v * .62 | 0; }) + ')'; g.beginPath(); g.arc(x, y - s, s * .74, 0, 7); g.fill();
		g.fillStyle = 'rgb(' + col + ')'; g.beginPath(); g.arc(x - s * .12, y - s * 1.1, s * .58, 0, 7); g.fill();
		g.fillStyle = 'rgba(255,246,190,.38)'; g.beginPath(); g.arc(x - s * .28, y - s * 1.28, s * .26, 0, 7); g.fill();
		g.strokeStyle = 'rgba(28,22,8,.65)'; g.lineWidth = 1; g.beginPath(); g.arc(x, y - s, s * .76, 0, 7); g.stroke();
	}
	function pine(x, y, s, col, snow) {
		shadow(x, y, s * .6);
		for (var i = 0; i < 3; i++) {
			var w = s * (.62 - i * .15), b = y - s * .42 * i, t = b - s * .85;
			g.beginPath(); g.moveTo(x - w, b); g.lineTo(x, t); g.lineTo(x + w, b); g.closePath();
			g.fillStyle = 'rgb(' + col + ')'; g.fill(); g.strokeStyle = 'rgba(20,24,16,.6)'; g.lineWidth = .9; g.stroke();
			if (snow) { g.beginPath(); g.moveTo(x - w * .8, b - 1); g.lineTo(x, t); g.lineTo(x - w * .1, b - 2); g.closePath(); g.fillStyle = 'rgba(244,248,255,.85)'; g.fill(); }
		}
	}
	function bare(x, y, s) {		// a dead tree
		shadow(x, y, s * .4);
		g.strokeStyle = '#241c1c'; g.lineWidth = 1.9; g.beginPath(); g.moveTo(x, y); g.lineTo(x + rr(-1, 1), y - s); 
		[[.45, -1], [.6, 1], [.8, -1], [.9, 1]].forEach(function (b) { g.moveTo(x, y - s * b[0]); g.lineTo(x + b[1] * s * rr(.3, .5), y - s * (b[0] + rr(.25, .45))); });
		g.stroke();
	}
	function peak(x, y, s, lit, dark, cap) {
		shadow(x, y, s * .9);
		var tx = x + rr(-.12, .12) * s, ty = y - s * rr(1, 1.35), l = [x - s * rr(.8, 1), y], r = [x + s * rr(.8, 1), y], m = [x + rr(-.1, .25) * s, y + s * .08];
		g.beginPath(); g.moveTo(tx, ty); g.lineTo(l[0], l[1]); g.lineTo(m[0], m[1]); g.closePath(); g.fillStyle = lit; g.fill();
		g.beginPath(); g.moveTo(tx, ty); g.lineTo(m[0], m[1]); g.lineTo(r[0], r[1]); g.closePath(); g.fillStyle = dark; g.fill();
		if (cap) { g.beginPath(); g.moveTo(tx, ty); g.lineTo(tx - s * .34, ty + s * .5); g.lineTo(tx - s * .12, ty + s * .38); g.lineTo(tx + s * .06, ty + s * .56); g.lineTo(tx + s * .2, ty + s * .36); g.lineTo(tx + s * .32, ty + s * .48); g.closePath(); g.fillStyle = cap; g.fill(); }
		g.strokeStyle = 'rgba(26,18,10,.8)'; g.lineWidth = 1.5; g.beginPath(); g.moveTo(l[0], l[1]); g.lineTo(tx, ty); g.lineTo(r[0], r[1]); g.moveTo(tx, ty); g.lineTo((tx + m[0]) / 2 + rr(-2, 2), (ty + m[1]) / 2); g.lineTo(m[0], m[1]); g.stroke();
	}
	function pillar(x, y, s) {
		var n = 2 + (rnd() * 3 | 0);
		for (var i = 0; i < n; i++) {
			var h = s * rr(.5, 1.3), xx = x + (i - n / 2) * s * .55, yy = y + rr(-3, 3);
			shadow(xx, yy, s * .24);
			g.fillStyle = '#d9d3bb'; g.fillRect(xx - s * .15, yy - h, s * .3, h); g.fillStyle = 'rgba(70,62,44,.5)'; g.fillRect(xx + s * .03, yy - h, s * .12, h);
			g.strokeStyle = 'rgba(38,32,20,.8)'; g.lineWidth = 1; g.strokeRect(xx - s * .15, yy - h, s * .3, h); g.strokeRect(xx - s * .21, yy - h - 2, s * .42, 2.4);
		}
	}
	function house(x, y, s, roof) {
		shadow(x, y, s * .9);
		g.strokeStyle = 'rgba(34,20,8,.85)'; g.lineWidth = 1.2;
		g.fillStyle = '#e6d6ac'; g.fillRect(x - s * .6, y - s * .6, s * 1.2, s * .6); g.strokeRect(x - s * .6, y - s * .6, s * 1.2, s * .6);
		g.fillStyle = '#4a2f18'; g.fillRect(x - s * .13, y - s * .36, s * .26, s * .36);
		g.beginPath(); g.moveTo(x - s * .8, y - s * .56); g.lineTo(x - s * .4, y - s * 1.15); g.lineTo(x + s * .4, y - s * 1.15); g.lineTo(x + s * .8, y - s * .56); g.closePath(); g.fillStyle = roof; g.fill(); g.stroke();
	}
	function keep(x, y, s) {		// the castle
		shadow(x, y, s * 1.3); g.strokeStyle = 'rgba(30,24,16,.9)'; g.lineWidth = 1.6;
		[[-1, .9], [1, .9], [0, 1.5]].forEach(function (t) {
			var xx = x + t[0] * s * .8, h = s * t[1], w = s * .5;
			g.fillStyle = '#cfc8b2'; g.fillRect(xx - w / 2, y - h, w, h); g.strokeRect(xx - w / 2, y - h, w, h);
			g.beginPath(); g.moveTo(xx - w * .7, y - h); g.lineTo(xx, y - h - s * .7); g.lineTo(xx + w * .7, y - h); g.closePath(); g.fillStyle = '#5d6f8d'; g.fill(); g.stroke();
		});
		g.fillStyle = '#bdb59c'; g.fillRect(x - s * .8, y - s * .55, s * 1.6, s * .55); g.strokeRect(x - s * .8, y - s * .55, s * 1.6, s * .55);
		g.fillStyle = '#2c2015'; g.beginPath(); g.arc(x, y - s * .2, s * .18, Math.PI, 0); g.fill(); g.fillRect(x - s * .18, y - s * .2, s * .36, s * .2);
	}
	var things = [];
	function clear(x, y, r) { return coastAt(x, y) > r + 4 && !taken.some(function (t) { return Math.abs(t[0] - x) < t[2] + r && Math.abs(t[1] - y) < t[2] + r * .7; }); }
	[['village-1', '#b5713a'], ['village-2', '#a8502c'], ['pilai', '#7a4630'], ['ice_ura', '#5b7391']].forEach(function (v) {
		var o = mid(v[0]);
		for (var i = 0, n = 0; i < 260 && n < 13; i++) {
			var x = o[0] + rr(-64, 64), y = o[1] + rr(-54, 54), s = rr(10, 14);
			if (areaAt(x, y) !== keys.indexOf(v[0]) || !clear(x, y, s)) continue;
			things.push([y, house, x, y, s, v[1]]); taken.push([x, y, s]); n++;
		}
	});
	o = mid('castle'); things.push([o[1], keep, o[0], o[1], 32]); taken.push([o[0], o[1] - 20, 58]);
	var SPROUT = {		// what may grow, spacing, clump threshold
		forest: [6, .44], town: [9, .56], ruin: [9, .52], dead: [12, .46], sand: [24, .3], iron: [15, .42], ice: [14, .42], fall: [7, .42], lake: [8, .47], beach: [16, .5], dusk: [14, .42]
	};
	for (var tries = 0; tries < 150000; tries++) {
		x = rr(0, W); y = rr(0, H);
		var ar = areaAt(x, y); if (ar < 0) continue;
		var kd = kind[ar], sp = SPROUT[kd], dense = a2(x, y) * .55 + a1(x, y) * .3 + a3(x, y) * .15;
		if (dense < sp[1] || !clear(x, y, sp[0])) continue;
		taken.push([x, y, sp[0] * .3]);
		var pick = rnd(), th;
		if (kd === 'forest' || kd === 'town' || kd === 'lake') th = pick < (kd === 'forest' ? .32 : .1) ? [y, pine, x, y, rr(9, 14), [58 + rr(-8, 8) | 0, 88 + rr(-12, 12) | 0, 48]] : [y, ball, x, y, rr(6, 9.5), [92 + rr(-16, 22) | 0, 124 + rr(-16, 18) | 0, 54]];
		else if (kd === 'fall') th = [y, ball, x, y, rr(6, 10), pick < .5 ? [206 + rr(-14, 18) | 0, 112 + rr(-20, 20) | 0, 38] : pick < .8 ? [212, 158, 52] : pick < .92 ? [176, 70, 34] : [122, 128, 58]];
		else if (kd === 'ruin') th = pick < .2 ? [y, pillar, x, y, rr(11, 16)] : [y, ball, x, y, rr(6, 9), [102 + rr(-14, 14) | 0, 118 + rr(-12, 12) | 0, 64]];
		else if (kd === 'dead') th = pick < .1 ? [y, pillar, x, y, rr(9, 13)] : [y, bare, x, y, rr(12, 19)];
		else if (kd === 'iron') th = [y, peak, x, y, rr(13, 30), '#a8754a', '#5c3820'];
		else if (kd === 'ice') th = pick < .5 ? [y, peak, x, y, rr(15, 32), '#dfe6ee', '#7f90a6', '#ffffff'] : [y, pine, x, y, rr(9, 15), [70, 92, 92], 1];
		else if (kd === 'dusk') th = pick < .45 ? [y, peak, x, y, rr(14, 28), '#8d7c94', '#463a52'] : [y, bare, x, y, rr(12, 18)];
		else if (kd === 'beach') th = pick < .6 ? [y, ball, x, y, rr(6, 9), [112, 140, 70]] : [y, dune, x, y, rr(14, 24)];
		else th = [y, dune, x, y, rr(14, 34)];
		if (th[1] === dune) dune(x, y, th[4]); else things.push(th);
	}
	function dune(x, y, s) {
		g.strokeStyle = 'rgba(124,86,34,.55)'; g.lineWidth = 1.7; g.beginPath(); g.moveTo(x - s, y); g.quadraticCurveTo(x - s * .2, y - s * .55, x + s, y + 2); g.stroke();
		g.strokeStyle = 'rgba(255,240,196,.5)'; g.lineWidth = 1.3; g.beginPath(); g.moveTo(x - s * .9, y + 3); g.quadraticCurveTo(x - s * .15, y - s * .42, x + s * .8, y + 4); g.stroke();
	}
	things.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (t) { t[1].apply(null, t.slice(2)); });

	// the worn edge of the sheet
	var e = g.createLinearGradient(0, 0, 0, 90), sides = [[0, 0, W, 90, 0, 0, 0, 90], [0, H - 90, W, 90, 0, H, 0, H - 90], [0, 0, 90, H, 0, 0, 90, 0], [W - 90, 0, 90, H, W, 0, W - 90, 0]];
	sides.forEach(function (s) { e = g.createLinearGradient(s[4], s[5], s[6], s[7]); e.addColorStop(0, 'rgba(70,46,16,.5)'); e.addColorStop(1, 'rgba(70,46,16,0)'); g.fillStyle = e; g.fillRect(s[0], s[1], s[2], s[3]); });
	document.title = 'done ' + W + 'x' + H;
})();
