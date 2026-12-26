'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const test = require('node:test');

const REPO_ROOT = path.resolve(__dirname, '..', '..');

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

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

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function uniquePorts(count) {
  const ports = new Set();
  while (ports.size < count) ports.add(await freePort());
  return [...ports];
}

async function waitFor(check, timeout = 20000, interval = 100) {
  const deadline = Date.now() + timeout;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const result = await check();
      if (result) return result;
    } catch (error) {
      lastError = error;
    }
    await delay(interval);
  }
  throw new Error(`timeout waiting for condition${lastError ? `: ${lastError.message}` : ''}`);
}

async function stopChild(child) {
  if (child.exitCode !== null) return;
  await new Promise((resolve) => {
    let timer = null;
    child.once('exit', () => {
      if (timer) clearTimeout(timer);
      resolve();
    });
    child.kill('SIGTERM');
    timer = setTimeout(() => {
      if (child.exitCode === null) child.kill('SIGKILL');
    }, 15000);
  });
}

test('start.py dashboard starts, controls processes and cleans up', { timeout: 90000 }, async (t) => {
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
  const [monitorPort, sitePort, gamePort, bridgePort, apiPort] = await uniquePorts(5);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'pt-monitor-e2e-'));
  const worldPath = path.join(tmp, 'DataServer', 'world.json');
  fs.mkdirSync(path.dirname(worldPath), { recursive: true });
  fs.writeFileSync(
    path.join(tmp, 'DataServer', 'drop_audit.jsonl'),
    JSON.stringify({ audit_id: 'anticheat-test', source: 'drop', value: 1 }) + '\n'
  );
  fs.writeFileSync(
    worldPath,
    JSON.stringify({
      version: 1,
      npcs: [
        {
          name: 'Integrity Buma',
          model_name: 'char\\monster\\Buma\\buma.ini',
          monster: true,
          spawn_offset: [100, 0, 100],
          life_max: 50,
          respawn_seconds: 3,
        },
      ],
    })
  );
  let output = '';
  const child = spawn(
    process.env.PYTHON || 'python3',
    [
      'start.py',
      '--no-browser',
      '--host',
      '127.0.0.1',
      '--monitor-port',
      String(monitorPort),
      '--site-port',
      String(sitePort),
      '--game-port',
      String(gamePort),
      '--bridge-port',
      String(bridgePort),
      '--api-port',
      String(apiPort),
      '--data-root',
      path.join(tmp, 'DataServer'),
      '--name-list',
      path.join(tmp, 'NameList'),
      '--log-level',
      'WARNING',
    ],
    { cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }
  );
  child.stdout.on('data', (chunk) => {
    output += chunk;
  });
  child.stderr.on('data', (chunk) => {
    output += chunk;
  });
  let browser = null;
  try {
    const base = `http://127.0.0.1:${monitorPort}`;
    await waitFor(async () => (await fetch(`${base}/api/health`)).ok);
    await waitFor(async () => {
      const response = await fetch(`${base}/api/status`);
      return response.ok && (await response.json()).healthy;
    });
    const proxied = await fetch(`${base}/api/game/health`);
    assert.equal(proxied.status, 200);
    assert.equal((await proxied.json()).ok, true);

    browser = await playwright.chromium.launch({
      executablePath,
      headless: true,
      args: ['--no-sandbox'],
    });
    const page = await browser.newPage({ viewport: { width: 1280, height: 950 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('console', (message) => {
      if (message.type() === 'error') errors.push(message.text());
    });
    await page.goto(`${base}/`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => document.querySelectorAll('#processes .process-card').length === 2);
    await page.waitForFunction(() => document.getElementById('overall').textContent === 'Operacional');
    assert.equal(await page.title(), 'PT Monitor');
    assert.equal(
      await page.locator('#open-game').getAttribute('href'),
      `http://127.0.0.1:${sitePort}/`
    );
    assert.equal(await page.locator('#open-api-ui').getAttribute('href'), '/app/');
    assert.equal(await page.locator('#open-api-ui').getAttribute('target'), '_blank');
    assert.equal(await page.locator('#open-api-ui').textContent(), 'Abrir HTML');
    assert.equal(await page.locator('#processes .process-card').count(), 2);

    await page.waitForFunction(() =>
      document.getElementById('world-json').value.includes('Integrity Buma')
    );
    const world = JSON.parse(await page.locator('#world-json').inputValue());
    assert.equal(world.npcs.length, 1);
    world.npcs.push({
      name: 'Integrity Hound',
      model_name: 'char\\monster\\Buma\\buma.ini',
      monster: true,
      spawn_offset: [-100, 0, -100],
      life_max: 30,
      respawn_seconds: 5,
    });
    await page.locator('#world-json').fill(JSON.stringify(world, null, 2));
    await page.locator('#world-save').click();
    await page.waitForFunction(() =>
      document.getElementById('toast').textContent.includes('Mundo salvo')
    );
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForFunction(() =>
      document.getElementById('world-json').value.includes('Integrity Hound')
    );
    const saved = JSON.parse(fs.readFileSync(worldPath, 'utf8'));
    assert.deepEqual(
      saved.npcs.map((npc) => npc.name),
      ['Integrity Buma', 'Integrity Hound']
    );
    await page.waitForFunction(() =>
      document.getElementById('audit-json').textContent.includes('anticheat-test')
    );
    await page.selectOption('#audit-source', 'recovery');
    await page.waitForFunction(() =>
      document.getElementById('audit-json').textContent === 'Nenhum registro.'
    );

    await page.locator('[data-action="stop_all"]').first().click();
    await page.waitForFunction(() => document.getElementById('overall').textContent === 'Parado');
    await page.locator('[data-action="start_all"]').first().click();
    await page.waitForFunction(() => document.getElementById('overall').textContent === 'Operacional');
    await page.waitForFunction(() => document.querySelectorAll('#logs .log-line').length > 0);

    const screenshot = path.join(tmp, 'dashboard.png');
    await page.screenshot({ path: screenshot, fullPage: true });
    assert.ok(fs.statSync(screenshot).size > 1000);
    assert.deepEqual(errors, []);
  } finally {
    if (browser) await browser.close();
    await stopChild(child);
    fs.rmSync(tmp, { recursive: true, force: true });
    if (output.includes('Traceback')) t.diagnostic(output);
  }
});
