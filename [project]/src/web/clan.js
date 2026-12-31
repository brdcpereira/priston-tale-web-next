// clan.js - the clan window: an overlay on the page with every member of your clan, their rank,
// level, class and whether they are on, and what your rank lets you do (ranks, remove, clan mark,
// leave / disband). Loaded by the page (web\shell.html); copied next to it by web\make_site.py.
// Notes: clan.md at the site root.
//
// Open it with Alt+C, the Clan button under the game, or "/clan" in the game's chat.
//
// How it talks to the game: a request goes into Module.ptClanUiReq ("list", "rank <hex> <0-2>",
// "kick <hex>", "leave", "disband"; names as hex of their cp949 bytes); the game sends it to
// server.exe on its next frame (ClanInGame.cpp ClanWeb_Pump), and the server's answer (JSON in
// cp949) comes back through Module.ptClanUi(bytes). A new clan mark goes the same way as the
// clan menu's: Module.ptClanMark = the 32x32 24-bit BMP.
(function () {
	if (!window.Module) return;

	var JOBS = ['', 'Lutador', 'Mecânico', 'Arqueira', 'Pike', 'Atalanta', 'Cavaleiro', 'Mago',
		'Sacerdotisa', 'Assassina', 'Xamã', 'Artista Marcial'];		// as the game writes them (Brazil\b_JobCode.h)
	var RANKS = ['Membro', 'Vice-líder', 'Líder'];
	var data = null;			// the last answer from the server
	var sortKey = 'r', sortDir = -1;
	var armed = null;			// the action waiting for its second click ("Confirma?")
	var refreshTimer = 0;
	var decoder = null;
	try { decoder = new TextDecoder('euc-kr'); } catch (e) { decoder = new TextDecoder(); }

	// ---- look ----
	var css = document.createElement('style');
	css.textContent =
		'.pt-clan{position:fixed;top:12px;right:12px;bottom:12px;width:min(470px,calc(100vw - 24px));z-index:60;display:flex;flex-direction:column;' +
		'background:rgba(16,15,21,.96);border:1px solid #3a3426;border-radius:8px;color:#d8d4c8;font:13.5px/1.5 system-ui,sans-serif;box-shadow:0 8px 32px rgba(0,0,0,.6)}' +
		'.pt-clan[hidden]{display:none}' +
		'.pt-clan-head{display:flex;gap:12px;align-items:flex-start;padding:14px 16px 10px;border-bottom:1px solid #2a2832}' +
		'.pt-clan-mark{width:64px;height:64px;flex:none;image-rendering:pixelated;border:1px solid #4a4232;border-radius:4px;background:#000;cursor:default}' +
		'.pt-clan-mark.can{cursor:pointer}.pt-clan-mark.can:hover{border-color:#c9a45a}' +
		'.pt-clan-title{flex:1;min-width:0}' +
		'.pt-clan-title h2{font:600 19px/1.25 Georgia,"Times New Roman",serif;color:#e8cf8e;margin:0;word-break:break-all}' +
		'.pt-clan-title p{margin:2px 0 0;color:#a8a294;font-size:12.5px}' +
		'.pt-clan-close{flex:none}' +
		'.pt-clan button{background:#22212a;color:#d8d4c8;border:1px solid #34323c;border-radius:4px;padding:3px 9px;font:inherit;font-size:12.5px;cursor:pointer;white-space:nowrap}' +
		'.pt-clan button:hover{border-color:#6a6476}' +
		'.pt-clan button.warn{border-color:#6e3b30;color:#f0b8a8}.pt-clan button.warn:hover{border-color:#b05a48}' +
		'.pt-clan button.sure{background:#5a2a20;border-color:#b05a48;color:#fff}' +
		'.pt-clan-bar{display:flex;flex-wrap:wrap;gap:6px;padding:8px 16px;border-bottom:1px solid #2a2832;align-items:center}' +
		'.pt-clan-bar .grow{flex:1}' +
		'.pt-clan-msg{padding:6px 16px;color:#e8cf8e;font-size:12.5px;border-bottom:1px solid #2a2832}' +
		'.pt-clan-msg:empty{display:none}' +
		'.pt-clan-warn{padding:7px 16px;background:#3a2418;color:#f3c9a0;font-size:12.5px;border-bottom:1px solid #5a3626}' +
		'.pt-clan-stats{display:flex;gap:14px;padding:8px 16px;font-size:12.5px;color:#a8a294;border-bottom:1px solid #2a2832;flex-wrap:wrap}' +
		'.pt-clan-stats b{color:#e4dfd2;font-weight:600}' +
		'.pt-clan-list{flex:1;overflow:auto}' +
		'.pt-clan table{border-collapse:collapse;width:100%}' +
		'.pt-clan th{position:sticky;top:0;background:#1b1a22;color:#a8a294;font-weight:600;font-size:12px;text-align:left;padding:6px 8px;cursor:pointer;user-select:none;border-bottom:1px solid #2a2832}' +
		'.pt-clan th:hover{color:#e8cf8e}' +
		'.pt-clan td{padding:5px 8px;border-bottom:1px solid #22212a;vertical-align:middle}' +
		'.pt-clan tr.me td{background:#1f1d17}' +
		'.pt-clan .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#45434e;margin-right:6px}' +
		'.pt-clan .dot.on{background:#5fcf6a;box-shadow:0 0 4px #5fcf6a}' +
		'.pt-clan .rank2{color:#e8cf8e}.pt-clan .rank1{color:#9fc4e8}.pt-clan .rank0{color:#c8c4b8}' +
		'.pt-clan .acts{display:flex;gap:4px;flex-wrap:wrap;justify-content:flex-end}' +
		'.pt-clan .acts button{padding:1px 6px;font-size:11.5px}' +
		'.pt-clan .num{text-align:right;font-variant-numeric:tabular-nums}' +
		'.pt-clan-empty{padding:18px 16px;color:#a8a294}' +
		'.pt-clan-empty b{color:#e8cf8e}' +
		'.pt-clan-foot{padding:6px 16px;font-size:11.5px;color:#7a7568;border-top:1px solid #2a2832}';
	document.head.appendChild(css);

	var panel = document.createElement('div');
	panel.className = 'pt-clan';
	panel.hidden = true;
	panel.setAttribute('role', 'dialog');
	panel.setAttribute('aria-label', 'Clã');
	(document.querySelector('.pt-stage') || document.body).appendChild(panel);		// the part of the page fullscreen shows

	// ---- talking to the game ----
	function ask(cmd) { Module.ptClanUiReq = cmd; }

	Module.ptClanUi = function (bytes) {
		var json;
		try { json = JSON.parse(decoder.decode(bytes)); } catch (e) { return; }
		data = json;
		if (json.open) show(false);
		if (!panel.hidden) render();
	};
	if (Module.ptClanUiPending) { var p = Module.ptClanUiPending; delete Module.ptClanUiPending; Module.ptClanUi(p); }

	function show(request) {
		panel.hidden = false;
		if (request) ask('list');
		clearInterval(refreshTimer);
		refreshTimer = setInterval(function () { if (!panel.hidden) ask('list'); }, 15000);
		render();
	}
	function hide() { panel.hidden = true; armed = null; clearInterval(refreshTimer); }
	function toggle() { if (panel.hidden) show(true); else hide(); }
	Module.ptClanToggle = toggle;

	window.addEventListener('keydown', function (e) {
		var t = e.target && e.target.tagName;
		if (t == 'INPUT' || t == 'TEXTAREA') return;
		if (e.altKey && !e.ctrlKey && !e.metaKey && (e.key == 'c' || e.key == 'C')) {
			e.preventDefault(); e.stopImmediatePropagation();
			toggle();
		}
		else if (e.key == 'Escape' && !panel.hidden) { e.preventDefault(); e.stopImmediatePropagation(); hide(); }
	}, true);

	// ---- clan mark: a picture -> 32x32 24-bit BMP (the game's clan mark format) ----
	Module.ptClanPickMark = function () {
		var input = document.createElement('input');
		input.type = 'file';
		input.accept = 'image/png,image/jpeg,image/bmp,image/gif,image/webp,.bmp,.png,.jpg,.jpeg,.gif,.webp';
		input.style.display = 'none';
		document.body.appendChild(input);
		input.addEventListener('change', function () {
			var f = input.files && input.files[0];
			document.body.removeChild(input);
			if (!f) return;
			if (f.size > 20 * 1024 * 1024) { say('Essa imagem é grande demais (máximo de 20 MB).'); return; }
			var url = URL.createObjectURL(f);
			var img = new Image();
			img.onload = function () {
				var S = 32, c = document.createElement('canvas');
				c.width = S; c.height = S;
				var g = c.getContext('2d');
				g.fillStyle = '#000'; g.fillRect(0, 0, S, S);
				g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
				var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
				var k = Math.min(S / w, S / h);
				var dw = Math.max(1, Math.round(w * k)), dh = Math.max(1, Math.round(h * k));
				var src = img, sw = w, sh = h;
				while (sw / 2 >= dw * 2 && sh / 2 >= dh * 2) {		// shrink in halves: one big step looks grainy
					var t = document.createElement('canvas');
					t.width = Math.round(sw / 2); t.height = Math.round(sh / 2);
					var tg = t.getContext('2d');
					tg.imageSmoothingEnabled = true; tg.imageSmoothingQuality = 'high';
					tg.drawImage(src, 0, 0, sw, sh, 0, 0, t.width, t.height);
					src = t; sw = t.width; sh = t.height;
				}
				g.drawImage(src, 0, 0, sw, sh, Math.floor((S - dw) / 2), Math.floor((S - dh) / 2), dw, dh);
				URL.revokeObjectURL(url);
				var px = g.getImageData(0, 0, S, S).data, size = 54 + S * S * 3;
				var b = new Uint8Array(size), dv = new DataView(b.buffer);
				b[0] = 66; b[1] = 77;
				dv.setUint32(2, size, true); dv.setUint32(10, 54, true); dv.setUint32(14, 40, true);
				dv.setInt32(18, S, true); dv.setInt32(22, S, true);
				dv.setUint16(26, 1, true); dv.setUint16(28, 24, true);
				dv.setUint32(34, S * S * 3, true); dv.setInt32(38, 2835, true); dv.setInt32(42, 2835, true);
				var o = 54;
				for (var y = S - 1; y >= 0; y--) for (var x = 0; x < S; x++) {
					var i = (y * S + x) * 4, a = px[i + 3] / 255;
					b[o++] = Math.round(px[i + 2] * a); b[o++] = Math.round(px[i + 1] * a); b[o++] = Math.round(px[i] * a);
				}
				Module.ptClanMark = b;
				say('Enviando o novo emblema do clã...');
				setTimeout(function () { if (!panel.hidden) ask('list'); }, 2500);
			};
			img.onerror = function () { URL.revokeObjectURL(url); say('Não foi possível ler esse arquivo como imagem. Use BMP, JPG ou PNG.'); };
			img.src = url;
		});
		input.click();
	};

	// ---- drawing the window ----
	function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
	function say(text) { var m = panel.querySelector('.pt-clan-msg'); if (m) m.textContent = text; }
	function plural(n, one, many) { return n + ' ' + (n == 1 ? one : many); }
	function timeLeft(sec) {
		var d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
		return d > 0 ? plural(d, 'dia', 'dias') + ' e ' + plural(h, 'hora', 'horas') : h > 0 ? plural(h, 'hora', 'horas') + ' e ' + plural(m, 'minuto', 'minutos') : plural(m, 'minuto', 'minutos');
	}

	// what my rank may do to member m (same rules as the server's)
	function actionsFor(m) {
		var me = data.me, c = data.clan, R = data.rules, out = [];
		if (!me || m.n == me.name || m.f) return out;
		var iFounder = !!me.founder, iOwner = me.rank == 2;
		if (iOwner) {
			var canTouch = m.r != 2 || iFounder;		// another owner: only the founder
			if (canTouch) {
				if (m.r != 2 && c.owners < R.maxOwners) out.push(['rank', 'Tornar líder', 2]);
				if (m.r != 1 && c.vices < R.maxVices) out.push(['rank', 'Tornar vice', 1]);
				if (m.r != 0) out.push(['rank', 'Tornar membro', 0]);
				out.push(['kick', 'Expulsar']);
			}
		}
		else if (me.rank == 1 && m.r == 0) out.push(['kick', 'Expulsar']);
		return out;
	}

	function sorted(list) {
		var k = sortKey, d = sortDir;
		return list.slice().sort(function (a, b) {
			var x = k == 'n' ? a.n.toLowerCase() : k == 'j' ? JOBS[a.j] || '' : a[k];
			var y = k == 'n' ? b.n.toLowerCase() : k == 'j' ? JOBS[b.j] || '' : b[k];
			if (k == 'r' && a.r == b.r) { x = a.f; y = b.f; }
			return x < y ? -d : x > y ? d : (b.on - a.on) || (a.n < b.n ? -1 : 1);
		});
	}

	function render() {
		if (!data) {
			panel.innerHTML = '<div class="pt-clan-head"><div class="pt-clan-title"><h2>Clã</h2><p>Consultando o servidor...</p></div>' +
				'<button type="button" class="pt-clan-close" data-a="close">Fechar</button></div>';
			return;
		}
		var R = data.rules, c = data.clan, me = data.me, h = '';
		if (!c) {
			h += '<div class="pt-clan-head"><div class="pt-clan-title"><h2>Sem clã</h2><p>Você não está em um clã.</p></div>' +
				'<button type="button" class="pt-clan-close" data-a="close">Fechar</button></div>' +
				'<div class="pt-clan-msg">' + esc(data.msg) + '</div>' +
				'<div class="pt-clan-empty">Fale com o <b>Mestre de Clã</b> para criar um clã: nível <b>' + R.makeLevel + '</b> ou maior e <b>' +
				Number(R.makeMoney).toLocaleString('pt-BR') + '</b> de gold.<br>' +
				(R.min > 1 ? 'O clã precisa ter <b>' + R.min + '</b> membros em <b>' + R.days + '</b> dias, ou será desfeito.<br>' : '') +
				'Ou peça um convite ao líder ou vice-líder de um clã.</div>';
			panel.innerHTML = h;
			return;
		}
		var canMark = me.rank == 2 || (me.rank == 1 && R.markVice);
		h += '<div class="pt-clan-head">' +
			(c.markB64 ? '<img class="pt-clan-mark' + (canMark ? ' can' : '') + '" alt="Emblema do clã" src="data:image/bmp;base64,' + c.markB64 + '"' +
				(canMark ? ' data-a="mark" title="Trocar o emblema do clã"' : '') + '>' : '<div class="pt-clan-mark"></div>') +
			'<div class="pt-clan-title"><h2>' + esc(c.name) + '</h2>' +
			(c.note && c.note != c.name ? '<p>' + esc(c.note) + '</p>' : '') +
			'<p>Fundado por ' + esc(c.founder) + ' em ' + esc(c.regi) + '. Seu cargo: ' + (me.founder ? 'fundador' : (RANKS[me.rank] || RANKS[0]).toLowerCase()) + '.</p></div>' +
			'<button type="button" class="pt-clan-close" data-a="close">Fechar</button></div>';
		if (c.left >= 0)
			h += '<div class="pt-clan-warn">O clã precisa de <b>' + R.min + '</b> membros para continuar (tem ' + c.count + '). Tempo para recrutar: ' +
				timeLeft(c.left) + '. Depois disso, será desfeito.</div>';
		var online = 0;
		for (var i = 0; i < data.members.length; i++) online += data.members[i].on;
		h += '<div class="pt-clan-stats"><span><b>' + c.count + '</b>' + (R.maxMembers > 0 ? ' / ' + R.maxMembers : '') + ' membros</span>' +
			'<span><b>' + online + '</b> online</span>' +
			'<span><b>' + c.owners + '</b> / ' + R.maxOwners + ' líderes</span>' +
			'<span><b>' + c.vices + '</b> / ' + R.maxVices + ' vice-líderes</span></div>';
		h += '<div class="pt-clan-bar">' +
			(canMark ? '<button type="button" data-a="mark">Trocar emblema</button>' : '') +
			'<button type="button" data-a="refresh">Atualizar</button><span class="grow"></span>' +
			(me.founder ? '<button type="button" class="warn" data-a="disband">Desfazer clã</button>'
				: '<button type="button" class="warn" data-a="leave">Sair do clã</button>') + '</div>';
		h += '<div class="pt-clan-msg">' + esc(data.msg) + '</div>';
		function th(k, label, cls) { return '<th data-sort="' + k + '"' + (cls ? ' class="' + cls + '"' : '') + '>' + label + (sortKey == k ? (sortDir > 0 ? ' &#9650;' : ' &#9660;') : '') + '</th>'; }
		h += '<div class="pt-clan-list"><table><thead><tr>' + th('n', 'Nome') + th('r', 'Cargo') + th('lv', 'Nível', 'num') + th('j', 'Classe') +
			'<th></th></tr></thead><tbody>';
		var list = sorted(data.members);
		for (var j = 0; j < list.length; j++) {
			var m = list[j], acts = actionsFor(m);
			h += '<tr' + (m.n == me.name ? ' class="me"' : '') + '><td><span class="dot' + (m.on ? ' on' : '') + '" title="' + (m.on ? 'Online' : 'Offline') + '"></span>' + esc(m.n) + '</td>' +
				'<td class="rank' + m.r + '">' + (m.f ? 'Fundador' : RANKS[m.r]) + '</td>' +
				'<td class="num">' + (m.lv || '') + '</td><td>' + esc(JOBS[m.j] || '') + '</td><td><div class="acts">';
			for (var a = 0; a < acts.length; a++) {
				var key = acts[a][0] + ':' + m.h + ':' + (acts[a][2] == null ? '' : acts[a][2]);
				var risky = acts[a][0] == 'kick';
				h += '<button type="button" class="' + (risky ? 'warn' : '') + (armed == key ? ' sure' : '') + '" data-a="' + acts[a][0] + '" data-h="' + m.h + '"' +
					(acts[a][2] != null ? ' data-r="' + acts[a][2] + '"' : '') + '>' + (armed == key ? 'Confirma?' : acts[a][1]) + '</button>';
			}
			h += '</div></td></tr>';
		}
		h += '</tbody></table></div>' +
			'<div class="pt-clan-foot">Alt+C ou /clan abre esta janela. Líderes e vice-líderes convidam jogadores dentro do jogo, como antes. Atualiza a cada 15 segundos.</div>';
		panel.innerHTML = h;
		if (armed == 'leave' || armed == 'disband') {
			var b = panel.querySelector('[data-a="' + armed + '"]');
			if (b) { b.classList.add('sure'); b.textContent = armed == 'disband' ? 'Desfazer mesmo?' : 'Sair mesmo?'; }
		}
	}

	panel.addEventListener('click', function (e) {
		var t = e.target.closest('[data-a],[data-sort]');
		if (!t) return;
		var s = t.getAttribute('data-sort');
		if (s) { if (sortKey == s) sortDir = -sortDir; else { sortKey = s; sortDir = s == 'n' || s == 'j' ? 1 : -1; } render(); return; }
		var a = t.getAttribute('data-a'), h = t.getAttribute('data-h'), r = t.getAttribute('data-r');
		if (a == 'close') { hide(); return; }
		if (a == 'refresh') { ask('list'); say('Consultando o servidor...'); return; }
		if (a == 'mark') { Module.ptClanPickMark(); return; }
		// actions that change the clan: kick / leave / disband need a second click
		var key = a == 'rank' || a == 'kick' ? a + ':' + h + ':' + (r == null ? '' : r) : a;
		var risky = a == 'kick' || a == 'leave' || a == 'disband';
		if (risky && armed != key) { armed = key; render(); setTimeout(function () { if (armed == key) { armed = null; render(); } }, 4000); return; }
		armed = null;
		if (a == 'rank') ask('rank ' + h + ' ' + r);
		else if (a == 'kick') ask('kick ' + h);
		else if (a == 'leave') ask('leave');
		else if (a == 'disband') ask('disband');
		say('Consultando o servidor...');
	});
})();
