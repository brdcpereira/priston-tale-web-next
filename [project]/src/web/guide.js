// guide.js - the "Mapa Guia" window over the game (key M). sinMain.cpp only feeds it: the
// area, its exits and where the player is. The drawing (data/guide/<map>.png, made by
// tools/guide, with the part of the map it kept in data/guide/crop.json) and
// the NPC list (data/guide/npc.json, made by tools/guide/export_npc.py) are files on the site.
(function () {
	var NAMES = {
		'ancientw': 'Armas Antigas', 'boss': 'Covil de Kelvezu', 'castle': 'Castelo Bless', 'crystalnest': 'Ninho de Cristal',
		'dcave': 'Santuário das Trevas', 'de-1': 'Terra Esquecida', 'de-2': 'Oásis', 'de-3': 'Campo de Batalha dos Antigos',
		'de-4': 'Terra Proibida', 'dun-1': 'Prisão Antiga 1F', 'dun-2': 'Prisão Antiga 2F', 'dun-3': 'Prisão Antiga 3F',
		'dun-4': 'Templo Amaldiçoado 1F', 'dun-5': 'Templo Amaldiçoado 2F', 'dun-6': 'Templo Amaldiçoado 3F',
		'dun-7': 'Torre sem Fim 1F', 'dun-8': 'Torre sem Fim 2F', 'dun-9': 'Torre sem Fim 3F', 'endless_4': 'Torre sem Fim 4F',
		'fore-1': 'Jardim da Liberdade', 'fore-2': 'Floresta de Bambu', 'fore-3': 'Floresta de Acácia',
		'forever-fall-01': 'Estrada do Vento', 'forever-fall-02': 'Vale da Tranquilidade',
		'forever-fall-03': 'Terra do Crepúsculo', 'forever-fall-04': 'Floresta dos Espíritos',
		'ghostcastle-1': 'Castelo Fantasma', 'greedy': 'Lago da Ganância', 'heartoffire': 'Coração de Fogo',
		'ice1': 'Vale Gallubia', 'ice2': 'Santuário Congelado', 'ice_ura': 'Eura', 'iron-1': 'Ferrovia do Caos',
		'iron-2': 'Coração de Perum', 'landofnurwn': 'Terra de Nurwn', 'll_llcave1': 'Caverna Laxe 1',
		'll_llcave2': 'Caverna Laxe 2', 'll_lldungeon1': 'Masmorra Laxe 1', 'll_lldungeon2': 'Masmorra Laxe 2',
		'll_spritsisland': 'Ilha dos Espíritos', 'll_spritsisland2': 'Ilha dos Espíritos 2',
		'll_spritsvalley': 'Vale dos Espíritos', 'll_windforest': 'Floresta do Vento',
		'll_windforest2': 'Floresta do Vento 2', 'll_windvillage': 'Vila da Floresta do Vento', 'lost': 'Terra do Caos',
		'losttemple': 'Templo Perdido', 'mcave': 'Caverna da Colmeia', 'mine-1': 'Mina de Gelo 1F',
		'oblivion': 'Praia do Esquecimento', 'pilai': 'Pillai', 'r_ground': 'Campo Rival', 'ruin-1': 'Terra Amaldiçoada',
		'ruin-2': 'Vila Ruinen', 'ruin-3': 'Castelo dos Perdidos', 'ruin-4': 'Refúgio dos Antigos',
		'seaa': 'Mar do Abismo', 'stemple': 'Templo do Mar Profundo', 'sod-1': 'Bellatra', 'sod-2': 'Torre de Ardor',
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
		'.pg-win,.pg-legend{pointer-events:auto}' +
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
		'.pg-area{position:absolute;right:0;top:0;z-index:3;min-width:32%;padding:8px 16px 9px;background:#0c1310f0;border:1px solid #8c7440;box-sizing:border-box}' +
		'.pg-area b{display:block;font-size:19px;color:#ffd84f}.pg-area span{color:#bfe6a8;font:bold 15px/1.4 system-ui,sans-serif}' +
		'.pg-map{position:relative;overflow:hidden;background:#d9c493;border:2px solid #0a0704;box-shadow:0 0 0 1px #8a6a3c}' +
		'.pg-map img{display:block;width:100%;height:100%}' +
		'.pg-m{position:absolute;box-sizing:border-box;transform:translate(-50%,-50%);width:30px;height:30px;border-radius:50%;' +
		'border:2.500px solid #1d1208;box-shadow:0 0 0 1px #f7ebc8aa,0 2px 6px #000a;z-index:1}' +
		'.pg-m svg{display:block;width:100%;height:100%}' +
		'.pg-m.dot{width:13px;height:13px;border-width:2px}.pg-m.dot svg{display:none}' +
		'.pg-c{position:absolute;right:-12px;bottom:-10px;min-width:19px;height:19px;border-radius:10px;background:#120b05;color:#fff;border:1px solid #e9a3e3;' +
		'font:bold 12px/19px system-ui,sans-serif;text-align:center}' +
		'.pg-n,.pg-en{position:absolute;white-space:nowrap;font-weight:bold;color:#fff8e2;pointer-events:none;z-index:2;' +
		'text-shadow:-1px -1px 0 #1d1006,1px -1px 0 #1d1006,-1px 1px 0 #1d1006,1px 1px 0 #1d1006,0 0 4px #1d1006,0 2px 5px #1d1006}' +
		// a name stands off its marker, tied to it by a line
		'.pg-n{font-size:16px;line-height:20px;transform:translate(-50%,-58px)}.pg-n.low{transform:translate(-50%,38px)}' +
		'.pg-n:after{content:"";position:absolute;left:50%;top:21px;height:23px;width:2px;margin-left:-1px;background:#f3dfa4;box-shadow:0 0 0 1px #1d1006aa}' +
		'.pg-n.low:after{top:-23px}' +
		'.pg-en{font-size:18px}' +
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

	var box, mapEl, img, areaEl, legendEl, meEl, npcs = null, crops = null, loading = false;
	var map = null, result = 0, last = 0, party = [], partyEls = [];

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
		box.addEventListener('mousedown', function (e) { e.preventDefault(); });
		box.addEventListener('contextmenu', function (e) { e.preventDefault(); });
		var win = add(box, 'pg-win');
		add(win, 'pg-title', 'Mapa Guia');
		var x = document.createElement('button');
		x.className = 'pg-x'; x.setAttribute('aria-label', 'Fechar');
		x.innerHTML = '<svg viewBox="0 0 20 20" stroke-linecap="round"><path d="M4 4l12 12M16 4L4 16" stroke="#1a0c03" stroke-width="6"/><path d="M4 4l12 12M16 4L4 16" stroke="#ffd84f" stroke-width="3"/></svg>';
		x.onclick = function () { result = 0; hide(); };
		win.appendChild(x);
		mapEl = add(win, 'pg-map');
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
		[['Mapa do Mundo', 2], ['Fechar', 0]].forEach(function (b) {
			var el = document.createElement('button');
			el.textContent = b[0];
			el.onclick = function () { result = b[1]; box.style.display = 'none'; };
			foot.appendChild(el);
		});
		window.addEventListener('resize', fit);
		// the game stopped feeding the window (back to character select, a crash): take it away
		setInterval(function () {
			if (result === 1 && !document.hidden && performance.now() - last > 3000) { result = 0; hide(); }
		}, 1000);
		return true;
	}

	function hide() { if (box) box.style.display = 'none'; }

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

	function markers() {
		if (!map || !crops) return;
		mapEl.textContent = '';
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
			var near = groups.filter(function (o) { return o.type === type && Math.hypot(o.p[0] - p[0], o.p[1] - p[1]) < (type === 'event' ? 12 : 6); })[0];
			if (near) near.names.push(n[0]);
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
		map.exits.forEach(function (e) {
			var p = at(e.x, e.z).map(function (v) { return Math.max(3, Math.min(97, v)); });
			var arrow = add(mapEl, e.warp ? 'pg-e warp' : 'pg-e');
			arrow.innerHTML = e.warp ? PORTAL : ARROW;
			if (!e.warp) arrow.style.transform = 'rotate(' + Math.round(Math.atan2(p[1] - 50, p[0] - 50) / (Math.PI / 4)) * 45 + 'deg)';
			place(arrow, p);
			var label = add(mapEl, 'pg-en', areaName(e.to));
			label.style.top = 'calc(' + p[1] + '% + ' + (p[1] < 12 ? 24 : -58) + 'px)';	// above, clear of the guard at the gate
			if (e.warp) { label.style.left = p[0] + '%'; label.style.transform = 'translateX(-50%)'; return; }
			if (p[0] > 60) label.style.right = 'calc(' + (100 - p[0]) + '% - 10px)';
			else label.style.left = 'calc(' + p[0] + '% - 10px)';
		});
		mapEl.appendChild(areaEl);
		// a name that would cover another goes below its marker, or is left out (shops come first)
		var taken = [].map.call(mapEl.querySelectorAll('.pg-en,.pg-area,.pg-m:not(.dot),.pg-e'), function (el) { return el.getBoundingClientRect(); });
		function collides(el) {
			var r = el.getBoundingClientRect();
			return taken.some(function (o) { return r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top; });
		}
		names.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (n) {
			if (collides(n[1])) n[1].className = 'pg-n low';
			if (collides(n[1])) n[1].style.display = 'none';
			else taken.push(n[1].getBoundingClientRect());
		});
		partyEls = [];
		meEl = add(mapEl, 'pg-me');
		meEl.innerHTML = ME;
	}

	// the two lists, fetched once; the window redraws when they are here
	function loadLists() {
		if ((npcs && crops) || loading) return;
		loading = true;
		var get = function (name) {
			return fetch('data/guide/' + name + '?v=' + encodeURIComponent(window.PT_BUILD || ''))
				.then(function (r) { if (!r.ok) throw new Error(name + ': HTTP ' + r.status); return r.json(); });
		};
		Promise.all([get('npc.json'), get('crop.json')])
			.then(function (j) { npcs = j[0]; crops = j[1]; loading = false; fit(); markers(); })
			.catch(function (e) { loading = false; console.warn('[web] guide: ' + e.message); });
	}

	window.ptGuide = {
		// open the window on an area: path of its map picture and the game area it covers
		map: function (path, l, t, r, b) {
			if (!box && !build()) return;
			map = { key: keyOf(path), l: l, t: t, r: r, b: b, exits: [] };
			result = 1;
			last = performance.now();
			box.style.display = 'flex';
			if (!areaEl) { areaEl = document.createElement('div'); areaEl.className = 'pg-area'; }
			areaEl.textContent = '';
			areaEl.appendChild(document.createElement('b')).textContent = areaName(map.key);
			areaEl.appendChild(document.createElement('span')).textContent = 'Você está aqui';
			loadLists();
			fit();
			markers();
		},
		exit: function (x, z, path, warp) {
			if (!map) return;
			map.exits.push({ x: x, z: z, to: keyOf(path), warp: warp });
		},
		member: function (x, z) { party.push([x, z]); },
		// every game frame while open. Returns 1 open, 0 closed, 2 wants the world map
		frame: function (x, z, angle) {
			last = performance.now();
			var members = party;
			party = [];
			if (result !== 1 || !map || !meEl) return result;
			// exits arrive after map(): draw them once they are all in
			if (map.exits.length && !map.drawn) { map.drawn = true; markers(); }
			place(meEl, at(x, z));
			meEl.style.transform = 'rotate(' + angle * 360 / 4096 + 'deg)';
			var show = opt.party ? members : [];
			while (partyEls.length < show.length) partyEls.push(add(mapEl, 'pg-pt'));
			partyEls.forEach(function (el, i) {
				el.style.display = i < show.length ? '' : 'none';
				if (i < show.length) place(el, at(show[i][0], show[i][1]));
			});
			return result;
		},
		close: function () { result = 0; hide(); }
	};
})();
