// Makes brotli copies (<file>.br) beside every <file>.gz of the site: about 20% smaller
// than gzip. web\serve.py sends them to browsers that accept brotli. A copy carries the
// exact time of its source file, so one made before a file was replaced is never served.
// Run after web\gzip_data.py or a new build; only new or changed files are done.
//
// Usage: node web/brotli_data.js <site folder> <data folder> [list of data files to compress hardest]
// (Python here has no brotli; the node of the emscripten build image does.)
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const [site, data, list] = process.argv.slice(2);
const hard = new Set(list ? fs.readFileSync(list, 'utf8').split('\n').map(s => s.trim().toLowerCase()) : []);
const dataGz = path.join(site, 'data-gz');

function* walk(dir) {
	for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
		const p = path.join(dir, e.name);
		if (e.isDirectory()) yield* walk(p);
		else yield p;
	}
}

// [ .gz copy, source file, compress hardest ]
const jobs = [];
for (const f of fs.readdirSync(site))
	if (f.endsWith('.gz')) jobs.push([path.join(site, f), path.join(site, f.slice(0, -3)), true]);
for (const gz of walk(dataGz)) {
	if (!gz.endsWith('.gz')) continue;
	const rel = path.relative(dataGz, gz).slice(0, -3);
	jobs.push([gz, path.join(data, rel), hard.has(rel.split(path.sep).join('/').toLowerCase())]);
}

let done = 0, before = 0, after = 0;
function one([gz, src, best]) {
	let st;
	try { st = fs.statSync(src); } catch { return Promise.resolve(); }
	const br = gz.slice(0, -3) + '.br';
	try { if (Math.floor(fs.statSync(br).mtimeMs / 1000) == Math.floor(st.mtimeMs / 1000)) return Promise.resolve(); } catch { }
	const raw = fs.readFileSync(src);
	const options = { params: {
		[zlib.constants.BROTLI_PARAM_QUALITY]: best ? 11 : 9,
		[zlib.constants.BROTLI_PARAM_SIZE_HINT]: raw.length,
		[zlib.constants.BROTLI_PARAM_LGWIN]: best ? 24 : 22,		// 16 MB window: the big models
	} };
	return new Promise((ok, fail) => zlib.brotliCompress(raw, options, (err, out) => {
		if (err) return fail(err);
		fs.writeFileSync(br + '.tmp', out);
		fs.utimesSync(br + '.tmp', st.atime, st.mtime);
		fs.renameSync(br + '.tmp', br);
		done++; before += fs.statSync(gz).size; after += out.length;
		ok();
	}));
}

let next = 0;
async function worker() {
	while (next < jobs.length) await one(jobs[next++]);
}
// the files listed or in the site root first
jobs.sort((a, b) => b[2] - a[2]);
Promise.all([worker(), worker()]).then(() =>
	console.log('%d .gz files, %d .br made: gzip %d MB -> brotli %d MB', jobs.length, done, Math.round(before / 1048576), Math.round(after / 1048576)));
