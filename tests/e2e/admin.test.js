'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const { test } = require('node:test');
const { spawn } = require('node:child_process');

const {
  makeTempWorkspace,
  prepareSite,
} = require('./lib');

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

async function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function waitForHttp(url, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let lastError;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return;
      lastError = new Error(`HTTP ${response.status}`);
    } catch (error) {
      lastError = error;
    }
    await delay(200);
  }
  throw new Error(`timeout waiting for ${url}: ${lastError?.message || lastError}`);
}

async function stopChild(child) {
  if (!child || child.exitCode !== null) return;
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

test('admin panel: Commands panel, spawn lists and clipboard export', { timeout: 120000 }, async (t) => {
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
  const tmp = makeTempWorkspace('pt-admin-e2e-');
  const siteDir = path.join(tmp, 'site');
  fs.mkdirSync(siteDir, { recursive: true });
  prepareSite({ repoRoot: REPO_ROOT, siteDir });

  const sitePort = await freePort();
  const site = spawn(
    process.env.PYTHON || 'python3',
    [
      path.join(REPO_ROOT, '[project]', 'src', 'web', 'serve.py'),
      String(sitePort),
      siteDir,
    ],
    { cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }
  );
  let siteLog = '';
  site.stdout.on('data', (chunk) => { siteLog += chunk; });
  site.stderr.on('data', (chunk) => { siteLog += chunk; });

  let browser = null;
  try {
    const baseUrl = `http://127.0.0.1:${sitePort}/`;
    await waitForHttp(`${baseUrl}version.txt`);

    browser = await playwright.chromium.launch({
      executablePath,
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });
    const context = await browser.newContext({
      viewport: { width: 1100, height: 850 },
      permissions: ['clipboard-read', 'clipboard-write'],
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(String(error)));
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });

    // The admin bar with the Commands button is added by admin.js on load.
    const commandsButton = page.locator('#btnHelp');
    await commandsButton.waitFor({ state: 'visible', timeout: 15000 });
    assert.equal(await commandsButton.textContent(), 'Commands');

    await commandsButton.click();
    const panel = page.locator('.pt-help');
    await panel.waitFor({ state: 'visible', timeout: 5000 });

    // ---- Monster spawn panel ---------------------------------------------
    await page.locator('#ptSpawnName').fill('Lord Hopy');
    await page.locator('#ptSpawnCount').fill('2');
    await page.locator('#ptSpawnX').fill('123');
    await page.locator('#ptSpawnY').fill('456');
    await page.locator('#ptSpawnZ').fill('78');
    await page.locator('#ptSpawnBtn').click();
    const monsterRows = page.locator('#ptSpawnTable tbody tr');
    await monsterRows.first().waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await monsterRows.count(), 1);
    const monsterRowText = (await monsterRows.first().textContent()) || '';
    assert.ok(monsterRowText.includes('Lord Hopy'));
    assert.ok(monsterRowText.includes('123'));
    assert.ok(monsterRowText.includes('456'));
    assert.ok(monsterRowText.includes('78'));

    // Add a second monster so Send All has two commands to export.
    await page.locator('#ptSpawnName').fill('Goblin');
    await page.locator('#ptSpawnCount').fill('3');
    await page.locator('#ptSpawnX').fill('10');
    await page.locator('#ptSpawnY').fill('20');
    await page.locator('#ptSpawnZ').fill('30');
    await page.locator('#ptSpawnBtn').click();
    assert.equal(await page.locator('#ptSpawnTable tbody tr').count(), 2);

    const spawnXss = '<img src=x onerror="window.__ptSpawnXss=1">';
    await page.locator('#ptSpawnName').fill(spawnXss);
    await page.locator('#ptSpawnCount').fill('1');
    await page.locator('#ptSpawnBtn').click();
    assert.equal(await page.locator('#ptSpawnTable tbody tr').count(), 3);
    assert.equal(await page.locator('#ptSpawnTable img').count(), 0);
    assert.ok(((await page.locator('#ptSpawnTable tbody tr').last().textContent()) || '').includes(spawnXss));
    assert.equal(await page.evaluate(() => window.__ptSpawnXss ?? 0), 0);
    await page.locator('#ptSpawnTable tbody tr').last().locator('button.action').click();
    assert.equal(await page.locator('#ptSpawnTable tbody tr').count(), 2);

    await page.locator('#ptSpawnSend').click();
    const monsterClipboard = await page.evaluate(() => navigator.clipboard.readText());
    assert.equal(
      monsterClipboard,
      '/monster "Lord Hopy" 2 123 456 78\n/monster "Goblin" 3 10 20 30'
    );
    assert.equal(await page.locator('#ptSpawnTable tbody tr').count(), 0);

    // ---- NPC spawn panel --------------------------------------------------
    const npcXss = '<svg onload="window.__ptNpcXss=1">';
    await page.locator('#ptNpcName').fill(npcXss);
    await page.locator('#ptNpcCount').fill('1');
    await page.locator('#ptNpcBtn').click();
    assert.equal(await page.locator('#ptNpcTable tbody tr').count(), 1);
    assert.equal(await page.locator('#ptNpcTable svg').count(), 0);
    assert.ok(((await page.locator('#ptNpcTable tbody tr').first().textContent()) || '').includes(npcXss));
    assert.equal(await page.evaluate(() => window.__ptNpcXss ?? 0), 0);
    await page.locator('#ptNpcTable tbody tr').first().locator('button.action').click();
    assert.equal(await page.locator('#ptNpcTable tbody tr').count(), 0);

    await page.locator('#ptNpcName').fill('Buma');
    await page.locator('#ptNpcCount').fill('1');
    await page.locator('#ptNpcX').fill('50');
    await page.locator('#ptNpcY').fill('60');
    await page.locator('#ptNpcZ').fill('70');
    await page.locator('#ptNpcBtn').click();
    assert.equal(await page.locator('#ptNpcTable tbody tr').count(), 1);
    await page.locator('#ptNpcSend').click();
    const npcClipboard = await page.evaluate(() => navigator.clipboard.readText());
    assert.equal(npcClipboard, '/npc_spawn "Buma" 1 50 60 70');
    assert.equal(await page.locator('#ptNpcTable tbody tr').count(), 0);

    assert.deepEqual(errors, []);
  } finally {
    if (browser) await browser.close();
    await stopChild(site);
    fs.rmSync(tmp, { recursive: true, force: true });
    if (siteLog.trim() && process.env.DEBUG) console.log(siteLog);
  }
});
