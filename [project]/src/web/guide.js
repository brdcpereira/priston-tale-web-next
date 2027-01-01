// guide.js - the "Mapa Guia" window over the game (key M) and the X menu. For the map, sinMain.cpp only feeds it: the
// area, its exits and where the player is. The drawing (data/guide/<map>.png, made by
// tools/guide, with the part of the map it kept in data/guide/crop.json) and
// the NPC list (data/guide/npc.json, made by tools/guide/export_npc.py) are files on the site,
// and so are the ways out (data/guide/exits.json, export_exits.py): the game's own gates stand
// only near the passage, and are used where that file has nothing.
// "Mapa do Mundo" is its second window; frame() answers 2, the game's own world map, only
// when that one's files are missing.
(function () {
	var NAMES = {
		'ancientw': 'Arma Antiga', 'boss': 'Covil do Kelvezu', 'castle': 'Castelo Bless', 'crystalnest': 'Ninho de Cristal',
		'dcave': 'Santuário Sombrio', 'de-1': 'Terra Esquecida', 'de-2': 'Oásis', 'de-3': 'Campo de Batalha dos Anciões',
		'de-4': 'Terra Proibida', 'dun-1': 'Calabouço Antigo - 1º Andar', 'dun-2': 'Calabouço Antigo - 2º Andar', 'dun-3': 'Calabouço Antigo - 3º Andar',
		'dun-4': 'Templo Maldito - 1º Andar', 'dun-5': 'Templo Maldito - 2º Andar', 'dun-6': 'Templo Maldito - 3º Andar',
		'dun-7': 'Torre Sem Fim - 1º Andar', 'dun-8': 'Torre Sem Fim - 2º Andar', 'dun-9': 'Torre Sem Fim - 3º Andar', 'endless_4': 'Torre Sem Fim - 4º Andar',
		'fore-1': 'Jardim da Liberdade', 'fore-2': 'Floresta Bamboo', 'fore-3': 'Mata das Acácias',
		'forever-fall-01': 'Estrada dos Ventos', 'forever-fall-02': 'Vale Tranquilo',
		'forever-fall-03': 'Floresta das Ilusões', 'forever-fall-04': 'Floresta dos Espíritos',
		'ghostcastle-1': 'Castelo Fantasma', 'greedy': 'Lago da Ganância', 'heartoffire': 'Coração de Fogo',
		'ice1': 'Vale Gallubia', 'ice2': 'Santuário Congelado', 'ice_ura': 'Eura', 'iron-1': 'Estrada de Ferro do Caos',
		'iron-2': 'Coração de Perum', 'landofnurwn': 'Terra de Nurwn', 'll_llcave1': 'Caverna Laxe 1',
		'll_llcave2': 'Caverna Laxe 2', 'll_lldungeon1': 'Masmorra Laxe 1', 'll_lldungeon2': 'Masmorra Laxe 2',
		'll_spritsisland': 'Ilha dos Espíritos', 'll_spritsisland2': 'Ilha dos Espíritos 2',
		'll_spritsvalley': 'Vale dos Espíritos', 'll_windforest': 'Floresta do Vento',
		'll_windforest2': 'Floresta do Vento 2', 'll_windvillage': 'Vila da Floresta do Vento', 'lost': 'Ilha Perdida',
		'losttemple': 'Templo Perdido', 'mcave': 'Caverna das Abelhas', 'mine-1': 'Mina de Gelo - 1º Andar',
		'oblivion': 'Praia do Esquecimento', 'pilai': 'Pillai', 'r_ground': 'Campo Rival', 'ruin-1': 'Terra Maldita',
		'ruin-2': 'Vila Ruinen', 'ruin-3': 'Castelo dos Perdidos', 'ruin-4': 'Refúgio dos Anciões',
		'seaa': 'Abismo do Mar', 'slab': 'Laboratório Secreto', 'stemple': 'Santuário do Abismo', 'sod-1': 'Bellatra', 'sod-2': 'Torre de Ardor',
		'tcave': 'Caverna dos Cogumelos', 'village-1': 'Navisko', 'village-2': 'Ricarten', 'village-2f': 'Ricarten'
	};
	// icon (24x24 drawing), colour of the disc, legend text; the order is the naming priority
	var TYPES = {
		equip: ['M4 20l3-3m-2-2l4 4M9 15L19 4l1 1-9 11z', '#e2b879', 'Armas e armaduras'],
		shop: ['M6 9h12l-1.500 11h-9zM9 9V7a3 3 0 0 1 6 0v2', '#ecd18b', 'Loja de itens'],
		storage: ['M4 10a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v9H4zM4 12h16M11 11h2v3h-2z', '#d8b184', 'Armazém'],
		craft: ['M5 9h11l3-2v5h-7v4h3v3H8v-3h2v-4H8z', '#b9c3d6', 'Forja e misturas'],
		master: ['M12 4l2 6h6l-5 4 2 6-5-4-5 4 2-6-5-4h6z', '#cdb0e6', 'Mestre de skills'],
		quest: ['M11 4h3l-.5 11h-2zM11.5 18h2v2h-2z', '#ffd766', 'Dá missões'],
		helper: ['M10 5h4v5h5v4h-5v5h-4v-5H5v-4h5z', '#9fdce0', 'Ajudante'],
		teleport: ['M12 4a8 8 0 1 1-8 8M12 8a4 4 0 1 1-4 4', '#a9c4f2', 'Teleporte'],
		clan: ['M6 21V4m0 1h12l-3 4 3 4H6', '#e3a3b6', 'Clã e castelo'],
		guard: ['M12 4l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V7z', '#aebfda', 'Guarda'],
		event: ['M12 4l2 6h6l-5 4 2 6-5-4-5 4 2-6-5-4h6z', '#e9a3e3', 'Evento'],
		other: ['M12 9a3 3 0 1 0 .1 0z', '#e8dcb8', 'Moradores']
	};
	function icon(type) {
		return '<svg viewBox="0 0 24 24" fill="none" stroke="#33200c" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="' + TYPES[type][0] + '"/></svg>';
	}
	// what the map writes over a marker; the NPC's own name is in the tooltip
	var ROLE = { equip: 'Armas', shop: 'Mercador', storage: 'Armazém', craft: 'Forja', master: 'Mestre', quest: 'Missões', helper: 'Ajudante', teleport: 'Teleporte', clan: 'Clã' };
	function role(type, name) { return /^Ferreir/.test(name) ? 'Ferreiro' : ROLE[type]; }
	var ARROW = '<svg viewBox="0 0 40 40"><path d="M3 7L38 20 3 33l8-13z" fill="#ffc62e" stroke="#2a1800" stroke-width="2.500" stroke-linejoin="round"/><path d="M6 10l28 10H13z" fill="#fff0a0"/></svg>';
	var ME = '<svg viewBox="0 0 30 30"><path d="M15 2l10 25-10-6-10 6z" fill="#5fd6dc" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><path d="M15 5v15l-7 4z" fill="#b9f4f4"/></svg>';
	var PORTAL = '<svg viewBox="0 0 48 48" fill="none" stroke-linecap="round"><circle cx="24" cy="24" r="21" fill="#0d2b3f" stroke="#e8d9a4" stroke-width="3"/>' +
		'<path d="M24 9a15 15 0 1 1-15 15M24 15a9 9 0 1 1-9 9M24 20a4 4 0 1 1-4 4" stroke="#6fe3f5" stroke-width="3"/></svg>';
	var LEATHER = 'repeating-linear-gradient(45deg,#0000 0 3px,#00000014 3px 4px),repeating-linear-gradient(-45deg,#0000 0 3px,#ffffff08 3px 4px),';
	var CSS =
		'.pg{position:absolute;inset:0;z-index:20;display:none;align-items:center;justify-content:center;gap:14px;pointer-events:none;' +
		'color:#f4ead0;font:14px/1.3 Georgia,serif;user-select:none}' +
		'.pg-win,.pg-legend{pointer-events:auto}.pg.world>.pg-win:not(.pw),.pg.world>.pg-legend,.pg:not(.world)>.pw{display:none!important}' +
		// frame: copper bevel around a dark window
		'.pg-win{position:relative;margin-top:20px;padding:26px 16px 0;background:#0b0c0bf2;border:7px solid;border-color:#9a6440 #5a3420 #4a2a19 #83522f;border-radius:7px;' +
		'box-shadow:inset 0 0 0 2px #1c0f07,inset 0 0 0 3px #7a4e2f,0 0 0 2px #160c06,0 14px 44px #000d}' +
		'.pg-title{position:absolute;left:50%;top:-27px;transform:translateX(-50%);width:min(290px,60%);height:38px;box-sizing:border-box;text-align:center;' +
		'font:bold 19px/32px Georgia,serif;letter-spacing:1.500px;color:#ffd84f;text-shadow:0 2px 2px #000,0 0 6px #000;' +
		'background:linear-gradient(#4d5a48,#20271f 45%,#12160f 55%,#39442f);border:3px solid;border-color:#7c8a6b #333d2c #262e20 #67745a;border-radius:4px;box-shadow:0 0 0 2px #0a0d08,0 4px 10px #000a}' +
		'.pg-title:before,.pg-title:after{content:"";position:absolute;top:9px;width:11px;height:11px;transform:rotate(45deg);background:radial-gradient(#d6ff7a,#5d9a1e 60%,#24430a);border:2px solid #1a240f}' +
		'.pg-title:before{left:13px}.pg-title:after{right:13px}' +
		'.pg button{font:bold 15px/1.2 Georgia,serif;color:#ffd84f;text-shadow:0 1px 2px #000;cursor:pointer;padding:7px 22px;border-radius:5px;' +
		'background:' + LEATHER + 'linear-gradient(#5b3a26,#2e1a0f);border:3px solid;border-color:#a9764c #5d3820 #4a2a17 #8b5b38;box-shadow:0 0 0 2px #170c05,inset 0 0 8px #000a}' +
		'.pg button:hover{color:#fff3b8;filter:brightness(1.25)}.pg button:active{transform:translateY(1px)}' +
		'.pg .pg-x{position:absolute;right:-6px;top:-6px;width:34px;height:34px;padding:5px;z-index:4}' +
		'.pg-x svg{display:block;width:100%;height:100%}' +
		'.pg button:disabled{color:#b3a688;cursor:default;filter:none;transform:none}' +
		'.pg-go{position:absolute;z-index:9;width:0;height:0}.pg-go:before{content:"";position:absolute;left:-9px;top:-9px;width:12px;height:12px;border:3px solid #ffd84f;border-radius:50%;box-shadow:0 0 0 2px #1a0c03,inset 0 0 0 2px #1a0c03}' +
		'.pg-go div{position:absolute;left:0;bottom:16px;transform:translateX(-50%);display:flex;gap:8px;padding:8px;background:#0b0c0bf2;border:2px solid #9a6440;border-radius:5px;box-shadow:0 0 0 2px #160c06,0 4px 12px #000b}' +
		'.pg-go button{white-space:nowrap}.pg-go.low div{bottom:auto;top:16px}.pg-go.left div{left:-24px;transform:none}.pg-go.right div{left:auto;right:-24px;transform:none}' +
		'.pg-area{position:absolute;right:0;top:0;z-index:3;min-width:32%;padding:8px 16px 9px;background:#0c1310f0;border:1px solid #8c7440;box-sizing:border-box}' +
		'.pg-area b{display:block;font-size:19px;color:#ffd84f}.pg-area span{color:#bfe6a8;font:bold 15px/1.4 system-ui,sans-serif}' +
		'.pg-map{position:relative;overflow:hidden;background:#d9c493;border:2px solid #0a0704;box-shadow:0 0 0 1px #8a6a3c}' +
		'.pg-map img{display:block;width:100%;height:100%}' +
		'.pg-fail{display:flex;height:100%;align-items:center;justify-content:center;padding:0 20px;box-sizing:border-box;text-align:center;font:bold 19px/1.4 Georgia,serif;color:#4a2a19}' +
		'.pg-m{position:absolute;box-sizing:border-box;transform:translate(-50%,-50%);width:30px;height:30px;border-radius:50%;' +
		'border:2.500px solid #1d1208;box-shadow:0 0 0 1px #f7ebc8aa,0 2px 6px #000a;z-index:1}' +
		'.pg-m svg{display:block;width:100%;height:100%}' +
		'.pg-m.dot{width:13px;height:13px;border-width:2px}.pg-m.dot svg{display:none}' +
		'.pg-c{position:absolute;right:-12px;bottom:-10px;min-width:19px;height:19px;border-radius:10px;background:#120b05;color:#fff;border:1px solid #e9a3e3;' +
		'font:bold 12px/19px system-ui,sans-serif;text-align:center}' +
		'.pg-n,.pg-en{position:absolute;white-space:nowrap;font-weight:bold;color:#fff8e2;pointer-events:none;z-index:2;' +
		'text-shadow:-1px -1px 0 #1d1006,1px -1px 0 #1d1006,-1px 1px 0 #1d1006,1px 1px 0 #1d1006,0 0 4px #1d1006,0 2px 5px #1d1006}' +
		// a name touches its marker, so that it is not read as the place itself
		'.pg-n{font-size:15px;line-height:18px;transform:translate(-50%,-34px)}.pg-n.low{transform:translate(-50%,16px)}' +
		'.pg-en{font-size:18px;line-height:24px}' +
		'.pg-e{position:absolute;width:42px;height:42px;margin:-21px 0 0 -21px;z-index:1;filter:drop-shadow(0 2px 3px #0009)}' +
		'.pg-e.warp{width:46px;height:46px;margin:-23px 0 0 -23px;filter:drop-shadow(0 0 7px #59dcf5)}' +
		'.pg-me{position:absolute;width:30px;height:30px;margin:-15px 0 0 -15px;z-index:2;filter:drop-shadow(0 0 2px #000) drop-shadow(0 2px 3px #000a)}' +
		'.pg svg{display:block}' +
		'.pg-pt{position:absolute;box-sizing:border-box;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:#7fd66a;border:2px solid #fff;box-shadow:0 0 0 1px #143a0c}' +
		'.pg-legend{color-scheme:dark;box-sizing:border-box;width:206px;overflow:auto;border:2px solid #a08048;background:#0c1310f0;padding:12px 14px;font:14px/1.3 system-ui,sans-serif;box-shadow:0 0 0 2px #0a0704,0 10px 30px #000a}' +
		'.pg-legend b{display:block;margin-bottom:8px;padding-bottom:4px;font-size:17px;color:#ffd84f;border-bottom:3px solid #a8864a}' +
		'.pg-legend div{display:flex;align-items:center;gap:10px;margin:5px 0}' +
		'.pg-legend i{flex:none;display:flex;width:28px;height:28px;align-items:center;justify-content:center}' +
		'.pg-legend i>*{position:static!important;margin:0!important;transform:none!important;flex:none}' +
		'.pg-opts{display:flex;justify-content:center;gap:30px;padding:9px 0;font:16px/1.3 system-ui,sans-serif}' +
		'.pg-opts label{display:flex;gap:9px;align-items:center;cursor:pointer}' +
		'.pg-opts input{appearance:none;width:19px;height:19px;margin:0;background:#0c0a06;border:2px solid #c79a4b;cursor:pointer}' +
		'.pg-opts input:checked{background:#0c0a06 url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 16 16\'%3E%3Cpath d=\'M2 8l4 5 8-11\' fill=\'none\' stroke=\'%23ffd84f\' stroke-width=\'3\'/%3E%3C/svg%3E") center/100%}' +
		'.pg-opts input:focus-visible,.pg button:focus-visible{outline:2px solid #fff}' +
		'.pg-foot{display:flex;justify-content:space-between;margin:0 -16px;padding:6px 14px;background:' + LEATHER + 'linear-gradient(#8a5230,#5c341d);border-top:3px solid #2a160b;box-shadow:inset 0 2px 0 #b57a4e}';

	var KEY = 'pt-guide';
	var opt = { npc: true, party: true, names: true, legend: true };
	try { var saved = JSON.parse(localStorage.getItem(KEY) || '{}'); for (var k in opt) if (k in saved) opt[k] = !!saved[k]; } catch (e) {}

	var box, mapEl, img, areaEl, legendEl, meEl, npcs = null, crops = null, ways = null, loading = false;
	var map = null, own = null, result = 0, last = 0, party = [], partyEls = [];

	function add(parent, cls, text) {
		var d = document.createElement('div');
		d.className = cls;
		if (text) d.textContent = text;
		parent.appendChild(d);
		return d;
	}
	function marker(parent, type) {
		var m = add(parent, type === 'other' ? 'pg-m dot' : 'pg-m');
		m.innerHTML = icon(type);
		m.style.background = TYPES[type][1];
		return m;
	}
	function areaName(key) { return NAMES[key] || NAMES[key.replace(/^o_/, '')] || key; }
	function keyOf(path) { return path.split(/[\\\/]/).pop().replace(/\.tga$/i, '').toLowerCase(); }
	// the game area the picture shows: the drawing is cut to the land (crop.json)
	function view() {
		var c = (crops && crops[map.key]) || [0, 0, 1, 1], w = map.r - map.l, h = map.b - map.t;
		return { l: map.l + c[0] * w, r: map.l + c[2] * w, b: map.b - c[1] * h, t: map.b - c[3] * h };
	}
	// game position -> percent of the picture (north, the higher z, is up)
	function at(x, z) { var v = view(); return [(x - v.l) * 100 / (v.r - v.l), (v.b - z) * 100 / (v.b - v.t)]; }
	// the ways out of the area: [{x, z, to, warp, angle}]
	function exits() {
		var list = ways && ways[map.key];
		if (list) return list.map(function (e) { return { to: e[0], x: e[1], z: e[2], warp: e.length < 4, angle: e[3] }; });
		return map.exits.filter(function (e) { var p = at(e.x, e.z); return p[0] > -5 && p[0] < 105 && p[1] > -5 && p[1] < 105; });
	}
	function place(el, p) { el.style.left = p[0] + '%'; el.style.top = p[1] + '%'; }

	function build() {
		var stage = document.querySelector('.pt-stage');
		if (!stage) return false;
		var style = document.createElement('style');
		style.textContent = CSS;
		document.head.appendChild(style);
		box = add(stage, 'pg');
		box.setAttribute('role', 'dialog');
		box.setAttribute('aria-label', 'Mapa Guia');
		// the keyboard stays with the game (M and Esc close the window there)
		box.addEventListener('mousedown', function (e) {
			if (e.target.tagName === 'INPUT' && e.target.type === 'search') return;
			e.preventDefault();
			if (document.activeElement && document.activeElement.type === 'search') document.activeElement.blur();
		});
		box.addEventListener('contextmenu', function (e) { e.preventDefault(); });
		var win = add(box, 'pg-win');
		add(win, 'pg-title', 'Mapa Guia');
		var x = document.createElement('button');
		x.className = 'pg-x'; x.setAttribute('aria-label', 'Fechar');
		x.innerHTML = '<svg viewBox="0 0 20 20" stroke-linecap="round"><path d="M4 4l12 12M16 4L4 16" stroke="#1a0c03" stroke-width="6"/><path d="M4 4l12 12M16 4L4 16" stroke="#ffd84f" stroke-width="3"/></svg>';
		x.onclick = function () { result = 0; hide(); };
		win.appendChild(x);
		mapEl = add(win, 'pg-map');
		mapEl.addEventListener('click', pick);
		legendEl = add(box, 'pg-legend');
		legendEl.appendChild(document.createElement('b')).textContent = 'Legenda';
		function row(text, make) {
			var r = add(legendEl, ''), slot = r.appendChild(document.createElement('i'));
			make(slot);
			r.appendChild(document.createTextNode(text));
		}
		Object.keys(TYPES).forEach(function (t) { row(TYPES[t][2], function (s) { marker(s, t); }); });
		row('Saída', function (s) { add(s, 'pg-e').innerHTML = ARROW; });
		row('Portal', function (s) { var e = add(s, 'pg-e warp'); e.innerHTML = PORTAL; e.style.width = e.style.height = '28px'; });
		row('Você', function (s) { add(s, 'pg-me').innerHTML = ME; });
		row('Grupo', function (s) { add(s, 'pg-pt'); });
		var opts = add(win, 'pg-opts'), foot = add(win, 'pg-foot');
		[['npc', 'NPCs'], ['names', 'Nomes'], ['party', 'Grupo'], ['legend', 'Legenda']].forEach(function (o) {
			var label = document.createElement('label'), c = document.createElement('input');
			c.type = 'checkbox'; c.checked = opt[o[0]];
			c.onchange = function () {
				opt[o[0]] = c.checked;
				try { localStorage.setItem(KEY, JSON.stringify(opt)); } catch (e) {}
				fit(); markers();
			};
			label.appendChild(c);
			label.appendChild(document.createTextNode(o[1]));
			opts.appendChild(label);
		});
		[['Mapa do Mundo', function () { world.show(true); }], ['Fechar', function () { result = 0; hide(); }]].forEach(function (b) {
			var el = document.createElement('button');
			el.textContent = b[0];
			el.onclick = b[1];
			foot.appendChild(el);
		});
		world = makeWorld();
		window.addEventListener('resize', fit);
		// the game stopped feeding the window (back to character select, a crash): take it away
		setInterval(function () {
			if (result === 1 && !document.hidden && performance.now() - last > 3000) { result = 0; hide(); }
		}, 1000);
		return true;
	}

	function hide() {
		if (box) box.style.display = 'none';
		if (world) world.show(false);
		map = own;
	}

	// the largest picture of the area's own shape that fits the game's window
	function fit() {
		if (!map || !box || box.style.display === 'none') return;
		var stage = box.parentNode, v = view(), ratio = (v.r - v.l) / (v.b - v.t);
		legendEl.style.display = opt.legend ? '' : 'none';
		var w = stage.clientWidth - 70 - (opt.legend ? 220 : 0), h = stage.clientHeight - 172;
		var mw = Math.max(200, Math.min(w, h * ratio));
		mapEl.style.width = mw + 'px';
		mapEl.style.height = mw / ratio + 'px';
		legendEl.style.maxHeight = stage.clientHeight - 40 + 'px';
	}

	// ---- walking to a place of any area: AutoWalk.cpp does it in legs, from exit to exit
	var trip = null, limits = {};
	function bare(key) { return key.replace(/^o_/, ''); }
	// [areas left to cross, distance, exit] of the exit to take next from an area at x, z; undefined: no way
	function exitTo(from, to, x, z, shut) {
		function open(e) { return shut.indexOf(e) < 0 && !limits[e[0]]; }
		function hops(key) {
			var seen = {}, list = [key], n = 0;
			for (seen[key] = 1; list.length; n++) {
				if (seen[to]) return n;
				list = list.reduce(function (out, k) {
					((ways && ways[k]) || []).filter(open).forEach(function (e) { if (!seen[e[0]]) { seen[e[0]] = 1; out.push(e[0]); } });
					return out;
				}, []);
			}
			return seen[to] ? n : Infinity;
		}
		return ((ways && ways[from]) || []).filter(open).map(function (e) { return [hops(e[0]), Math.hypot(e[1] - x, e[2] - z), e]; })
			.filter(function (v) { return v[0] < Infinity; }).sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; })[0];
	}
	// the areas a place of the world may be in, the likeliest first. The world map's bounds overlap a
	// little at the borders; the caves are not on it: there, the area whose ways out are nearest
	var lands = null;
	function areasAt(x, z, from) {
		var hits = Object.keys(ways).map(function (k) {
			var r = (lands[k] || {}).r;
			return [k, r ? Math.min((x - r[0]) / (r[2] - r[0]), (r[2] - x) / (r[2] - r[0]), (z - r[1]) / (r[3] - r[1]), (r[3] - z) / (r[3] - r[1])) : -1];
		}).filter(function (v) { return v[1] >= 0; });
		if (!hits.length) hits = Object.keys(ways).filter(function (k) { return !(lands[k] || {}).r; }).map(function (k) {
			var p = ways[k].map(function (e) { return [e[1], e[2]]; }).concat(((npcs && npcs[k]) || []).map(function (n) { return [n[2], n[3]]; }));
			return [k, -Math.min.apply(null, p.map(function (q) { return Math.hypot(q[0] - x, q[1] - z); }))];
		}).filter(function (v) { return v[1] > -6000; });
		return hits.sort(function (a, b) { return (b[0] === from) - (a[0] === from) || b[1] - a[1]; }).map(function (v) { return v[0]; });
	}
	function denied(to) {		// why one cannot walk to an area, '' when one can
		var from = bare(own.key);
		if (from === to || exitTo(from, to, 0, 0, [])) return '';
		return limits[to] ? 'Exige nível ' + limits[to] : 'Sem caminho a pé daqui';
	}
	function walkTo(to, goal) {		// goal: [x, z], or null for just inside the area
		trip = { to: to, goal: goal, shut: [], away: to !== bare(own.key) };
		result = 3; hide();
	}

	// a click on an area: offer to walk there
	var goEl = null;
	function pick(e) {
		if (goEl && goEl.contains(e.target)) return;
		if (goEl) { goEl.remove(); goEl = null; }
		if (!map || !own) return;
		var to = bare(map.key), why = denied(to);
		var r = mapEl.getBoundingClientRect(), v = view(), px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
		if (px < 0 || px > 1 || py < 0 || py > 1) return;
		goEl = add(mapEl, 'pg-go' + (py < .2 ? ' low' : '') + (px < .2 ? ' left' : px > .8 ? ' right' : ''));
		place(goEl, [px * 100, py * 100]);
		var bar = add(goEl, '');
		[[why || 'Ir até aqui', function () {
			walkTo(to, [Math.round(v.l + px * (v.r - v.l)), Math.round(v.b - py * (v.b - v.t))]);
		}, why], ['Cancelar', function () { goEl.remove(); goEl = null; }]].forEach(function (b) {
			var el = bar.appendChild(document.createElement('button'));
			el.textContent = b[0]; el.onclick = b[1]; el.disabled = !!b[2];
		});
	}

	function markers() {
		if (!map || !crops) return;
		mapEl.textContent = '';
		goEl = null;
		img = document.createElement('img');
		img.alt = areaName(map.key);
		img.draggable = false;
		var kind = (crops[map.key] || [])[4] || 'png';
		img.src = 'data/guide/' + encodeURIComponent(map.key) + '.' + kind + '?v=' + encodeURIComponent(window.PT_BUILD || '');
		mapEl.appendChild(img);
		// NPCs of a kind that stand together share one marker with their number
		var groups = [];
		((opt.npc && npcs && npcs[map.key]) || []).forEach(function (n) {
			var p = at(n[2], n[3]), type = TYPES[n[1]] ? n[1] : 'other';
			if (p[0] < 0 || p[0] > 100 || p[1] < 0 || p[1] > 100) return;
			var near = groups.filter(function (o) { return o.type === type && Math.hypot(o.p[0] - p[0], o.p[1] - p[1]) < 5; })[0];
			if (near) {		// the marker stays in the middle of them
				near.names.push(n[0]);
				near.p = near.p.map(function (v, i) { return v + (p[i] - v) / near.names.length; });
			}
			else groups.push({ type: type, p: p, names: [n[0]] });
		});
		var names = [];
		groups.forEach(function (o) {
			var m = marker(mapEl, o.type);
			m.title = o.names.join(', ') + ' - ' + TYPES[o.type][2];
			place(m, o.p);
			if (o.names.length > 1) add(m, 'pg-c', String(o.names.length));
			// shops and services are named; all show the NPC's name when pointed at
			if (opt.names && ROLE[o.type]) {
				var label = add(mapEl, 'pg-n', role(o.type, o.names[0]));
				place(label, o.p);
				names.push([Object.keys(TYPES).indexOf(o.type), label]);
			}
		});
		var corner = false, ports = [];
		exits().forEach(function (e) {
			var p = at(e.x, e.z).map(function (v) { return Math.max(3, Math.min(97, v)); });
			var arrow = add(mapEl, e.warp ? 'pg-e warp' : 'pg-e'), label = add(mapEl, 'pg-en', areaName(e.to));
			var turn = e.angle === undefined ? Math.atan2(p[1] - 50, p[0] - 50) * 180 / Math.PI : e.angle;
			arrow.innerHTML = e.warp ? PORTAL : ARROW;
			if (!e.warp) arrow.style.transform = 'rotate(' + turn + 'deg)';
			place(arrow, p);
			place(label, p);
			if (e.warp && p[1] < 92) ports.push(label);
			if (p[0] > 60 && p[1] < 16) corner = true;
			// the name: over a portal or an arrow to the side, beside an arrow up or down
			var beside = !e.warp && Math.abs(Math.sin(turn * Math.PI / 180)) > .7;
			var x = beside ? (p[0] > 70 ? 'calc(-100% - 20px)' : '20px') : e.warp ? '-50%' : p[0] > 50 ? 'calc(-100% + 20px)' : '-20px';
			label.style.transform = 'translate(' + x + ',' + (beside ? '-50%' : p[1] < 10 ? '20px' : '-46px') + ')';
		});
		areaEl.style.left = corner ? '0' : 'auto';		// the area's name leaves the way out in sight
		areaEl.style.right = corner ? 'auto' : '0';
		mapEl.appendChild(areaEl);
		// a name that would cover another goes below its marker, or is left out (shops come first)
		var spots = [].map.call(mapEl.querySelectorAll('.pg-m'), function (el) { return el.getBoundingClientRect(); });
		ports.forEach(function (label) { if (collides(label, spots)) label.style.transform = 'translate(-50%,24px)'; });
		var taken = [].map.call(mapEl.querySelectorAll('.pg-en,.pg-area,.pg-m:not(.dot),.pg-e'), function (el) { return el.getBoundingClientRect(); });
		function collides(el, only) {
			var r = el.getBoundingClientRect();
			return (only || taken).some(function (o) { return r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top; });
		}
		names.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (n) {
			if (collides(n[1])) n[1].className = 'pg-n low';
			if (collides(n[1])) n[1].style.display = 'none';
			else taken.push(n[1].getBoundingClientRect());
		});
		partyEls = [];
		meEl = add(mapEl, 'pg-me');
		meEl.innerHTML = ME;
		if (map !== own) meEl.style.display = 'none';
	}

	// ---- Mapa do Mundo --------------------------------------------------------------------
	// data/guide/world.jpg and world.json: tools/guide/export_world.py and draw_world.py
	var world = null;
	var WORLD_CSS =
		'.pw{width:calc(100% - 70px);height:calc(100% - 60px);box-sizing:border-box;display:flex;flex-direction:column}' +
		'.pw-top{position:relative;display:flex;gap:12px;margin:0 30px 10px 0;z-index:5}' +
		'.pw-top input{width:min(360px,60%);box-sizing:border-box;height:32px;padding:0 12px;background:#0b0b09;border:1px solid #a8864a;color:#f4ead0;font:15px system-ui,sans-serif;outline:none;color-scheme:dark}' +
		'.pw-top input:focus{border-color:#ffd84f;box-shadow:0 0 0 1px #ffd84f}' +
		'.pw-found{position:absolute;left:0;top:34px;width:min(420px,80%);max-height:46vh;overflow:auto;background:#0c1310f8;border:1px solid #a8864a;font:14px/1.3 system-ui,sans-serif;color-scheme:dark}' +
		'.pw-found:empty{display:none}.pw-found div{padding:7px 12px;cursor:pointer;border-bottom:1px solid #ffffff12}.pw-found div:hover{background:#4a2e1a}' +
		'.pw-found b{color:#ffd84f}.pw-found span{color:#c9bd9c}' +
		'.pw-view{position:relative;flex:1;min-height:0;overflow:hidden;cursor:grab;background:#cfc29a;border:2px solid #0a0704;box-shadow:0 0 0 1px #8a6a3c;touch-action:none}' +
		'.pw-view.drag{cursor:grabbing}.pw-in{position:absolute}.pw-in img{display:block;width:100%;height:100%;pointer-events:none}' +
		'.pg .pw-l{position:absolute;transform:translate(-50%,-50%);white-space:nowrap;padding:3px 13px 4px;font-size:15px;border-width:2px;border-radius:3px;z-index:2}' +
		'.far .pw-l small{display:none}.pg .far .pw-l{font-size:13px;padding:2px 9px 3px}.pw-l small{display:block;font:11px/1.1 system-ui,sans-serif;color:#e2cfa0;text-align:center}' +
		'.pg .pw-l.on{color:#fff;border-color:#ffe98a;box-shadow:0 0 0 2px #170c05,0 0 14px #ffd84f;z-index:4}.pw-l:hover{z-index:4}' +
		'.pg .pw-d{position:absolute;transform:translate(-50%,-50%);width:32px;height:32px;padding:3px;border-radius:50%;border:2px solid #14100a;background:#86cfd0;box-shadow:0 0 0 1px #f7ebc8aa,0 2px 6px #000a;z-index:3}' +
		'.pw-d svg{width:100%;height:100%}' +
		'.pw-me{position:absolute;width:34px;height:34px;margin:-17px 0 0 -17px;z-index:5;pointer-events:none;filter:drop-shadow(0 0 3px #000) drop-shadow(0 0 7px #7ff)}' +
		'.pw-pt{z-index:5;pointer-events:none}.pg-pt[data-n]::after{content:attr(data-n);position:absolute;left:50%;top:13px;transform:translateX(-50%);white-space:nowrap;font:bold 14px/1 Arial,sans-serif;color:#b6ff9e;text-shadow:0 0 3px #000,0 0 3px #000,0 1px 2px #000}' +
		'.pw-zoom{position:absolute;right:12px;bottom:12px;display:flex;flex-direction:column;gap:9px;z-index:6}.pg .pw-zoom button{width:38px;height:34px;padding:0;font-size:20px}' +
		'.pw-rose{position:absolute;left:14px;bottom:12px;width:112px;height:112px;z-index:4;pointer-events:none;filter:drop-shadow(0 3px 8px #000a)}' +
		'.pw-side{position:absolute;right:62px;top:10px;width:270px;max-width:60%;max-height:calc(100% - 20px);box-sizing:border-box;overflow:auto;z-index:7;background:#0c1310f2;border:2px solid #a08048;padding:11px 14px;font:14px/1.45 system-ui,sans-serif;color-scheme:dark;cursor:default}' +
		'.pw-side h3{margin:0 24px 6px 0;font:bold 18px Georgia,serif;color:#ffd84f}.pw-side h4{margin:9px 0 3px;font:bold 13px system-ui,sans-serif;color:#d9b469;border-bottom:1px solid #a8864a88}' +
		'.pw-side p{margin:0;display:flex;justify-content:space-between;gap:10px}.pw-side p span{color:#c9bd9c;white-space:nowrap}.pw-side p.go{cursor:pointer}.pw-side p.go:hover{color:#ffd84f}' +
		'.pg .pw-side button{margin-top:11px;width:100%}.pg .pw-side .shut{position:absolute;right:6px;top:6px;width:26px;height:26px;margin:0;padding:0}' +
		'.pw .pg-foot{align-items:center;margin-top:10px}.pw-hint{font:14px system-ui,sans-serif;color:#f4ead0}.pw-hint kbd{font:bold 12px system-ui,sans-serif;color:#ffd84f;background:#0b0b09;border:1px solid #a8864a;padding:1px 7px;margin:0 3px}' +
		'.pw-foot{display:flex;gap:10px}';
	var CAVE = '<svg viewBox="0 0 24 24" fill="none" stroke="#14100a" stroke-width="2.400" stroke-linecap="round"><path d="M4 20v-7a8 8 0 0 1 16 0v7M9 20v-7a3 3 0 0 1 6 0v7"/></svg>';
	var ROSE = (function () {
		var s = '<svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="57" fill="#16110b" stroke="#c49a4e" stroke-width="3"/><circle cx="60" cy="60" r="46" fill="#dcc48c" stroke="#6b4a20" stroke-width="2"/>';
		for (var a = 0; a < 360; a += 10) s += '<path d="M60 6v' + (a % 30 ? 4 : 7) + '" stroke="#e8cf95" stroke-width="1.500" transform="rotate(' + a + ' 60 60)"/>';
		[[45, 26, '#8a6a3a', '#b8935a'], [0, 42, '#3a2510', '#a33a1e']].forEach(function (r) {
			for (var a = 0; a < 360; a += 90) s += '<g transform="rotate(' + (a + r[0]) + ' 60 60)"><path d="M60 ' + (60 - r[1]) + 'L68 52 60 60z" fill="' + r[2] + '"/><path d="M60 ' + (60 - r[1]) + 'L52 52 60 60z" fill="' + (a || r[0] ? '#f3e2b4' : r[3]) + '" stroke="#3a2510" stroke-width=".6"/></g>';
		});
		return s + '<circle cx="60" cy="60" r="5" fill="#c49a4e" stroke="#3a2510"/><text x="60" y="16" font="Georgia" font-weight="bold" font-size="11" fill="#ffd84f" text-anchor="middle">N</text></svg>';
	})();
	function plain(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }

	function makeWorld() {
		document.head.appendChild(document.createElement('style')).textContent = WORLD_CSS;
		var dots = [], data = null, asked = false, scale = 0, cx = 0, cy = 0, at0 = null, pos = null, labels = {}, picked = null, IW = 2700, IH = 0;
		var win = add(box, 'pg-win pw');
		add(win, 'pg-title', 'Mapa do Mundo');
		var x = document.createElement('button');
		x.className = 'pg-x'; x.setAttribute('aria-label', 'Fechar');
		x.innerHTML = box.querySelector('.pg-x').innerHTML;
		x.onclick = function () { result = 0; hide(); };
		win.appendChild(x);
		var top = add(win, 'pw-top'), find = top.appendChild(document.createElement('input')), found = add(top, 'pw-found');
		find.type = 'search'; find.placeholder = 'Buscar região, NPC, monstro ou chefe'; find.setAttribute('aria-label', find.placeholder);
		var bossBtn = top.appendChild(document.createElement('button')); bossBtn.textContent = 'Chefes';
		var view = add(win, 'pw-view'), inner = add(view, 'pw-in'), pic = inner.appendChild(document.createElement('img')), me = add(inner, 'pw-me');
		pic.alt = 'Mapa do Mundo'; pic.draggable = false; me.innerHTML = ME; me.style.display = 'none';
		add(view, 'pw-rose').innerHTML = ROSE;
		var side = add(view, 'pw-side'); side.style.display = 'none';
		var zoom = add(view, 'pw-zoom');
		var foot = add(win, 'pg-foot');
		add(foot, 'pw-hint').innerHTML = '<kbd>M</kbd>ou<kbd>Esc</kbd>fecha · role para aproximar · arraste para mover';
		var right = add(foot, 'pw-foot');
		[['Mapa da Região', function () { api.show(false); showArea(own); }], ['Fechar', x.onclick]].forEach(function (b) {
			var el = right.appendChild(document.createElement('button')); el.textContent = b[0]; el.onclick = b[1];
		});

		// ---- moving about: (cx,cy) is the picture's point (0-1) in the middle of the view
		function least() { return Math.max(view.clientWidth / IW, view.clientHeight / IH); }
		function draw() {
			if (!data || !view.clientWidth) return;
			scale = Math.max(least(), Math.min(1.5, scale));
			var w = IW * scale, h = IH * scale, vw = view.clientWidth, vh = view.clientHeight;
			cx = w > vw ? Math.max(vw / 2 / w, Math.min(1 - vw / 2 / w, cx)) : .5;
			cy = h > vh ? Math.max(vh / 2 / h, Math.min(1 - vh / 2 / h, cy)) : .5;
			inner.style.width = w + 'px'; inner.style.height = h + 'px';
			inner.style.left = vw / 2 - cx * w + 'px'; inner.style.top = vh / 2 - cy * h + 'px';
			if (spread !== scale) { spread = scale; arrange(w, h); }
		}
		// names that would lie on one another, or on a dungeon, move aside
		var spread = 0, order = [], doors = [];
		function arrange(w, h) {
			inner.classList.toggle('far', scale < .56);
			var used = doors.map(function (p) { return [p[0] * w, p[1] * h, 19, 19]; });
			order.forEach(function (l) {
				var hw = l.b.offsetWidth / 2 + 3, hh = l.b.offsetHeight / 2 + 3, x = l.p[0] * w, y = l.p[1] * h, best = null;
				for (var r = 0; r < 5 && !best; r++) for (var k = 0; k < (r ? 6 : 1) && !best; k++) {
					var dx = r ? [0, 0, -1, 1, -1, 1][k] * r * 22 : 0, dy = r ? [-1, 1, -1, -1, 1, 1][k] * r * 17 : 0;
					if (!used.some(function (u) { return Math.abs(u[0] - x - dx) < u[2] + hw && Math.abs(u[1] - y - dy) < u[3] + hh; })) best = [dx, dy];
				}
				best = best || [0, 0];
				used.push([x + best[0], y + best[1], hw, hh]);
				l.b.style.marginLeft = best[0] + 'px'; l.b.style.marginTop = best[1] + 'px';
			});
		}
		function zoomBy(k, px, py) {		// about a point of the view
			var vw = view.clientWidth, vh = view.clientHeight, old = scale;
			if (px === undefined) { px = vw / 2; py = vh / 2; }
			scale = Math.max(least(), Math.min(1.5, scale * k));
			cx += (px - vw / 2) * (1 / old - 1 / scale) / IW; cy += (py - vh / 2) * (1 / old - 1 / scale) / IH;
			draw();
		}
		function point(x, z) { var v = data.view; return [(x - v[0]) / (v[2] - v[0]), (v[3] - z) / (v[3] - v[1])]; }
		function spot(key) {		// where an area, or the way into a dungeon, is on the picture
			var a = data.areas[key]; if (!a) return null;
			if (a.r) { var o = a.o || [0, 0]; return point(a.c[0] + o[0], a.c[1] + o[1]); }
			return a.e ? point(a.e[0], a.e[1]) : null;
		}
		function look(p) { if (p) { cx = p[0]; cy = p[1]; scale = Math.max(scale, .6); draw(); } }
		[['+', 'Aproximar', function () { zoomBy(1.3); }], ['−', 'Afastar', function () { zoomBy(1 / 1.3); }], ['◎', 'Onde estou', function () { look(pos); }]].forEach(function (b) {
			var el = zoom.appendChild(document.createElement('button')); el.textContent = b[0]; el.title = b[1]; el.setAttribute('aria-label', b[1]); el.onclick = b[2];
		});
		box.addEventListener('wheel', function (e) { e.stopPropagation(); }, { passive: true });
		view.addEventListener('wheel', function (e) {
			if (side.contains(e.target)) return;
			e.preventDefault();
			var r = view.getBoundingClientRect(); zoomBy(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) / 260), e.clientX - r.left, e.clientY - r.top);
		}, { passive: false });
		view.addEventListener('pointerdown', function (e) { if (e.button === 0 && !side.contains(e.target) && !zoom.contains(e.target)) at0 = [e.clientX, e.clientY, cx, cy, false]; });
		window.addEventListener('pointermove', function (e) {
			if (!at0) return;
			var dx = e.clientX - at0[0], dy = e.clientY - at0[1];
			if (!at0[4] && Math.hypot(dx, dy) < 10) return;
			at0[4] = true; view.classList.add('drag');
			cx = at0[2] - dx / (IW * scale); cy = at0[3] - dy / (IH * scale); draw();
		}, true);
		window.addEventListener('pointerup', function () { if (at0) { var moved = at0[4]; at0 = null; view.classList.remove('drag'); if (moved) dragged = performance.now(); } }, true);
		var dragged = 0;
		view.addEventListener('click', function (e) { if (performance.now() - dragged < 60) { e.stopPropagation(); e.preventDefault(); } }, true);
		// on the picture itself: the area there
		view.addEventListener('click', function (e) {
			if (!data || (e.target !== view && e.target !== inner)) return;
			var r = inner.getBoundingClientRect(), v = data.view, x = v[0] + (e.clientX - r.left) / r.width * (v[2] - v[0]), z = v[3] - (e.clientY - r.top) / r.height * (v[3] - v[1]), best = null, deep = -.5;		// between areas: the nearest, not far out at sea
			Object.keys(data.areas).forEach(function (k) {
				var a = data.areas[k], o = a.o || [0, 0], b = a.r; if (!b) return;
				var d = Math.min((x - o[0] - b[0]) / (b[2] - b[0]), (b[2] + o[0] - x) / (b[2] - b[0]), (z - o[1] - b[1]) / (b[3] - b[1]), (b[3] + o[1] - z) / (b[3] - b[1]));
				if (d > deep) { deep = d; best = k; }
			});
			if (best) openArea(best);
		});
		window.addEventListener('resize', draw);

		// ---- the panel on the right: an area, a dungeon, or the bosses
		function panel(title) {
			side.textContent = ''; side.style.display = ''; side.scrollTop = 0;
			var s = side.appendChild(document.createElement('button')); s.className = 'shut'; s.textContent = '×'; s.setAttribute('aria-label', 'Fechar painel');
			s.onclick = function () { pick(null); side.style.display = 'none'; };
			side.appendChild(document.createElement('h3')).textContent = title;
		}
		function line(l, r, go) {
			var p = side.appendChild(document.createElement('p')); p.appendChild(document.createTextNode(l));
			if (r) p.appendChild(document.createElement('span')).textContent = r;
			if (go) { p.className = 'go'; p.onclick = go; }
		}
		// bosses come at these hours of the server's clock (UTC), at a minute drawn each hour
		function next(hours) {
			var now = new Date();
			for (var i = now.getUTCMinutes() < 46 ? 0 : 1; i < 25; i++) if (hours.indexOf((now.getUTCHours() + i) % 24) >= 0) return i;
			return 99;
		}
		function when(hours) {
			if (hours.length > 22) return 'toda hora';
			var i = next(hours); if (i > 24) return '';
			var h = new Date(Date.now() + i * 3600000).getHours();
			return i ? 'às ' + h + 'h' : 'nesta hora';
		}
		function pick(key) {
			if (picked && labels[picked]) labels[picked].classList.remove('on');
			picked = key;
			if (key && labels[key]) labels[key].classList.add('on');
		}
		function levels(a) { return a.m.length ? 'Nível ' + a.m[0][1] + (a.m[a.m.length - 1][1] > a.m[0][1] ? '–' + a.m[a.m.length - 1][1] : '') : ''; }
		function openArea(key) {
			var a = data.areas[key], people = (npcs && npcs[key]) || [];
			pick(key); panel(areaName(key));
			if (!a.r) line(a.e ? 'Masmorra: entrada no ponto marcado' : 'Não aparece no mapa-múndi');
			if (a.m.length) { side.appendChild(document.createElement('h4')).textContent = 'Monstros'; a.m.forEach(function (m) { line(m[0], 'Nv ' + m[1]); }); }
			if (a.b.length) { side.appendChild(document.createElement('h4')).textContent = 'Chefes (seu horário)'; a.b.forEach(function (b) { line(b[0], 'Nv ' + b[1] + ' · ' + when(b[2])); }); }
			if (people.length) {
				side.appendChild(document.createElement('h4')).textContent = 'NPCs';
				people.slice(0, 14).forEach(function (n) { line(n[0], (TYPES[n[1]] || TYPES.other)[2]); });
				if (people.length > 14) line('e mais ' + (people.length - 14));
			}
			if (own && bare(own.key) !== key) {
				var why = denied(key), go = side.appendChild(document.createElement('button'));
				go.textContent = why || 'Ir até lá'; go.disabled = !!why;
				go.onclick = function () {		// in a town: to the NPC nearest its middle
					var c = a.c, spots = /^village|^pilai|^ice_ura/.test(key) && c ? people.map(function (n) { return [n[2], n[3]]; }) : [];
					walkTo(key, spots.sort(function (p, q) { return Math.hypot(p[0] - c[0], p[1] - c[1]) - Math.hypot(q[0] - c[0], q[1] - c[1]); })[0] || null);
				};
			}
			if (a.r && crops && crops[key]) {
				var b = side.appendChild(document.createElement('button')); b.textContent = 'Abrir mapa';
				b.onclick = function () { api.show(false); showArea(own && own.key.replace(/^o_/, '') === key ? own : { key: key, l: a.r[0], t: a.r[1], r: a.r[2], b: a.r[3], exits: [] }); };
			}
		}
		bossBtn.onclick = function () {
			pick(null); panel('Chefes');
			line('Próxima aparição, no seu horário');
			var all = [];
			Object.keys(data.areas).forEach(function (k) { data.areas[k].b.forEach(function (b) { if (b[2].length) all.push([b[2].length > 22 ? 98 : next(b[2]), b, k]); }); });
			all.sort(function (a, b) { return a[0] - b[0] || a[1][1] - b[1][1]; }).forEach(function (v) {
				line(v[1][0] + ' (' + v[1][1] + ')', when(v[1][2]), function () { look(spot(v[2])); openArea(v[2]); });
				side.lastChild.title = areaName(v[2]);
			});
		};

		// ---- search
		['keydown', 'keyup', 'keypress'].forEach(function (n) {
			find.addEventListener(n, function (e) { e.stopPropagation(); if (n === 'keydown' && e.key === 'Escape') { find.value = ''; found.textContent = ''; find.blur(); } if (n === 'keydown' && e.key === 'Enter' && found.firstChild) found.firstChild.click(); });
		});
		find.addEventListener('input', function () {
			found.textContent = '';
			var q = plain(find.value.trim()), hits = [];
			if (q.length < 2 || !data) return;
			Object.keys(data.areas).forEach(function (k) {
				var a = data.areas[k], where = areaName(k);
				if (plain(where).indexOf(q) >= 0) hits.push([0, where, a.r ? 'Região' : 'Masmorra', k]);
				a.b.forEach(function (b) { if (plain(b[0]).indexOf(q) >= 0) hits.push([1, b[0], 'Chefe · ' + where, k]); });
				a.m.forEach(function (m) { if (plain(m[0]).indexOf(q) >= 0) hits.push([3, m[0], 'Monstro nv ' + m[1] + ' · ' + where, k]); });
				((npcs && npcs[k]) || []).forEach(function (n) { if (plain(n[0]).indexOf(q) >= 0) hits.push([2, n[0], 'NPC · ' + where, k]); });
			});
			hits.sort(function (a, b) { return a[0] - b[0]; }).slice(0, 14).forEach(function (h) {
				var d = add(found, ''); d.appendChild(document.createElement('b')).textContent = h[1] + ' '; d.appendChild(document.createElement('span')).textContent = h[2];
				d.onclick = function () { found.textContent = ''; find.value = ''; find.blur(); look(spot(h[3])); openArea(h[3]); };
			});
			if (!hits.length) add(found, '', 'Nada encontrado');
		});

		function fill() {
			IH = IW * (data.view[3] - data.view[1]) / (data.view[2] - data.view[0]);
			delete data.areas.quest_iv;		// the rank-up arena is no place to go
			lands = lands || data.areas;
			pic.src = 'data/guide/world.jpg?v=' + encodeURIComponent(window.PT_BUILD || '');
			var caves = {};
			Object.keys(data.areas).forEach(function (k) {
				var a = data.areas[k], p = spot(k);
				if (a.r) {
					var b = inner.appendChild(document.createElement('button')); b.className = 'pw-l'; b.textContent = areaName(k);
					var lv = levels(a); if (lv && !/^village|^pilai|^castle/.test(k)) b.appendChild(document.createElement('small')).textContent = lv;
					place(b, [p[0] * 100, p[1] * 100]); labels[k] = b; b.onclick = function () { openArea(k); };
					order.push({ b: b, p: p, town: /^village|^pilai|^ice_ura/.test(k) });
				} else if (p) (caves[p] = caves[p] || []).push(k);
			});
			order.sort(function (a, b) { return b.town - a.town; });		// towns keep their place
			Object.keys(caves).forEach(function (c) {
				var list = caves[c], p = spot(list[0]), b = inner.appendChild(document.createElement('button')); b.className = 'pw-d'; b.innerHTML = CAVE;
				b.title = list.map(areaName).join(', '); b.setAttribute('aria-label', b.title);
				place(b, [p[0] * 100, p[1] * 100]); doors.push(p);
				b.onclick = function () {
					if (list.length === 1) return openArea(list[0]);
					pick(null); panel('Masmorras');
					list.forEach(function (k) { line(areaName(k), levels(data.areas[k]), function () { openArea(k); }); });
				};
			});
		}
		var api = {
			open: function () { return box.classList.contains('world'); },
			show: function (on) {
				box.classList.toggle('world', on);
				if (!on) { found.textContent = ''; find.value = ''; find.blur(); side.style.display = 'none'; pick(null); return; }
				if (data) { scale = .62; if (pos) { cx = pos[0]; cy = pos[1]; } draw(); return; }
				if (asked) return;
				asked = true;
				fetch('data/guide/world.json?v=' + encodeURIComponent(window.PT_BUILD || '')).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
					.then(function (j) { data = j; fill(); scale = .62; cx = .3; cy = .55; at1 = false; draw(); })
					.catch(function (e) { asked = false; console.warn('[web] world map: ' + e.message); box.classList.remove('world'); result = 2; box.style.display = 'none'; });	// the game's own world map
			},
			// every frame while open: where the player is
			me: function (x, z, angle, members) {
				if (!data) return;
				while (dots.length < members.length) dots.push(add(inner, 'pg-pt pw-pt'));
				dots.forEach(function (el, i) {		// the party, wherever they are
					var m = members[i], k = m && ways && areasAt(m[0], m[1], bare(own.key))[0], a = k && data.areas[k], o = a && a.o || [0, 0], p = a && (a.r ? point(m[0] + o[0], m[1] + o[1]) : spot(k));
					el.style.display = p ? '' : 'none';
					if (p) { place(el, [p[0] * 100, p[1] * 100]); el.dataset.n = m[2]; }
				});
				var key = own.key.replace(/^o_/, ''), a = data.areas[key], p = null;
				if (a && a.r) p = point(own.key === key ? x + (a.o ? a.o[0] : 0) : a.c[0], own.key === key ? z + (a.o ? a.o[1] : 0) : a.c[1]);
				else if (a) p = spot(key);
				me.style.display = p ? '' : 'none';
				if (!p) return;
				pos = p; place(me, [p[0] * 100, p[1] * 100]);
				me.style.transform = 'rotate(' + angle * 360 / 4096 + 'deg)';
				if (!at1) { at1 = true; look(p); }		// first time: start at the player
			}
		}, at1 = false;
		return api;
	}

	// the lists, fetched once; the window redraws when they are here. A failure is said in the
	// window and tried once more by itself, then again when the window is next opened
	function loadLists(again) {
		if ((npcs && crops) || loading) return;
		loading = true;
		var get = function (name) {
			return fetch('data/guide/' + name + '?v=' + encodeURIComponent(window.PT_BUILD || ''))
				.then(function (r) { if (!r.ok) throw new Error(name + ': HTTP ' + r.status); return r.json(); });
		};
		Promise.all([get('npc.json'), get('crop.json'), get('exits.json')])
			.then(function (j) { npcs = j[0]; crops = j[1]; ways = j[2]; loading = false; fit(); markers(); })
			.catch(function (e) {
				loading = false;
				console.warn('[web] guide: ' + e.message);
				mapEl.textContent = '';
				goEl = null;
				add(mapEl, 'pg-fail', 'Não foi possível carregar o mapa.');
				if (!again) setTimeout(function () { loadLists(true); }, 4000);
			});
	}

	// the Mapa Guia window on an area: the player's own, or one picked on the world map
	function showArea(m) {
		map = m;
		if (!areaEl) { areaEl = document.createElement('div'); areaEl.className = 'pg-area'; }
		areaEl.textContent = '';
		areaEl.appendChild(document.createElement('b')).textContent = areaName(m.key);
		areaEl.appendChild(document.createElement('span')).textContent = m === own ? 'Você está aqui' : 'Outra região';
		fit();
		markers();
	}

	window.ptGuide = {
		// open the window on an area: path of its map picture and the game area it covers
		map: function (path, l, t, r, b) {
			if (!box && !build()) return;
			own = { key: keyOf(path), l: l, t: t, r: r, b: b, exits: [] };
			limits = {};
			result = 1;
			last = performance.now();
			loadLists();
			if (box.style.display === 'flex' && world.open()) return;		// walked into another area while looking at the world
			box.style.display = 'flex';
			showArea(own);
		},
		exit: function (x, z, path, warp) {
			if (!own) return;
			own.exits.push({ x: x, z: z, to: keyOf(path), warp: warp });
		},
		member: function (x, z, name) { party.push([x, z, name || '']); },
		// every game frame while open. Returns 1 open, 0 closed, 2 wants the world map, 3 walk to goal
		frame: function (x, z, angle) {
			last = performance.now();
			var members = party;
			party = [];
			if (result !== 1 || !map) return result;
			if (world.open()) { world.me(x, z, angle, opt.party ? members : []); return result; }
			if (map !== own || !meEl) return result;
			// exits arrive after map(): draw them once they are all in
			if (map.exits.length && !map.drawn) { map.drawn = true; markers(); }
			place(meEl, at(x, z));
			meEl.style.transform = 'rotate(' + angle * 360 / 4096 + 'deg)';
			var show = opt.party ? members : [];
			while (partyEls.length < show.length) partyEls.push(add(mapEl, 'pg-pt'));
			partyEls.forEach(function (el, i) {
				el.style.display = i < show.length ? '' : 'none';
				if (i < show.length) { place(el, at(show[i][0], show[i][1])); el.dataset.n = show[i][2]; }
			});
			return result;
		},
		close: function () { result = 0; hide(); },
		levels: function () { limits = {}; },
		level: function (path, level) { var k = bare(keyOf(path)); limits[k] = Math.max(limits[k] || 0, level); },	// an area closed to the player
		// AutoWalk.cpp: the next leg. from: 0 the start, 1 out of the last exit, 2 that exit cannot be reached.
		// Returns 0 no way, 1 walk to goal, 2 to a passage, 3 to a portal, 4 arrived
		leg: function (from, path, x, z) {
			if (!trip) return 0;
			if (from === 0) trip.at = bare(keyOf(path));
			if (from === 1) trip.at = bare(trip.exit[0]);
			if (from === 2) trip.shut.push(trip.exit);
			if (trip.at === trip.to) {
				if (trip.goal) this.goal = trip.goal;
				return trip.goal ? 1 : 4;
			}
			var next = exitTo(trip.at, trip.to, x, z, trip.shut);
			if (!next || (from === 2 && next[0] > trip.left)) return 0;		// another door to the same place, not a tour of the world
			trip.left = next[0];
			trip.exit = next[2];
			this.goal = [trip.exit[1], trip.exit[2]];
			return trip.exit.length < 4 ? 3 : 2;
		},
		// AutoHunt.cpp: the way to the party's leader, at lx, lz of any area. turn: how many tries failed
		// (the next likeliest area then). Returns 1 when there is one
		follow: function (path, x, z, lx, lz, name, turn) {
			if (!box && !build()) return 0;
			if (!ways) loadLists();
			if (!lands && !this.asked) {
				this.asked = true;
				fetch('data/guide/world.json?v=' + encodeURIComponent(window.PT_BUILD || '')).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
					.then(function (j) { lands = j.areas; }).catch(function (e) { window.ptGuide.asked = false; console.warn('[web] follow: ' + e.message); });
			}
			if (!ways || !lands) return 0;
			var from = bare(keyOf(path)), can = areasAt(lx, lz, from).filter(function (k) { return k === from || exitTo(from, k, x, z, []); });
			if (!can.length) return 0;
			var to = can[turn % can.length];
			trip = { to: to, goal: [lx, lz], shut: [], away: to !== from, who: name };
			return 1;
		},
		here: function (path) { return trip && trip.at === bare(keyOf(path)) ? 1 : 0; },
		goal: [0, 0]
	};

	// ---- the walk to that point: AutoWalk.cpp tells how it goes
	var WALK = [null, ['Caminhando até ', 'ESC'], ['Não há caminho até esse ponto'], ['Você chegou ao destino']];
	var walkEl = null, walkTimer = 0;
	window.ptWalk = function (what) {
		var stage = document.querySelector('.pt-stage'), text = WALK[what];
		if (!stage) return;
		if (!walkEl) {
			document.head.appendChild(document.createElement('style')).textContent =
				'.pk{position:absolute;left:50%;top:34%;z-index:18;transform:translate(-50%,-50%);max-width:86%;box-sizing:border-box;pointer-events:none;user-select:none;padding:9px 30px 11px;text-align:center;' +
				'font:bold 18px/1.4 Georgia,serif;letter-spacing:.5px;color:#ffd84f;text-shadow:0 2px 2px #000,0 0 6px #000;' +
				'background:linear-gradient(#4d5a48e8,#20271fe8 45%,#12160fe8 55%,#39442fe8);border:3px solid;border-color:#7c8a6b #333d2c #262e20 #67745a;border-radius:4px;box-shadow:0 0 0 2px #0a0d08,0 4px 14px #000a}' +
				'.pk b{display:inline-block;padding:0 9px;color:#ffd84f;background:#0b0c0b;border:2px solid #c79a4b;border-radius:4px;font-size:15px}';
			walkEl = add(stage, 'pk');
			walkEl.setAttribute('role', 'status');
		}
		clearTimeout(walkTimer);
		walkEl.textContent = text ? what === 1 ? text[0] + (trip && trip.who || (trip && trip.away ? areaName(trip.to) : 'o destino selecionado')) + ', para cancelar ' : text[0] : '';
		if (text && text[1]) walkEl.appendChild(document.createElement('b')).textContent = text[1];
		walkEl.style.display = text ? '' : 'none';
		if (what > 1) walkTimer = setTimeout(function () { walkEl.style.display = 'none'; }, 2500);
	};

	// ---- the quest card: a quest to take or to hand in, with a button that walks to whoever waits
	// for it (sinbaram/sinQuestCard.h). data/guide/quest.json, made by tools/guide/export_npc.py:
	// { the NPC's number on the server: [name, [area, x, z], ...] }
	var CARD = [['Quest disponível', 'Fazer a quest'], ['Quest pronta para entregar', 'Entregar'], ['Quest em andamento', 'Fazer a quest']];
	var CARD_CSS =
		'.pq{position:absolute;left:14px;top:30%;z-index:17;width:236px;box-sizing:border-box;display:none;user-select:none;padding:10px 14px 13px;font:14px/1.35 system-ui,sans-serif;color:#e9e2d0;' +
		'background:linear-gradient(#4d5a48f2,#20271ff2 30%,#12160ff2 75%,#2b3324f2);border:3px solid;border-color:#7c8a6b #333d2c #262e20 #67745a;border-radius:4px;box-shadow:0 0 0 2px #0a0d08,0 4px 14px #000a}' +
		'.pq small{display:block;padding-right:20px;font-size:12px;color:#9fdc9a}.pq.hand small{color:#ffcf5a}' +
		'.pq b{display:block;margin:1px 0 5px;font:bold 17px/1.25 Georgia,serif;color:#ffd84f;text-shadow:0 1px 2px #000}' +
		'.pq p{margin:0 0 4px}.pq p+p{color:#b9c8ae}.pq p.why{color:#ff9a7a}' +
		'.pq button{cursor:pointer;color:#ffe9a8;text-shadow:0 1px 2px #000}' +
		'.pq .go{display:block;width:100%;margin-top:9px;padding:7px 0;font:bold 15px/1.2 Georgia,serif;background:linear-gradient(#9a6a34,#5c3616);border:2px solid #c79a4b;border-radius:4px}' +
		'.pq .go:hover{background:linear-gradient(#b98343,#74461e)}.pq .go:active{filter:brightness(.85)}' +
		'.pq .off{position:absolute;right:5px;top:5px;width:22px;height:22px;padding:0;font:bold 15px/1 system-ui;background:none;border:0}.pq button:focus-visible{outline:2px solid #fff}';
	var card = null, people = null, asked = false, pressed = false, away = {}, cardKey = '', whyTimer = 0;
	// the nearest of the places an NPC stands at: [area, x, z], undefined when none can be walked to
	function spot(who, from, x, z) {
		return people[who].slice(1).map(function (p) {
			var e = p[0] === from ? null : exitTo(from, p[0], x, z, []);
			return [e === null ? Math.hypot(p[1] - x, p[2] - z) / 1e6 : e ? 1 + e[0] : Infinity, p];
		}).filter(function (v) { return v[0] < Infinity; }).sort(function (a, b) { return a[0] - b[0]; }).map(function (v) { return v[1]; })[0];
	}
	window.ptQuest = {
		// four times a second while there is one. Returns 1 once its button was pressed
		show: function (quest, kind, who, name, what) {
			if (!card) {
				var stage = document.querySelector('.pt-stage');
				if (!stage || (!box && !build())) return 0;
				document.head.appendChild(document.createElement('style')).textContent = CARD_CSS;
				card = add(stage, 'pq');
				card.setAttribute('role', 'status');
				card.addEventListener('mousedown', function (e) { e.preventDefault(); });
				card.addEventListener('contextmenu', function (e) { e.preventDefault(); });
			}
			if ((!people || !ways) && !asked) {
				asked = true;
				setTimeout(function () { asked = false; }, 10000);
				loadLists();
				fetch('data/guide/quest.json?v=' + encodeURIComponent(window.PT_BUILD || '')).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
					.then(function (j) { people = j; }).catch(function (e) { console.warn('[web] quests: ' + e.message); });
			}
			if (!people || !ways || !people[who]) return 0;
			var key = quest + ':' + kind + ':' + who;
			if (key !== cardKey) {
				cardKey = key; pressed = false;
				card.textContent = '';
				card.className = kind === 1 ? 'pq hand' : 'pq';
				card.appendChild(document.createElement('small')).textContent = CARD[kind][0];
				card.appendChild(document.createElement('b')).textContent = name;
				if (kind !== 1) card.appendChild(document.createElement('p')).textContent = what;
				card.appendChild(document.createElement('p')).textContent = 'Fale com ' + people[who][0] + (people[who].length === 2 ? ', em ' + areaName(people[who][1][0]) : '') + '.';
				var go = card.appendChild(document.createElement('button')), off = card.appendChild(document.createElement('button'));
				go.className = 'go'; go.textContent = CARD[kind][1]; go.onclick = function () { pressed = true; };
				off.className = 'off'; off.textContent = '\u00d7'; off.title = 'Esconder este aviso'; off.setAttribute('aria-label', off.title);
				off.onclick = function () { away[key] = true; card.style.display = 'none'; };
			}
			card.style.display = away[key] ? 'none' : 'block';
			var was = pressed;
			pressed = false;
			return was ? 1 : 0;
		},
		off: function (quest, kind, who) { return away[quest + ':' + kind + ':' + who] ? 1 : 0; },		// closed by the player
		hide: function () { if (card) card.style.display = 'none'; pressed = false; },
		// the way there: 1 when there is one
		go: function (path, x, z) {
			var from = bare(keyOf(path)), who = cardKey.split(':')[2], p = spot(who, from, x, z);
			if (p) { trip = { to: p[0], goal: [p[1], p[2]], shut: [], away: p[0] !== from, who: people[who][0] }; return 1; }
			var why = card.querySelector('.why') || card.insertBefore(document.createElement('p'), card.querySelector('.go'));
			why.className = 'why'; why.textContent = 'Não há caminho a pé daqui. Volte à cidade e tente de novo.';
			clearTimeout(whyTimer);
			whyTimer = setTimeout(function () { why.remove(); }, 6000);
			return 0;
		}
	};

	// ---- the mouse: the game draws its own arrow in the canvas and hides the browser's. Over a
	// window of the page (this one, the X menu, a message) the page draws that same arrow, in the
	// same size, and the canvas still hears the mouse, so the game's arrow stays right under it.
	// (Not a CSS cursor: Chrome shows the system's arrow instead of a large one near the edges.)
	(function () {
		var stage = document.querySelector('.pt-stage'), canvas = document.getElementById('canvas'), art = new Image(), passing = false;
		if (!stage || !canvas) return;
		art.alt = '';
		art.style.cssText = 'position:absolute;left:0;top:0;z-index:2147483647;pointer-events:none;display:none;max-width:none';
		art.onload = function () {
			document.head.appendChild(document.createElement('style')).textContent = '.pt-stage,.pt-stage :not(canvas){cursor:none!important}';
			stage.appendChild(art);
		};
		art.src = 'data/guide/cursor.png';
		stage.addEventListener('mousemove', function (e) {
			if (passing) return;
			var own = e.target === canvas;
			art.style.display = own ? 'none' : 'block';
			if (own) return;
			var game = window.Module && Module.ptGameSize, r = canvas.getBoundingClientRect(), a = stage.getBoundingClientRect();
			art.style.width = 32 * r.height / (game ? game.h : 720) + 'px';
			art.style.transform = 'translate(' + (e.clientX - a.left) + 'px,' + (e.clientY - a.top) + 'px)';
			passing = true;
			canvas.dispatchEvent(new MouseEvent('mousemove', { clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY, buttons: e.buttons }));
			passing = false;
		}, true);
		stage.addEventListener('mouseleave', function () { art.style.display = 'none'; });
	})();

	// ---- the X menu: planks on chains over the button, in the game's own art and pixel size
	// (data/guide/menu.png, made by tools/guide/draw_menu.py: at rest on the left, lit on the
	// right). sinInterFace.cpp calls frame() while it is open, with the point (0-1 of the
	// game's picture) they hang above
	var ITEMS = [['Atualizar Jogo', 1, 'Salva o personagem e recarrega a página na versão mais nova'], ['Personagens', 1, 'Salva e volta à entrada, para trocar de personagem'],
		['Configurações', 2, ''], ['Ajuda', 3, ''], ['Sair', 1, 'Salva e sai do jogo']];
	var PLANK = 118, PITCH = 31, MENU_H = 150, BAR = 38;		// menu.png; BAR: from that point to the bottom of the picture
	var MENU_CSS =
		'.pm{position:absolute;z-index:19;display:none;user-select:none;width:calc(var(--s)*118px);height:calc(var(--s)*150px)}' +
		'.pm,.pm button{background:var(--art) 0 0/calc(var(--s)*236px) auto no-repeat}' +
		'.pm button{position:absolute;left:0;width:100%;height:calc(var(--s)*21px);margin:0;padding:0;border:0;outline:none;cursor:pointer;opacity:0}' +
		'.pm button:hover,.pm button:focus-visible{opacity:1}.pm button:active{filter:brightness(.85)}';
	var menu = null, choice = 0, menuAt = 0;
	window.ptMenu = {
		frame: function (x, y) {
			var stage = document.querySelector('.pt-stage'), c = choice;
			if (!stage) return 0;
			if (!menu) {
				document.head.appendChild(document.createElement('style')).textContent = MENU_CSS;
				menu = add(stage, 'pm');
				menu.style.setProperty('--art', 'url("' + new URL('data/guide/menu.png?v=' + encodeURIComponent(window.PT_BUILD || ''), location.href) + '")');
				menu.setAttribute('role', 'menu');
				menu.setAttribute('aria-label', 'Sistema');
				menu.addEventListener('mousedown', function (e) { e.preventDefault(); });
				menu.addEventListener('contextmenu', function (e) { e.preventDefault(); });
				ITEMS.forEach(function (it, i) {
					var b = document.createElement('button');
					b.title = it[2]; b.setAttribute('role', 'menuitem'); b.setAttribute('aria-label', it[0]);
					b.style.top = 'calc(var(--s)*' + i * PITCH + 'px)';
					b.style.backgroundPosition = 'calc(var(--s)*' + -PLANK + 'px) calc(var(--s)*' + -i * PITCH + 'px)';
					b.onclick = function () { choice = it[1]; menu.style.display = 'none'; };
					menu.appendChild(b);
				});
				// the game stops calling when the menu closes
				setInterval(function () { if (menu.style.display === 'block' && performance.now() - menuAt > 250) menu.style.display = 'none'; }, 100);
			}
			choice = 0;
			if (c && performance.now() - menuAt < 1000) return c;
			menuAt = performance.now();
			// the picture inside the stage, and how many page pixels one game pixel takes
			var a = stage.getBoundingClientRect(), c2 = document.getElementById('canvas'), r = c2 ? c2.getBoundingClientRect() : a;
			var s = r.height * (1 - y) / BAR, half = (PLANK / 2 + 2) * s;
			menu.style.setProperty('--s', s);
			menu.style.left = r.left - a.left + Math.max(half, Math.min(r.width - half, x * r.width)) - PLANK / 2 * s + 'px';
			menu.style.top = r.top - a.top + y * r.height - MENU_H * s + 'px';
			menu.style.display = 'block';
			return 0;
		}
	};
})();
