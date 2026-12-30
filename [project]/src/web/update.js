// update.js - opens straight on the login screen and shows, once per version,
// what changed when the player enters the world. Loaded by shell.html before
// game.js, so the game prints through the Module.print wrapped here.
(function () {
	var VERSION = '1.0.1';
	var NOTES = [
		['Monstros', [
			'Atacam com animação e som, de frente para o alvo; o dano sai na hora do golpe',
			'Reagem ao apanhar, caem ao morrer e voltam após 30 s (chefes no amanhecer)',
			'Têm ataque, defesa, absorção e resistências do jogo original'
		]],
		['Combate', [
			'Golpe usa o dano mínimo a máximo da arma, com crítico',
			'Skills de ataque das 11 classes com o dano original, inclusive em área',
			'Energy Shield reduz o dano recebido',
			'EXP menor quando a diferença de nível passa de 10; alcance do grupo corrigido'
		]],
		['Itens', [
			'Itens e poções caem no chão; dá para jogar itens fora',
			'Distribuidor de itens entrega prêmios, um após o outro'
		]],
		['Correções', [
			'Janela de skills não derruba mais a conexão',
			'NPCs abrem no primeiro clique'
		]]
	];
	var SEEN = 'ptUpdateSeen';
	var canvas = Module.canvas;

	// any key ends the intro movie (HoOpening::FastFade); Shift types nothing
	var presses = 0, timer = 0, touched = false;
	function key(type) {
		canvas.dispatchEvent(new KeyboardEvent(type, { key: 'Shift', code: 'ShiftLeft', keyCode: 16, which: 16, bubbles: true }));
	}
	function press() {
		if (touched || ++presses > 20) return clearInterval(timer);
		key('keydown');
		setTimeout(function () { key('keyup'); }, 100);
	}
	['keydown', 'mousedown'].forEach(function (type) {
		addEventListener(type, function (e) { if (e.isTrusted) touched = true; }, true);
	});

	function seen() {
		try { return localStorage.getItem(SEEN) == VERSION; } catch (e) { return false; }
	}
	function el(tag, text, style) {
		var node = document.createElement(tag);
		if (text) node.textContent = text;
		if (style) node.style.cssText = style;
		return node;
	}
	var box = null;
	function show() {
		if (box) return;
		box = el('div', '', 'position:fixed;inset:0;z-index:1000;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.6)');
		box.setAttribute('role', 'dialog');
		box.setAttribute('aria-label', 'Update ' + VERSION);
		var panel = el('div', '', 'max-width:min(520px,92vw);max-height:80vh;overflow:auto;background:#15151c;color:#d8d4c8;border:1px solid #5a5566;border-radius:6px;padding:16px 20px');
		panel.appendChild(el('h2', 'Update ' + VERSION, 'margin:0 0 8px'));
		NOTES.forEach(function (group) {
			panel.appendChild(el('h3', group[0], 'margin:10px 0 4px;font-size:13px'));
			var list = el('ul', '', 'margin:0;padding-left:18px');
			group[1].forEach(function (line) { list.appendChild(el('li', line)); });
			panel.appendChild(list);
		});
		var ok = el('button', 'OK', 'margin-top:14px;padding:4px 24px;cursor:pointer');
		ok.addEventListener('click', function () {
			box.remove();
			box = null;
			try { localStorage.setItem(SEEN, VERSION); } catch (e) { }
			canvas.focus();
		});
		panel.appendChild(ok);
		box.appendChild(panel);
		['mousedown', 'mouseup', 'click', 'keydown', 'keyup', 'wheel'].forEach(function (type) {
			box.addEventListener(type, function (e) { e.stopPropagation(); });
		});
		document.body.appendChild(box);
		ok.focus();
	}

	var bar = document.getElementById('bar');
	if (bar) {
		var button = el('button', 'Update ' + VERSION);
		button.addEventListener('click', show);
		bar.insertBefore(button, document.getElementById('saveInfo'));
	}

	var print = Module.print, started = false, inWorld = false;
	Module.print = function (line) {
		print(line);
		line = String(line);
		if (!started && /^\[(sky|ptgfx)\]/.test(line)) {
			started = true;
			timer = setInterval(press, 500);
		}
		// HoSky_WebDiag only prints a field number once the character is in the world
		if (!inWorld && /^\[sky\] field \d/.test(line)) {
			inWorld = true;
			if (!seen()) show();
		}
	};
})();
