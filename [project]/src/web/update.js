// update.js - background downloads once the login screen is up. Loaded by shell.html
// before game.js, so the game prints through the Module.print wrapped here.
(function () {
	// files to have at hand before they are needed (web\sw.js downloads them in the background)
	function prefetch() {
		if (!navigator.serviceWorker || !navigator.serviceWorker.controller) return;
		fetch('prefetch.txt', { cache: 'no-cache' })
			.then(function (r) { return r.ok ? r.text() : ''; })
			.then(function (list) { if (list) return fetch('__pt_prefetch_bg', { method: 'POST', body: list }); })
			.catch(function () {});
	}

	var print = Module.print, asked = false;
	Module.print = function (line) {
		print(line);
		if (!asked && /^\[login\] ready/.test(String(line))) {
			asked = true;
			prefetch();
		}
	};
})();
