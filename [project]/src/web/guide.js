// guide.js - the "Mapa Guia" window over the game (key M). sinMain.cpp only feeds it: the
// area, its exits and where the player is. The drawing (data/guide/<map>.png, made by
// tools/guide/parchment.py, with the part of the map it kept in data/guide/crop.json) and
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
	var CSS =
		'.pg{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);z-index:20;display:none;flex-direction:column;gap:8px;' +
		'padding:10px 14px 12px;background:linear-gradient(#2b2115,#17110a);border:2px solid #a8864a;border-radius:6px;' +
		'box-shadow:0 0 0 2px #0b0805,0 12px 40px #000c;color:#f0e3c2;font:13px/1.3 Georgia,serif;user-select:none;max-width:98%}' +
		'.pg-title{text-align:center;font-size:18px;letter-spacing:1px;color:#ffe9a8;text-shadow:0 1px 2px #000}' +
		'.pg button{font:inherit;color:#f0e3c2;background:linear-gradient(#4a3a22,#2a2013);border:1px solid #a8864a;border-radius:3px;padding:4px 14px;cursor:pointer}' +
		'.pg button:hover{border-color:#ffe9a8}' +
		'.pg .pg-x{position:absolute;right:8px;top:8px;padding:0 8px;font-size:18px}' +
		'.pg-area{position:absolute;right:8px;top:8px;z-index:3;min-width:150px;padding:6px 14px 7px;background:#0e150fe8;border:1px solid #8c7440}' +
		'.pg-area b{display:block;font-size:17px;color:#ffd96a}.pg-area span{color:#bfe6a8;font-weight:bold}' +
		'.pg-body{display:flex;gap:10px;justify-content:center}' +
		'.pg-map{position:relative;overflow:hidden;background:#d9c493;border:1px solid #6d5630}' +
		'.pg-map img{display:block;width:100%;height:100%}' +
		'.pg-m{position:absolute;box-sizing:border-box;transform:translate(-50%,-50%);width:26px;height:26px;border-radius:50%;' +
		'border:2px solid #3a2710;box-shadow:0 0 0 1px #f7ebc8,0 2px 5px #0008;z-index:1}' +
		'.pg-m svg{display:block;width:100%;height:100%}' +
		'.pg-c{position:absolute;right:-9px;bottom:-7px;min-width:15px;height:15px;border-radius:8px;background:#24170a;color:#fff;' +
		'font:bold 10px/15px system-ui,sans-serif;text-align:center}' +
		'.pg-n,.pg-en{position:absolute;white-space:nowrap;font-weight:bold;color:#fff6dc;pointer-events:none;z-index:2;' +
		'text-shadow:0 0 2px #241604,0 0 2px #241604,0 0 3px #241604,0 1px 4px #241604}' +
		'.pg-n{transform:translate(-50%,14px);font-size:13px}' +
		'.pg-en{font-size:15px}' +
		'.pg-e{position:absolute;width:30px;height:30px;margin:-15px 0 0 -15px;background:linear-gradient(#ffe36a,#d9920a);z-index:1;' +
		'clip-path:polygon(0 18%,100% 50%,0 82%,24% 50%);filter:drop-shadow(0 0 1px #2a1800) drop-shadow(0 0 2px #2a1800)}' +
		'.pg-me{position:absolute;width:20px;height:20px;margin:-10px 0 0 -10px;background:#d61f1f;' +
		'clip-path:polygon(50% 0,92% 100%,50% 76%,8% 100%);filter:drop-shadow(0 0 2px #fff) drop-shadow(0 0 2px #000)}' +
		'.pg-pt{position:absolute;width:9px;height:9px;margin:-5px 0 0 -5px;border-radius:50%;background:#35e05a;border:1px solid #062}' +
		'.pg-legend{width:150px;overflow:auto;border:1px solid #6d5630;background:#0000004d;padding:6px 8px;font-size:12px}' +
		'.pg-legend div{display:flex;align-items:center;gap:7px;margin:3px 0}' +
		'.pg-foot{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.pg-foot label{display:flex;gap:4px;align-items:center;cursor:pointer}' +
		'.pg-foot s{flex:1}';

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
		var m = add(parent, 'pg-m');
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
		add(box, 'pg-title', 'Mapa Guia');
		var x = document.createElement('button');
		x.className = 'pg-x'; x.textContent = '×'; x.setAttribute('aria-label', 'Fechar');
		x.onclick = function () { result = 0; hide(); };
		box.appendChild(x);
		var body = add(box, 'pg-body');
		mapEl = add(body, 'pg-map');
		legendEl = add(body, 'pg-legend');
		Object.keys(TYPES).forEach(function (t) {
			var row = add(legendEl, ''), m = marker(row, t);
			m.style.position = 'static'; m.style.transform = 'none'; m.style.flex = 'none'; m.style.width = m.style.height = '22px';
			row.appendChild(document.createTextNode(TYPES[t][2]));
		});
		[['pg-e', 'Saída'], ['pg-me', 'Você'], ['pg-pt', 'Grupo']].forEach(function (s) {
			var row = add(legendEl, ''), m = add(row, s[0]);
			m.style.position = 'static'; m.style.transform = 'none'; m.style.margin = '0'; m.style.flex = 'none';
			row.appendChild(document.createTextNode(s[1]));
		});
		var foot = add(box, 'pg-foot');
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
			foot.appendChild(label);
		});
		foot.appendChild(document.createElement('s')).style.textDecoration = 'none';
		[['Mapa-múndi', 2], ['Fechar', 0]].forEach(function (b) {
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
		var w = stage.clientWidth - 60 - (opt.legend ? 172 : 0), h = stage.clientHeight - 140;
		var mw = Math.max(200, Math.min(w, h * ratio));
		mapEl.style.width = mw + 'px';
		mapEl.style.height = mw / ratio + 'px';
		legendEl.style.maxHeight = mw / ratio + 'px';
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
			var near = groups.filter(function (o) { return o.type === type && Math.hypot(o.p[0] - p[0], o.p[1] - p[1]) < 6; })[0];
			if (near) near.names.push(n[0]);
			else groups.push({ type: type, p: p, names: [n[0]] });
		});
		var names = [];
		groups.forEach(function (o) {
			var m = marker(mapEl, o.type);
			m.title = o.names.join(', ') + ' - ' + TYPES[o.type][2];
			place(m, o.p);
			if (o.names.length > 1) add(m, 'pg-c', String(o.names.length));
			// shops and services are named; the others show the name when pointed at
			if (opt.names && o.names.length === 1 && ['other', 'event', 'guard'].indexOf(o.type) < 0) {
				var label = add(mapEl, 'pg-n', o.names[0]);
				place(label, o.p);
				names.push([Object.keys(TYPES).indexOf(o.type), label]);
			}
		});
		map.exits.forEach(function (e) {
			var p = at(e.x, e.z).map(function (v) { return Math.max(3, Math.min(97, v)); });
			var arrow = add(mapEl, 'pg-e');
			arrow.style.transform = 'rotate(' + Math.atan2(p[1] - 50, p[0] - 50) + 'rad)';
			place(arrow, p);
			var label = add(mapEl, 'pg-en', (e.warp ? 'Portal: ' : '') + areaName(e.to));
			label.style.top = 'calc(' + p[1] + '% + ' + (p[1] < 15 ? 16 : -54) + 'px)';	// above, clear of the guard at the gate
			if (p[0] > 60) label.style.right = 'calc(' + (100 - p[0]) + '% - 10px)';
			else label.style.left = 'calc(' + p[0] + '% - 10px)';
		});
		mapEl.appendChild(areaEl);
		// a name that would cover another goes above its marker, or is left out (shops come first)
		var taken = [];
		function collides(el) {
			var r = el.getBoundingClientRect();
			return taken.some(function (o) { return r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top; });
		}
		names.sort(function (a, b) { return a[0] - b[0]; }).forEach(function (n) {
			if (collides(n[1])) n[1].style.transform = 'translate(-50%,-32px)';
			if (collides(n[1])) n[1].style.display = 'none';
			else taken.push(n[1].getBoundingClientRect());
		});
		partyEls = [];
		meEl = add(mapEl, 'pg-me');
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
