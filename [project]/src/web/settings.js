// settings.js - the "Settings" panel under the game: image quality, shadows, draw
// distance, music and sound effects. Loaded by the page (web\shell.html) after
// Module is defined and before admin.js; copied next to it by web\make_site.py.
// Kept in this browser (localStorage 'pt-settings').
//
// Live settings go through Module.ptOpts, which the game reads once per frame when
// its version (v) changes (Winmain.cpp PtWeb_PollOptions): music / effects volume
// (ptsound master volumes), view (draw distance in map cells), weather (always 0, the
// server's), fps (frame limit, 0 = none: ptplatform.cpp PtWeb_WaitFrame) and lang (lang\pt_lang.h PT_LANG_*,
// the game's built-in text). Shadow strength
// is Module.ptShadowDark and shadow quality Module.ptShadowQuality (the shadow map's
// size, 1024..8192), both read every frame by ptgfx_shadow.cpp.
// Image quality (color16), shadows, camera invert and admin mode (admin, from admin.js)
// go through Module.ptOpts too, applied by Winmain.cpp PtWeb_ApplyOptions - no setting
// needs a restart (fpsfix.md "Settings without a restart"). Read once at start-up as well:
// the game size (hotuk.ini *SCREENSIZE) and GPU size (Module.ptRenderSize) from Resolution +
// UI size (widescreen.md; these then change live through Module.ptDisplayReq),
// Module.ptShadows, and ptReg.rgx ("ColorBPP" 32 and "Graphic" 0: the game always runs at
// 32-bit colour with full-size textures; Standard's 16-bit colour is made on the GPU).
//
// Module.ptFilePatches: functions that change game files after the start-up pack
// is unpacked and before the game reads them (also used by admin.js).
(function () {
	if (!window.Module) return;
	var KEY = 'pt-settings';
	// a Mac or a high-density screen has many more pixels to draw: lighter shadows unless the
	// player picks others, and a Mac's 120 Hz screen no more than 60 pictures a second
	var isMac = /Mac/.test(navigator.platform), dense = (window.devicePixelRatio || 1) > 1.5;
	var DEF = { quality: 'max', shadows: true, shadowDark: 0.6, shadowQuality: isMac || dense ? 2048 : 4096, fpsLimit: isMac ? 60 : 0, view: 38, music: 70, musicOn: true, effects: 80, effectsOn: true,
		lang: 7, resolution: 'auto', uiLines: 768, cameraInvert: false, hudCenter: true, sceneFilter: true,
		msaa: isMac || dense ? 2 : 4, autoRes: true };
	// "Automatic": these follow DEF, and govern() below takes away from them while the picture rate is low.
	// Changing any of them by hand makes it "manual" (change())
	var AUTO_KEYS = ['resolution', 'quality', 'msaa', 'sceneFilter', 'shadows', 'shadowQuality', 'view', 'smooth', 'fpsLimit', 'autoRes'];
	// lang\pt_lang.h PT_LANG_* order, each in its own language
	var LANGS = ['English', '한국어 (Korean)', '日本語 (Japanese)', '简体中文 (Chinese, simplified)', '繁體中文 (Chinese, traditional)',
		'ไทย (Thai)', 'Tiếng Việt (Vietnamese)', 'Português (Brazil)', 'Español (Argentina)'];
	var VIEW_MIN = 16, VIEW_GAME = 38, VIEW_MAX = 110;		// map cells (64 world units); 110 = unlimited
	// Widescreen (see widescreen.md in the site root). Two separate sizes:
	//  - Resolution = the size the GPU draws at (Module.ptRenderSize, read by ptgfx when the
	//    back buffer is made). "Auto" = this monitor's own pixels (screen size x devicePixelRatio,
	//    at most 1.5: a Retina screen's 2 is four times the pixels for little to see).
	//  - UI size = the size the GAME runs at (hotuk.ini *SCREENSIZE): its layout, HUD and mouse
	//    coordinates. uiLines is its height; its width follows the resolution's shape. The GPU
	//    then scales the whole picture - 3D, HUD, text - up to the resolution, so the HUD keeps
	//    the same share of the screen at any resolution instead of shrinking.
	// uiLines 0 = "Native": game size = resolution (no scaling: the HUD is tiny at high res).
	var UI_SIZES = [		// only sizes at or above Normal: smaller ones made the HUD and text tiny
		{ v: 768, label: 'Normal' }, { v: 720, label: 'Grande' }, { v: 600, label: 'Muito grande' }
	];
	var GAME_MIN_W = 800, GAME_MIN_H = 600;		// the HUD is laid out on an 800x600 design
	var AUTO_MAX_PIXELS = 3840 * 2160;			// "Auto" never asks the GPU for more than 4K
	// Resolutions to pick from instead of Auto (any w/h works; these are the common ones).
	var RES_LIST = [
		{ w: 800, h: 600, note: 'antiga' }, { w: 1024, h: 768 },
		{ w: 1280, h: 720 }, { w: 1366, h: 768 }, { w: 1600, h: 900 }, { w: 1920, h: 1080 }, { w: 2560, h: 1440 }, { w: 3840, h: 2160, note: '4K' },
		{ w: 1280, h: 800 }, { w: 1440, h: 900 }, { w: 1680, h: 1050 }, { w: 1920, h: 1200 },
		{ w: 2560, h: 1080 }, { w: 3440, h: 1440 }, { w: 3840, h: 1600 }
	];
	function aspectLabel(w, h) {
		var r = w / h;
		if (Math.abs(r - 4 / 3) < 0.02) return '4:3';
		if (Math.abs(r - 16 / 10) < 0.02) return '16:10';
		if (Math.abs(r - 16 / 9) < 0.02) return '16:9';
		if (r > 2) return '21:9 ultralarga';
		return r.toFixed(2) + ':1';
	}
	// "Auto": the browser window, in real pixels, so it is drawn 1:1 (in fullscreen: the monitor);
	// on a high-density screen 1.5 per page pixel
	function pickAutoRes() {
		var dpr = Math.min(window.devicePixelRatio || 1, 1.5);
		var w = Math.round((window.innerWidth || 1024) * dpr), h = Math.round((window.innerHeight || 768) * dpr);
		if (w * h > AUTO_MAX_PIXELS) { var k = Math.sqrt(AUTO_MAX_PIXELS / (w * h)); w = Math.round(w * k); h = Math.round(h * k); }
		if (w < GAME_MIN_W || h < GAME_MIN_H) { w = Math.max(w, GAME_MIN_W); h = Math.max(h, GAME_MIN_H); }
		return { w: w, h: h };
	}
	function resolveRes(value) {
		var m = /^(\d+)x(\d+)$/.exec(value || '');
		return fitWindow(m ? { w: +m[1], h: +m[2] } : pickAutoRes());
	}
	// the picture fills the window: a resolution says how many pixels are drawn, the window
	// gives their shape (never narrower than 4:3: the HUD needs the width)
	function fitWindow(res) {
		var a = Math.max(4/3, Math.min(3.6, (window.innerWidth || res.w) / (window.innerHeight || res.h)));
		var h = Math.max(GAME_MIN_H, Math.round(Math.sqrt(res.w * res.h / a))), w = Math.round(h * a);
		return { w: w + (w & 1), h: h + (h & 1) };
	}
	// the game size for a resolution and a UI size: uiLines tall (never below 800x600,
	// never above the resolution itself), as wide as the resolution's shape; even sizes
	function gameSize(res, uiLines) {
		if (!uiLines || uiLines >= res.h) return { w: res.w, h: res.h };
		var h = Math.max(GAME_MIN_H, uiLines);
		var w = Math.round(res.w * h / res.h);
		if (w < GAME_MIN_W) { w = GAME_MIN_W; h = Math.round(res.h * w / res.w); }
		w += w & 1; h += h & 1;
		if (w >= res.w || h >= res.h) return { w: res.w, h: res.h };
		return { w: w, h: h };
	}
	var s = {};
	try { s = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) {}
	for (var k in DEF) if (!(k in s)) s[k] = DEF[k];
	// a new player, or one who never changed the graphics; somebody's own choices stay
	if (!('auto' in s)) s.auto = isAuto();
	if (s.auto) AUTO_KEYS.forEach(function (k) { s[k] = DEF[k]; });
	function isAuto() { return AUTO_KEYS.every(function (k) { return s[k] === DEF[k]; }); }
	// every save stores lang, so a 0 the player never picked is just the old default
	if (!s.langSet && !s.lang) s.lang = DEF.lang;
	// a size saved by an earlier version that is no longer offered: Normal
	if (!UI_SIZES.some(function (u) { return u.v === s.uiLines; })) s.uiLines = DEF.uiLines;
	function save() { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {} }

	// ---- lighter graphics while the picture rate is low ----
	// One thing at a time, the least visible first: smooth edges, real-time shadows, fewer pixels
	// (never fewer than the game size, so the HUD and its text stay sharp) and last the draw
	// distance. With manual graphics only the edges and the pixels, if "Resolução automática" is on.
	// A cut that does not help is taken back and left alone for a while: something else is the slow one.
	var RES_K = [1, 0.85, 0.72, 0.6], VIEW_CUT = [VIEW_MAX, 30, 24];
	var CUTS = { msaa: 1, shadows: 1, res: RES_K.length - 1, view: VIEW_CUT.length - 1 };		// and how many steps
	var NO_CUT = { msaa: 0, shadows: 0, res: 0, view: 0 };
	var gov = { cut: NO_CUT, done: [], blocked: {}, frames: 0, t: 0, now: 0, low: [], good: 0, trial: 0, before: 0, after: [], need: 45, raised: 0 };
	// what the game gets: the settings as they are now, less the cuts
	function effective(cut) {
		cut = cut || gov.cut;
		return { msaa: cut.msaa ? 0 : s.msaa|0, shadows: !!s.shadows && !cut.shadows, view: Math.min(s.view, VIEW_CUT[cut.view]) };
	}
	function sizes(cut) {
		var res = resolveRes(s.resolution == 'auto' ? null : s.resolution), game = gameSize(res, s.uiLines|0);
		var k = RES_K[(cut || gov.cut).res];
		if (k < 1) {
			k = Math.max(k, game.h / res.h);
			res = { w: Math.round(res.w * k), h: Math.round(res.h * k) };
			res.w = Math.max(game.w, res.w + (res.w & 1)); res.h = Math.max(game.h, res.h + (res.h & 1));
		}
		return { res: res, game: game };
	}
	function setCut(cut) {
		gov.cut = cut; gov.low = []; gov.good = 0;
		pushLive(); pushDisplay();
		if (!panel.hidden) render();
	}
	function look(cut) { return JSON.stringify([effective(cut), sizes(cut).res]); }
	function nextCut() {				// { key, cut } of the next one that changes something, or null
		var keys = s.auto ? ['msaa', 'shadows', 'res', 'view'] : ['msaa', 'res'];
		for (var i = 0; i < keys.length; i++) {
			if (gov.blocked[keys[i]] > gov.now) continue;
			for (var n = gov.cut[keys[i]] + 1; n <= CUTS[keys[i]]; n++) {
				var cut = Object.assign({}, gov.cut); cut[keys[i]] = n;
				if (look(cut) != look(gov.cut)) return { key: keys[i], cut: cut };
			}
		}
		return null;
	}
	function avg(a) { return a.reduce(function (x, y) { return x + y; }, 0) / a.length; }
	function govern(fps) {				// once a second
		var goal = Math.min(60, (s.fpsLimit|0) || 60), last = gov.done[gov.done.length - 1];
		if (gov.trial > 0) {
			if (--gov.trial < 4) gov.after.push(fps);
			if (gov.trial) return;
			if (avg(gov.after) < Math.min(gov.before * 1.07, goal * 0.95)) { gov.blocked[last.key] = gov.now + 600; gov.done.pop(); setCut(last.from); }
			return;
		}
		if (fps < goal * 0.8) gov.low.push(fps); else gov.low.shift();
		gov.good = fps >= goal * 0.95 ? gov.good + 1 : 0;
		if (gov.raised > 0) gov.raised--;
		if (gov.low.length >= 5) {
			var next = nextCut();
			if (gov.raised) gov.need = Math.min(600, gov.need * 2);		// it was too soon to go back up
			if (!next) { gov.low = []; return; }
			gov.before = avg(gov.low); gov.after = []; gov.trial = 6;
			gov.done.push({ key: next.key, from: gov.cut });
			setCut(next.cut);
		}
		else if (last && gov.good >= gov.need) { gov.raised = 20; gov.done.pop(); setCut(last.from); }
	}
	function restoreAll() { gov.done = []; gov.blocked = {}; gov.trial = gov.raised = 0; gov.need = 45; setCut(NO_CUT); }
	function setAuto(on) {
		if (on) AUTO_KEYS.forEach(function (k) { s[k] = DEF[k]; }); else keepCuts();
		s.auto = on; save(); restoreAll();
	}
	// to manual: what the player sees stays as it is, except what they have just picked
	function keepCuts() {
		var e = effective();
		if (s.msaa === DEF.msaa) s.msaa = e.msaa;
		if (s.shadows === DEF.shadows && s.shadowQuality === DEF.shadowQuality) s.shadows = e.shadows;
		if (s.view === DEF.view) s.view = e.view;
	}
	setInterval(function () {
		var n = Module.ptFrames|0, t = performance.now(), dt = t - gov.t, f = (n - gov.frames) * 1000 / dt;
		gov.frames = n; gov.t = t; gov.now++;
		// a hidden page, a loading pause or the start-up says nothing about the GPU
		if (!(s.auto || s.autoRes) || document.hidden || dt > 2000 || n < 600 || f < 8) { gov.low = []; gov.good = 0; return; }
		govern(f);
	}, 1000);

	// ---- to the game ----
	var version = 1;
	function vol(v, on) { return on ? Math.pow(v/100, 2) : 0; }		// slider 0-100, felt as linear
	function pushLive() {
		var e = effective();
		Module.ptOpts = { v: ++version, music: vol(s.music, s.musicOn), effects: vol(s.effects, s.effectsOn),
			view: e.view==VIEW_GAME ? 0 : e.view, weather: 0, lang: s.lang|0,
			smooth: s.smooth !== false,			// fpsfix.md: draw between game ticks (default on)
			// these used to need a restart (fpsfix.md "Settings without a restart")
			color16: s.quality == 'standard', shadows: e.shadows, cameraInvert: !!s.cameraInvert,
			sceneFilter: s.sceneFilter !== false,	// mipmaps and anisotropic filtering on the map (default on)
			hudCenter: s.hudCenter !== false,
			fps: s.fpsLimit|0 };
		if (typeof Module.ptAdmin == 'boolean') Module.ptOpts.admin = Module.ptAdmin;	// admin.js
		Module.ptShadowDark = s.shadowDark;
		Module.ptShadowQuality = s.shadowQuality;
		Module.ptMsaa = e.msaa;		// ptgfx_surface.cpp PtGfx_SceneAA
	}
	Module.ptPushOptions = pushLive;		// admin.js sends admin mode the same way
	Module.ptShadows = !!s.shadows;
	pushLive();
	// Resolution / UI size changed while the game runs: the game polls this once per frame
	// (Winmain.cpp PtWeb_PollDisplay) and resizes on the spot - no restart (widescreen.md).
	// At start-up the same sizes come from the hotuk.ini patch below instead.
	var displayV = 0;
	function pushDisplay() {
		var z = sizes(), res = z.res, game = z.game;
		Module.ptRenderSize = (game.w != res.w || game.h != res.h) ? { w: res.w, h: res.h } : null;
		Module.ptGameSize = game;		// guide.js, as at start-up (below)
		Module.ptDisplayReq = { v: ++displayV, gw: game.w, gh: game.h, pw: res.w, ph: res.h };
	}
	// a resized window (or fullscreen on / off) changes the picture's shape
	var resizeTimer = 0;
	window.addEventListener('resize', function () {
		clearTimeout(resizeTimer);
		resizeTimer = setTimeout(function () {
			var res = sizes().res, req = Module.ptDisplayReq;
			if (!req || req.pw != res.w || req.ph != res.h) pushDisplay();
		}, 300);
	});

	// ---- game file patches (before the game reads them) ----
	Module.ptFilePatches = Module.ptFilePatches || [];
	function readText(path) {			// bytes as characters 0-255 (the game's files are cp949)
		var b;
		try { b = FS.readFile(path); } catch (e) { return ''; }
		var t = '';
		for (var i = 0; i < b.length; i += 4096) t += String.fromCharCode.apply(null, b.subarray(i, i + 4096));
		return t;
	}
	function writeText(path, text) {
		var b = new Uint8Array(text.length);
		for (var i = 0; i < text.length; i++) b[i] = text.charCodeAt(i) & 0xFF;
		FS.writeFile(path, b);
	}
	Module.ptFilePatches.push(function () {
		// colour depth and camera invert in ptReg.rgx (the game may have saved its own
		// copy: rewrite our lines each start so this browser's choice always wins). The
		// game always runs at 32-bit colour with full-size textures; Standard's 16-bit
		// colour is made on the GPU (Module.ptOpts.color16), so it can change any time.
		var path = '/game/ptReg.rgx';
		var lines = readText(path).split(/\r?\n/).filter(function (l) { return l && !/^"(ColorBPP|Graphic|CameraInvert)"/i.test(l); });
		lines.push('"ColorBPP" "32"', '"Graphic" "0"');
		lines.push('"CameraInvert" "' + (s.cameraInvert ? 'true' : 'false') + '"');
		writeText(path, lines.join('\r\n') + '\r\n');
	});
	Module.ptFilePatches.push(function () {
		// the game size (hotuk.ini *SCREENSIZE) and the GPU size (Module.ptRenderSize), read once
		// at start-up; "Auto" is resolved fresh every start, so it follows the screen the game is
		// on now. How the canvas is then shown (windowed/fullscreen, fit/fill/...): web\display.js.
		var path = '/game/hotuk.ini';
		var res = resolveRes(s.resolution == 'auto' ? null : s.resolution);
		var game = gameSize(res, s.uiLines|0);
		Module.ptRenderSize = (game.w != res.w || game.h != res.h) ? { w: res.w, h: res.h } : null;
		Module.ptGameSize = game;		// guide.js: how large the game's own cursor is on the page
		Module.print('[web] game size ' + game.w + 'x' + game.h + (Module.ptRenderSize ? ', drawn at ' + res.w + 'x' + res.h : ' (not scaled)'));
		var found = false;
		var lines = readText(path).split(/\r?\n/).map(function (l) {
			if (!/^\s*\*SCREENSIZE\b/i.test(l)) return l;
			found = true;
			return '*SCREENSIZE\t' + game.w + '\t' + game.h;
		});
		if (!found) lines.push('*SCREENSIZE\t' + game.w + '\t' + game.h);
		writeText(path, lines.join('\r\n') + '\r\n');
	});
	// hotuk.ini and ptReg.rgx arrive in the start-up pack, which web\pre.js unpacks in
	// its own preRun; when done it writes /game_saves_restored.txt. Hold the start
	// until then (only this dependency left), patch, and let the game start.
	Module.preRun = Module.preRun || [];
	Module.preRun.unshift(function () {
		var done = false;
		var orig = Module.monitorRunDependencies;
		Module.monitorRunDependencies = function (left) {
			if (orig) orig.call(Module, left);
			if (left != 1 || done) return;
			try { if (!FS.analyzePath('/game_saves_restored.txt').exists) return; } catch (e) { return; }
			done = true;
			Module.ptFilePatches.forEach(function (f) {
				try { f(); } catch (e) { Module.printErr('[web] setting not applied: ' + e); }
			});
			removeRunDependency('pt-files');
		};
		addRunDependency('pt-files');
	});

	// ---- the panel ----
	var css = document.createElement('style');
	css.textContent =
		'.pt-set{position:fixed;inset:0;background:rgba(5,5,8,.6);display:flex;align-items:flex-start;justify-content:center;z-index:50;overflow:auto;padding:24px 16px}' +
		'.pt-set[hidden]{display:none}' +
		'.pt-set-box{background:#15151c;border:1px solid #3a3426;border-radius:8px;color:#d8d4c8;max-width:520px;width:100%;padding:18px 22px 20px;font:13.5px/1.5 system-ui,sans-serif;box-sizing:border-box}' +
		'.pt-set-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:4px}' +
		'.pt-set-box h2{font:600 19px/1.3 Georgia,"Times New Roman",serif;color:#e8cf8e;margin:0}' +
		'.pt-set-box h3{font:600 12px/1.3 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#a8915c;margin:18px 0 8px}' +
		'.pt-row{display:grid;grid-template-columns:150px 1fr;align-items:center;gap:6px 14px;padding:6px 0;border-top:1px solid #23222b}' +
		'.pt-row label{color:#d8d4c8}' +
		'.pt-row .ctl{display:flex;align-items:center;gap:10px;min-width:0}' +
		'.pt-row input[type=range]{flex:1;min-width:0;accent-color:#c9a14d}' +
		'.pt-row select{background:#1d1c24;color:#d8d4c8;border:1px solid #34323c;border-radius:5px;padding:4px 8px;font:inherit}' +
		'.pt-row .val{color:#a8a294;font-variant-numeric:tabular-nums;min-width:72px;text-align:right;font-size:12.5px}' +
		'.pt-seg{display:inline-flex;border:1px solid #34323c;border-radius:5px;overflow:hidden}' +
		'.pt-seg button{background:#1d1c24;color:#b8b2a4;border:0;padding:4px 12px;font:inherit;cursor:pointer}' +
		'.pt-seg button+button{border-left:1px solid #34323c}' +
		'.pt-seg button[aria-pressed=true]{background:#3a3020;color:#f0d896}' +
		'.pt-set-box .note{color:#8a8476;font-size:12px;margin:2px 0 0}' +
		'.pt-set-box .restart{margin-top:14px;display:flex;align-items:center;gap:12px;color:#e8cf8e}' +
		'.pt-set-box .restart[hidden]{display:none}' +
		'.pt-set-box button.act{background:#22212a;color:#d8d4c8;border:1px solid #34323c;border-radius:4px;padding:4px 12px;font:inherit;cursor:pointer}' +
		'.pt-set-box button.act:hover{border-color:#5a5566}' +
		'.pt-set-box button.primary{background:#3a3020;border-color:#7a6230;color:#f0d896}' +
		'@media (max-width:480px){.pt-row{grid-template-columns:1fr}}';
	document.head.appendChild(css);

	var bar = document.getElementById('bar');
	if (!bar) return;
	var btn = document.createElement('button');
	btn.type = 'button';
	btn.id = 'btnSettings';
	btn.textContent = 'Configurações';
	btn.title = 'Imagem, distância de visão e som';
	bar.insertBefore(btn, document.getElementById('saveInfo'));

	var panel = document.createElement('div');
	panel.className = 'pt-set';
	panel.hidden = true;
	panel.setAttribute('role', 'dialog');
	panel.setAttribute('aria-label', 'Configurações');
	panel.innerHTML =
		'<div class="pt-set-box">' +
		'<div class="pt-set-head"><h2>Configurações</h2><button type="button" class="act" id="setClose">Fechar</button></div>' +

		'<h3>Ajuste dos gráficos</h3>' +
		'<div class="pt-row"><label>Modo</label><div class="ctl"><span class="pt-seg" id="setAuto">' +
			'<button type="button" data-v="1">Automático (recomendado)</button><button type="button" data-v="0">Manual</button></span></div></div>' +
		'<p class="note" id="setAutoN"></p>' +

		'<h3>Idioma</h3>' +
		'<div class="pt-row"><label for="setLang">Texto do jogo</label><div class="ctl"><select id="setLang">' +
			LANGS.map(function (l, i) { return '<option value="' + i + '">' + l + '</option>'; }).join('') + '</select></div></div>' +
		'<p class="note">Menus, mensagens, skills e missões mudam na hora. Nomes de monstros e itens, falas dos NPCs e mensagens do servidor não mudam. ' +
			'Um texto que já está na tela muda quando for mostrado de novo.</p>' +

		'<h3>Tela</h3>' +
		'<div class="pt-row"><label for="setResolution">Resolução</label><div class="ctl"><select id="setResolution">' +
			buildResOptions() + '</select></div></div>' +
		'<p class="note" id="setResolutionN"></p>' +
		'<div class="pt-row"><label>Resolução automática</label><div class="ctl"><span class="pt-seg" id="setAutoRes">' +
			'<button type="button" data-v="0">Desligada</button><button type="button" data-v="1">Ligada</button></span></div></div>' +
		'<p class="note" id="setAutoResN"></p>' +
		'<div class="pt-row"><label>Tamanho da interface</label><div class="ctl"><span class="pt-seg" id="setUiLines">' +
			UI_SIZES.map(function (u) { return '<button type="button" data-v="' + u.v + '">' + u.label + '</button>'; }).join('') + '</span></div></div>' +
		'<p class="note" id="setUiLinesN"></p>' +
		'<div class="pt-row"><label>Ajuste à janela</label><div class="ctl"><span class="pt-seg" id="setScaleMode">' +
			'<button type="button" data-v="fit">Ajustar</button><button type="button" data-v="fill">Preencher</button>' +
			'<button type="button" data-v="stretch">Esticar</button><button type="button" data-v="integer">Inteiro</button></span></div></div>' +
		'<p class="note">Como a imagem ocupa a janela do navegador. Ajustar (o padrão) mostra tudo, com barras pretas se a janela tiver outro ' +
			'formato. Preencher cobre a janela, mas corta as bordas e pode esconder parte da interface ou do chat. Esticar ocupa tudo, mas pode ' +
			'distorcer. Inteiro usa só múltiplos exatos, com barras maiores. Muda na hora. O botão Tela cheia, embaixo do jogo, liga e desliga ' +
			'a tela cheia (também F11 em alguns navegadores).</p>' +

		'<h3>Gráficos</h3>' +
		'<div class="pt-row"><label>Qualidade de imagem</label><div class="ctl"><span class="pt-seg" id="setQuality">' +
			'<button type="button" data-v="standard">Padrão</button><button type="button" data-v="max">Máxima</button></span></div></div>' +
		'<p class="note">Máxima: cores de 32 bits (sem faixas). Padrão: as cores originais de 16 bits. Muda na hora.</p>' +
		'<div class="pt-row"><label>Bordas suaves</label><div class="ctl"><span class="pt-seg" id="setMsaa">' +
			'<button type="button" data-v="0">Desligado</button><button type="button" data-v="2">2×</button><button type="button" data-v="4">4×</button></span></div></div>' +
		'<p class="note">Anti-serrilhado: tira o efeito de escada das bordas de personagens, armas e construções. 4× fica mais liso e pesa mais. Muda na hora.</p>' +
		'<div class="pt-row"><label>Cenário ao longe</label><div class="ctl"><span class="pt-seg" id="setScene">' +
			'<button type="button" data-v="0">Original</button><button type="button" data-v="1">Nítido</button></span></div></div>' +
		'<p class="note">Nítido: o chão e as paredes ao longe ficam definidos e não tremem. Muda na hora.</p>' +
		'<div class="pt-row"><label>Sombras</label><div class="ctl"><span class="pt-seg" id="setShadows">' +
			'<button type="button" data-v="0">Redonda</button><button type="button" data-v="1">Tempo real</button></span></div></div>' +
		'<div class="pt-row"><label for="setShadowDark">Escuridão da sombra</label><div class="ctl">' +
			'<input type="range" id="setShadowDark" min="20" max="90" step="5"><span class="val" id="setShadowDarkV"></span></div></div>' +
		'<div class="pt-row"><label>Qualidade da sombra</label><div class="ctl"><span class="pt-seg" id="setShadowQ">' +
			'<button type="button" data-v="1024">Baixa</button><button type="button" data-v="2048">Média</button>' +
			'<button type="button" data-v="4096">Alta</button><button type="button" data-v="8192">Ultra</button></span></div></div>' +
		'<p class="note">Redonda: a mancha original embaixo de cada personagem. Tempo real: projetada pelo sol ou pela lua. ' +
			'Sombras mais nítidas usam mais memória de vídeo (Ultra, cerca de 256 MB). Tudo muda na hora.</p>' +
		'<div class="pt-row"><label for="setView">Distância de visão</label><div class="ctl">' +
			'<input type="range" id="setView" min="' + VIEW_MIN + '" max="' + VIEW_MAX + '" step="2"><span class="val" id="setViewV"></span></div></div>' +
		'<p class="note">Quanto mais longe, mais pesado: o jogo desenha tudo no processador. Muda enquanto você arrasta.</p>' +
		'<div class="pt-row"><label>Movimento suave</label><div class="ctl"><span class="pt-seg" id="setSmooth">' +
			'<button type="button" data-v="0">Desligado</button><button type="button" data-v="1">Ligado</button></span></div></div>' +
		'<p class="note">Ligado: uma imagem nova a cada atualização da tela (120 Hz ou mais), com personagens e câmera posicionados entre ' +
			'os 70 passos por segundo do jogo. Desligado: no máximo 70 quadros por segundo, como o original. Muda na hora.</p>' +
		'<div class="pt-row"><label>Limite de FPS</label><div class="ctl"><span class="pt-seg" id="setFps">' +
			'<button type="button" data-v="60">60</button><button type="button" data-v="0">Sem limite</button></span></div></div>' +
		'<p class="note">60: menos calor e menos gasto de bateria. Sem limite: acompanha a tela. Muda na hora.</p>' +
		'<div class="pt-row"><label>Inverter câmera</label><div class="ctl"><span class="pt-seg" id="setCameraInvert">' +
			'<button type="button" data-v="0">Não</button><button type="button" data-v="1">Sim</button></span></div></div>' +
		'<p class="note">Inverte o giro da câmera para a esquerda e a direita (setas e arrastar). Muda na hora.</p>' +

		'<h3>Som</h3>' +
		'<div class="pt-row"><label for="setMusic">Música</label><div class="ctl">' +
			'<input type="checkbox" id="setMusicOn" aria-label="Música ligada"><input type="range" id="setMusic" min="0" max="100" step="5"><span class="val" id="setMusicV"></span></div></div>' +
		'<div class="pt-row"><label for="setEffects">Efeitos sonoros</label><div class="ctl">' +
			'<input type="checkbox" id="setEffectsOn" aria-label="Efeitos sonoros ligados"><input type="range" id="setEffects" min="0" max="100" step="5"><span class="val" id="setEffectsV"></span></div></div>' +
		'</div>';
	(document.querySelector('.pt-stage') || document.body).appendChild(panel);		// the part of the page fullscreen shows

	function $(id) { return document.getElementById(id); }
	// more pixels than this screen has: heavier, with nothing more to see
	function aboveScreen(r) {
		var d = window.devicePixelRatio || 1;
		return r.w * r.h > screen.width * d * screen.height * d * 1.02;
	}
	function buildResOptions() {
		var groups = {}, order = [];
		RES_LIST.forEach(function (r) {
			var g = aspectLabel(r.w, r.h);
			if (!groups[g]) { groups[g] = []; order.push(g); }
			groups[g].push(r);
		});
		var a = pickAutoRes();
		var html = '<option value="auto">Automática (esta tela: ' + a.w + '×' + a.h + ')</option>';
		order.forEach(function (g) {
			html += '<optgroup label="' + g + '">';
			groups[g].forEach(function (r) {
				html += '<option value="' + r.w + 'x' + r.h + '">' + r.w + '×' + r.h + (r.note ? ' (' + r.note + ')' : '') + (aboveScreen(r) ? ' - acima da sua tela' : '') + '</option>';
			});
			html += '</optgroup>';
		});
		return html;
	}
	function viewText(v) {
		if (v >= VIEW_MAX) return 'Sem limite';
		if (v == VIEW_GAME) return 'Normal';
		return (v < VIEW_GAME ? (v <= 24 ? 'Muito perto' : 'Perto') : (v < 70 ? 'Longe' : 'Muito longe'));
	}
	function seg(id, val) {
		Array.prototype.forEach.call($(id).querySelectorAll('button'), function (b) { b.setAttribute('aria-pressed', b.dataset.v == String(val)); });
	}
	function render() {
		$('setLang').value = s.lang|0;
		$('setResolution').value = s.resolution;
		seg('setAuto', s.auto ? 1 : 0);
		var cut = [];
		if (gov.cut.msaa) cut.push('sem bordas suaves');
		if (gov.cut.shadows) cut.push('sombra redonda');
		if (gov.cut.res) cut.push('imagem em ' + sizes().res.w + '×' + sizes().res.h);
		if (gov.cut.view) cut.push('visão mais perto');
		cut = cut.length ? 'Agora: ' + cut.join(', ') + '.' : 'Agora: tudo completo.';
		$('setAutoN').textContent = s.auto ? 'O jogo escolhe a resolução e os gráficos para esta tela. Se os quadros por segundo caem, reduz um item por vez ' +
			'(bordas, sombras, resolução e, por último, a visão) e volta ao normal quando dá. ' + cut :
			'Você escolhe cada item abaixo. Automático volta tudo ao recomendado para esta tela.';
		var res = resolveRes(s.resolution == 'auto' ? null : s.resolution);
		var game = gameSize(res, s.uiLines|0);
		$('setResolutionN').textContent = 'A nitidez da imagem: o tamanho em que a placa de vídeo desenha (' + res.w + '×' + res.h + ', ' +
			aspectLabel(res.w, res.h) + '). Automática acompanha o seu monitor. ' +
			(s.resolution != 'auto' && aboveScreen(res) ? 'Atenção: esta é maior que a sua tela. Pesa mais e não mostra mais detalhes.' : 'Uma resolução maior usa mais memória de vídeo.') + ' Muda na hora.';
		seg('setAutoRes', s.autoRes ? 1 : 0);
		$('setAutoResN').textContent = 'Se os quadros por segundo caem, o jogo tira as bordas suaves e depois desenha menos pontos; volta ao normal quando dá. ' +
			cut;
		seg('setMsaa', s.msaa|0);
		seg('setUiLines', s.uiLines|0);
		$('setUiLinesN').textContent = 'O tamanho da interface, dos menus e do texto. O jogo é montado em ' + game.w + '×' + game.h +
			((game.w != res.w || game.h != res.h) ? ' e ampliado ×' + (res.h / game.h).toFixed(2).replace('.', ',') + ' até a resolução, então a interface tem o mesmo tamanho em qualquer monitor.' :
				' sem ampliação, então em um monitor grande a interface fica pequena.') + ' Muda na hora.';
		seg('setScaleMode', window.ptDisplay ? window.ptDisplay.getScaleMode() : 'fit');
		seg('setQuality', s.quality);
		seg('setScene', s.sceneFilter !== false ? 1 : 0);
		seg('setShadows', s.shadows ? 1 : 0);
		$('setShadowDark').value = Math.round(s.shadowDark*100);
		$('setShadowDarkV').textContent = Math.round(s.shadowDark*100) + '%';
		$('setShadowDark').disabled = !s.shadows;
		seg('setShadowQ', s.shadowQuality);
		Array.prototype.forEach.call($('setShadowQ').querySelectorAll('button'), function (b) { b.disabled = !s.shadows; });
		$('setView').value = s.view;
		$('setViewV').textContent = viewText(s.view);
		seg('setCameraInvert', s.cameraInvert ? 1 : 0);
		seg('setSmooth', s.smooth !== false ? 1 : 0);
		seg('setFps', s.fpsLimit|0);
		$('setMusicOn').checked = s.musicOn;
		$('setMusic').value = s.music; $('setMusic').disabled = !s.musicOn;
		$('setMusicV').textContent = s.musicOn ? s.music + '%' : 'Desligado';
		$('setEffectsOn').checked = s.effectsOn;
		$('setEffects').value = s.effects; $('setEffects').disabled = !s.effectsOn;
		$('setEffectsV').textContent = s.effectsOn ? s.effects + '%' : 'Desligado';
	}
	function change() {
		if (s.auto && !isAuto()) { keepCuts(); s.auto = false; save(); restoreAll(); render(); return; }
		save(); pushLive(); render();
	}
	$('setAuto').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { setAuto(v == '1'); render(); } });

	$('setQuality').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.quality = v; change(); } });
	$('setMsaa').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.msaa = +v; change(); } });
	$('setAutoRes').addEventListener('click', function (e) {
		var v = e.target.dataset && e.target.dataset.v;
		if (v) { s.autoRes = v == '1'; change(); restoreAll(); }
	});
	$('setScene').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.sceneFilter = v == '1'; change(); } });
	$('setShadows').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.shadows = v == '1'; change(); } });
	$('setSmooth').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.smooth = v == '1'; change(); } });
	$('setFps').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.fpsLimit = +v; change(); } });
	$('setShadowQ').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.shadowQuality = +v; change(); } });
	// sliders: while dragging (input) and when let go (change)
	function slider(id, set) {
		['input', 'change'].forEach(function (t) { $(id).addEventListener(t, function () { set(+this.value); change(); }); });
	}
	slider('setShadowDark', function (v) { s.shadowDark = v/100; });
	slider('setView', function (v) { s.view = v; });
	$('setCameraInvert').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v) { s.cameraInvert = v == '1'; change(); } });
	slider('setMusic', function (v) { s.music = v; });
	slider('setEffects', function (v) { s.effects = v; });
	$('setLang').addEventListener('change', function () { s.lang = +this.value; s.langSet = true; change(); });
	$('setResolution').addEventListener('change', function () { s.resolution = this.value; change(); pushDisplay(); });
	$('setUiLines').addEventListener('click', function (e) { var v = e.target.dataset && e.target.dataset.v; if (v != null) { s.uiLines = +v; change(); pushDisplay(); } });
	$('setScaleMode').addEventListener('click', function (e) {
		var v = e.target.dataset && e.target.dataset.v;
		if (v && window.ptDisplay) { window.ptDisplay.setScaleMode(v); render(); }
	});
	$('setMusicOn').addEventListener('change', function () { s.musicOn = this.checked; change(); });
	$('setEffectsOn').addEventListener('change', function () { s.effectsOn = this.checked; change(); });

	// ---- the in-game Settings window (sinbaram\sinMain.cpp sinOption*) ----
	// The game only draws it: rows() gives one "name<tab>value" line per option and
	// step() moves a row to its next or previous value, saved and applied as in this panel.
	function item(label, key, values, names, to, from, display) {
		return { label: label, key: key, values: values, names: names, to: to || same, from: from || same, display: display };
	}
	function same(v) { return v; }
	// rows that are not one of this panel's values
	function toggle(label, isOn, flip) {
		return { label: label, read: function () { return isOn() ? 'Ligado' : 'Desligado'; }, act: flip };
	}
	function volume(label, key) {		// in steps of 10, 0 = off
		function now() { return s[key + 'On'] ? s[key] : 0; }
		return { label: label, read: function () { return now() ? now() + '%' : 'Desligado'; },
			act: function (dir) {
				s[key] = Math.max(0, Math.min(100, (Math.round(now()/10) + dir)*10));
				s[key + 'On'] = s[key] > 0;
				change();
			} };
	}
	// one row for the shadows and their quality: the game's window has room for 16 rows
	var SHADOWS = [0, 1024, 2048, 4096, 8192], SHADOW_NAMES = ['Redonda', 'Real, baixa', 'Real, media', 'Real, alta', 'Real, ultra'];
	function shadowRow() { return s.shadows ? Math.max(1, SHADOWS.indexOf(s.shadowQuality)) : 0; }
	// one row for the colours and the smooth edges
	var QUALITY_NAMES = ['Padrao', 'Maxima', 'Maxima, liso 2x', 'Maxima, liso 4x'];
	function qualityRow() { return s.quality == 'standard' ? 0 : s.msaa == 4 ? 3 : s.msaa == 2 ? 2 : 1; }
	var MENU = [
		// texts copied at start-up change only after a reload
		item('Idioma (recarregue)', 'lang', [7, 0], ['Portugues', 'English']),
		// (a click in the game still counts as the user's own: the browser allows fullscreen)
		toggle('Tela cheia', function () { return window.ptDisplay && ptDisplay.isFullscreen(); },
			function () { if (window.ptDisplay) ptDisplay.toggleFullscreen(); }),
		toggle('Mostrar FPS', function () { return window.ptPerf && ptPerf.getMode(); },
			function () { if (window.ptPerf) ptPerf.setMode(ptPerf.getMode() ? 0 : 1); }),
		volume('Musica', 'music'),
		volume('Efeitos sonoros', 'effects'),
		{ label: 'Graficos', read: function () { return s.auto ? 'Automatico' : 'Manual'; }, act: function () { setAuto(!s.auto); } },
		item('Resolucao', 'resolution', ['auto'].concat(RES_LIST.map(function (r) { return r.w + 'x' + r.h; })), null, null, null, true),
		item('Tamanho da interface', 'uiLines', [768, 720, 600], ['Normal', 'Grande', 'Muito grande'], null, null, true),
		item('Barra do jogo', 'hudCenter', [true, false], ['Centro', 'Esquerda']),
		{ label: 'Qualidade de imagem', read: function () { return QUALITY_NAMES[qualityRow()]; },
			act: function (dir) {
				var i = (qualityRow() + dir + 4) % 4;
				s.quality = i ? 'max' : 'standard';
				s.msaa = [0, 0, 2, 4][i];
				change();
			} },
		item('Cenario ao longe', 'sceneFilter', [true, false], ['Nitido', 'Original']),
		{ label: 'Sombras', read: function () { return SHADOW_NAMES[shadowRow()]; },
			act: function (dir) {
				var i = (shadowRow() + dir + SHADOWS.length) % SHADOWS.length;
				s.shadows = i > 0;
				if (i) s.shadowQuality = SHADOWS[i];
				change();
			} },
		item('Distancia de visao', 'view', [24, VIEW_GAME, 60, 84, VIEW_MAX], ['Perto', 'Normal', 'Longe', 'Muito longe', 'Sem limite']),
		item('Movimento suave', 'smooth', [true, false], ['Ligado', 'Desligado']),
		item('Limite de FPS', 'fpsLimit', [60, 0], ['60', 'Sem limite']),
		item('Inverter camera', 'cameraInvert', [false, true], ['Nao', 'Sim'])
	];
	function indexOfValue(m) {		// numbers: the nearest (the panel's sliders have finer steps)
		var v = m.from(s[m.key]), best = 0;
		for (var i = 0; i < m.values.length; i++) {
			if (m.values[i] === v) return i;
			if (typeof v == 'number' && Math.abs(m.values[i] - v) < Math.abs(m.values[best] - v)) best = i;
		}
		return best;
	}
	Module.ptMenu = {
		rows: function () {
			return MENU.map(function (m) {
				if (m.read) return m.label + '\t' + m.read();
				var i = indexOfValue(m), v = m.values[i];
				var name = m.names ? m.names[i] : v == 'auto' ? 'Auto' : String(v) + (aboveScreen(resolveRes(v)) ? ' (acima)' : '');
				return m.label + '\t' + name;
			}).join('\n');
		},
		step: function (row, dir) {
			var m = MENU[row];
			if (!m) return;
			if (m.act) return m.act(dir < 0 ? -1 : 1);
			var n = m.values.length;
			s[m.key] = m.to(m.values[(indexOfValue(m) + (dir < 0 ? n - 1 : 1)) % n]);
			if (m.key == 'lang') s.langSet = true;
			change();
			if (m.display) pushDisplay();
		}
	};

	function show(v) { panel.hidden = !v; if (v) { render(); $('setClose').focus(); } else btn.focus(); }
	btn.addEventListener('click', function () { show(true); });
	panel.addEventListener('click', function (e) { if (e.target === panel || e.target.id == 'setClose') show(false); });
	document.addEventListener('keydown', function (e) { if (e.key == 'Escape' && !panel.hidden) { e.stopPropagation(); show(false); } }, true);
	// Mouse, touch and keys in the panel are for the panel, not the game: SDL listens
	// on the whole page (mouse-up on the document) and blocks the browser's own
	// handling of what it takes, which fought the sliders.
	['keydown', 'keyup', 'keypress', 'mousedown', 'mouseup', 'mousemove', 'click', 'dblclick', 'wheel', 'contextmenu',
	 'pointerdown', 'pointerup', 'pointermove', 'touchstart', 'touchmove', 'touchend'].forEach(function (t) {
		panel.addEventListener(t, function (e) { e.stopPropagation(); });
	});
})();
