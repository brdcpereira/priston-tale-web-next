'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { test } = require('node:test');

const REPO_ROOT = path.resolve(__dirname, '..', '..');
const CLIENT_DIR = path.join(REPO_ROOT, 'api-client');

function loadPlaywright() {
  const candidates = [
    process.env.PLAYWRIGHT_MODULE,
    'playwright',
    path.resolve(REPO_ROOT, '..', 'node_modules', 'playwright'),
  ].filter(Boolean);
  for (const candidate of candidates) {
    try {
      return require(candidate);
    } catch (error) {
      if (error.code !== 'MODULE_NOT_FOUND') throw error;
    }
  }
  return null;
}

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    '/opt/google/chrome/chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  return candidates.find((candidate) => fs.existsSync(candidate));
}

function serveClient() {
  const assets = {
    '/': ['index.html', 'text/html; charset=utf-8'],
    '/index.html': ['index.html', 'text/html; charset=utf-8'],
    '/styles.css': ['styles.css', 'text/css; charset=utf-8'],
    '/app.js': ['app.js', 'application/javascript; charset=utf-8'],
  };
  return new Promise((resolve, reject) => {
    const server = http.createServer((request, response) => {
      const pathname = new URL(request.url, 'http://127.0.0.1').pathname;
      const entry = assets[pathname];
      if (!entry) {
        response.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
        response.end('not found');
        return;
      }
      fs.readFile(path.join(CLIENT_DIR, entry[0]), (error, body) => {
        if (error) {
          response.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
          response.end('error');
          return;
        }
        response.writeHead(200, {
          'Content-Type': entry[1],
          'Cache-Control': 'no-store',
        });
        response.end(body);
      });
    });
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({
        server,
        baseUrl: `http://127.0.0.1:${port}/`,
        close: () => new Promise((done) => server.close(done)),
      });
    });
  });
}

test('api client escapes names rendered in target info', { timeout: 120000 }, async (t) => {
  const playwright = loadPlaywright();
  if (!playwright) {
    t.skip('Playwright not available');
    return;
  }
  const executablePath = findChrome();
  if (!executablePath) {
    t.skip('Chrome/Chromium not available');
    return;
  }
  const xssName = '<img src=x onerror="window.__ptClientXss=1">';
  const client = await serveClient();
  let browser = null;
  try {
    browser = await playwright.chromium.launch({
      executablePath,
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(String(error)));
    await page.route('**/api/game/**', (route) => {
      const url = new URL(route.request().url());
      const routePath = url.pathname.slice('/api/game'.length);
      let payload = { ok: true };
      if (routePath === '/status') {
        payload = {
          ok: true,
          port: 10007,
          api_port: 10018,
          players: 0,
          npcs: 1,
          monsters: 0,
          catalog: 0,
          areas: [1],
        };
      } else if (routePath === '/world/maps') {
        payload = {
          ok: true,
          maps: [{
            area: 1,
            name: 'Ricarten',
            live_npcs: 1,
            live_monsters: 0,
            catalog_npcs: 0,
            catalog_monsters: 0,
            center: [0, 0, 0],
          }],
        };
      } else if (routePath === '/world/npcs') {
        payload = {
          ok: true,
          npcs: [{
            serial: 1,
            name: xssName,
            monster: false,
            level: 1,
            position: [0, 0, 0],
            area: 1,
            life: 10,
            life_max: 10,
          }],
          pending_respawns: [],
        };
      } else if (routePath === '/world/catalog') {
        payload = { ok: true, catalog: [] };
      } else if (routePath === '/world/activate') {
        payload = { ok: true, count: 1 };
      } else if (routePath === '/skills') {
        payload = { ok: true, skills: [] };
      } else if (routePath === '/accounts') {
        payload = { ok: true, accounts: [] };
      } else if (routePath === '/preview/players') {
        payload = { ok: true, players: [] };
      } else if (routePath === '/players') {
        payload = { ok: true, players: [] };
      } else if (routePath === '/parties') {
        payload = { ok: true, parties: [], invites: [] };
      } else if (routePath === '/trades') {
        payload = { ok: true, pairs: [], pending: [] };
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json; charset=utf-8',
        body: JSON.stringify(payload),
      });
    });
    await page.goto(client.baseUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForFunction(
      (text) => (document.getElementById('targetInfo')?.textContent || '').includes(text),
      xssName,
      { timeout: 15000 },
    );
    assert.equal(await page.locator('#targetInfo img').count(), 0);
    assert.equal(await page.evaluate(() => window.__ptClientXss ?? 0), 0);
    const html = await page.locator('#targetInfo').innerHTML();
    assert.ok(!html.includes('<img'));
    assert.ok(html.includes('&lt;img'));
    assert.deepEqual(errors, []);
  } finally {
    if (browser) await browser.close();
    await client.close();
  }
});
