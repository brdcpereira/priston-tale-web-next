'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const { spawn } = require('node:child_process');

const {
  encodeLoginPacket,
  encodePositionPacket,
  gamePoint,
  makeTempWorkspace,
  parseCliArgs,
  prepareSite,
} = require('./lib');

const REPO_ROOT = path.resolve(__dirname, '..', '..');
const GAME_PORT = 10007;
const BRIDGE_PORT = 10017;
const ACCOUNT = 'player';
const PASSWORD = 'secret';
const CHARACTER = 'Tester';

function log(message) {
  const stamp = new Date().toISOString().slice(11, 19);
  console.log(`[e2e ${stamp}] ${message}`);
}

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
  throw new Error(
    'Playwright not found. Set NODE_PATH to the node_modules directory containing playwright.'
  );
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

async function isPortFree(port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once('error', () => resolve(false));
    server.listen(port, '127.0.0.1', () => server.close(() => resolve(true)));
  });
}

async function getFreePort() {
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
  let lastError = null;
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

class ProcessHandle {
  constructor(name, child, logPath) {
    this.name = name;
    this.child = child;
    this.logPath = logPath;
    this.text = '';
    this.logStream = fs.createWriteStream(logPath, { flags: 'a' });
    for (const stream of [child.stdout, child.stderr]) {
      stream.on('data', (chunk) => {
        this.text += chunk.toString();
        this.logStream.write(chunk);
      });
    }
  }

  mark() {
    return this.text.length;
  }

  count(pattern) {
    const flags = pattern.flags.includes('g') ? pattern.flags : `${pattern.flags}g`;
    return (this.text.match(new RegExp(pattern.source, flags)) || []).length;
  }

  async waitFor(pattern, { from = 0, timeout = 20000, label = String(pattern) } = {}) {
    const deadline = Date.now() + timeout;
    while (Date.now() < deadline) {
      const match = pattern.exec(this.text.slice(from));
      if (match) return match;
      if (this.child.exitCode !== null) {
        throw new Error(
          `${this.name} exited with code ${this.child.exitCode} while waiting for ${label}`
        );
      }
      await delay(100);
    }
    throw new Error(`timeout waiting for ${label} in ${this.name} log`);
  }

  async stop() {
    if (this.child.exitCode !== null) return;
    this.child.kill('SIGTERM');
    const deadline = Date.now() + 3000;
    while (Date.now() < deadline && this.child.exitCode === null) {
      await delay(100);
    }
    if (this.child.exitCode === null) this.child.kill('SIGKILL');
    this.logStream.end();
  }
}

function spawnLogged(name, command, args, { cwd, env, logPath }) {
  const child = spawn(command, args, {
    cwd,
    env,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  return new ProcessHandle(name, child, logPath);
}

async function clickGame(page, gx, gy) {
  const rect = await page.locator('#canvas').boundingBox();
  if (!rect || rect.width <= 0 || rect.height <= 0) {
    throw new Error('game canvas is not visible');
  }
  const point = gamePoint(rect, gx, gy);
  await page.mouse.move(point.x, point.y);
  await page.mouse.down();
  await delay(150);
  await page.mouse.up();
  await delay(120);
}

async function stageShot(page, options, workspace, name) {
  if (!options.stageScreenshots) return;
  await page.screenshot({ path: path.join(workspace, `stage_${name}.png`) });
  log(`stage screenshot: ${name}`);
}

async function bootClient(page, url, options) {
  log('loading client page');
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 180000 });
  await page.waitForFunction(() => typeof Module !== 'undefined', null, {
    timeout: 120000,
  });
  await page.evaluate(() => {
    Module.ptDebugInput = 1;
  });
  await page.waitForFunction(
    () => {
      const logElement = document.getElementById('log');
      return logElement && logElement.textContent.includes('[sky]');
    },
    null,
    { timeout: 240000 }
  );
  log(`client booted; waiting ${options.bootWaitMs} ms for the login screen`);
  await page.waitForTimeout(options.bootWaitMs);
  const rect = await page.locator('#canvas').boundingBox();
  log(`canvas rect ${Math.round(rect.x)},${Math.round(rect.y)} ${Math.round(rect.width)}x${Math.round(rect.height)}`);
}

async function login(page, serverLog) {
  const mark = serverLog.mark();
  await clickGame(page, 400, 380);
  await page.keyboard.type(ACCOUNT, { delay: 40 });
  await clickGame(page, 400, 430);
  await page.keyboard.type(PASSWORD, { delay: 40 });
  await clickGame(page, 332, 488);
  await serverLog.waitFor(/recv packet code=0x48470085 size=84/, {
    from: mark,
    timeout: 20000,
    label: 'login ID_GETUSERINFO',
  });
  log('login accepted by server');
  await page.waitForTimeout(4500);
  await clickGame(page, 390, 423);
  await page.waitForTimeout(4500);
}

function assertNpcSpawn(serverLog) {
  const requests = serverLog.count(/get player info serial=0x[0-9a-f]+ name=/);
  assert.ok(requests >= 3, `expected at least 3 NPC info requests, got ${requests}`);
  log(`NPC world spawn verified (${requests} info requests)`);
}

async function createCharacter(page, serverLog, options, workspace) {
  log('creating character');
  await clickGame(page, 400, 180);
  await page.waitForTimeout(12000);
  await stageShot(page, options, workspace, 'after_create_character');
  await clickGame(page, 325, 185);
  await page.waitForTimeout(8000);
  await clickGame(page, 325, 185);
  await page.waitForTimeout(12000);
  await stageShot(page, options, workspace, 'after_tempscron');
  await clickGame(page, 318, 430);
  await page.waitForTimeout(1500);
  await stageShot(page, options, workspace, 'after_pikeman');
  await clickGame(page, 321, 576);
  await page.waitForTimeout(1500);
  await stageShot(page, options, workspace, 'after_job_confirm');
  await clickGame(page, 528, 486);
  await page.waitForTimeout(700);
  await clickGame(page, 400, 420);
  await page.waitForTimeout(300);
  await page.keyboard.press('End');
  for (let i = 0; i < 20; i += 1) await page.keyboard.press('Backspace');
  await page.keyboard.type(CHARACTER, { delay: 50 });
  await page.waitForTimeout(500);
  await stageShot(page, options, workspace, 'after_name');
  const createMark = serverLog.mark();
  await clickGame(page, 321, 576);
  await page.waitForTimeout(1500);
  await clickGame(page, 327, 456);
  await serverLog.waitFor(/recv packet code=0x48470088 size=84/, {
    from: createMark,
    timeout: 20000,
    label: 'INSRECORDDATA',
  });
  const getMark = serverLog.mark();
  await serverLog.waitFor(/recv packet code=0x48470082 size=52/, {
    from: getMark,
    timeout: 180000,
    label: 'GETRECORDDATA after creation',
  });
  const worldMark = serverLog.mark();
  await serverLog.waitFor(/send heartbeat size=24 code=0x4847008b/, {
    from: worldMark,
    timeout: 30000,
    label: 'first heartbeat after entering world',
  });
  await serverLog.waitFor(/recv packet code=0x48470081 size=1808/, {
    from: worldMark,
    timeout: 30000,
    label: 'autosave RECORDDATA',
  });
  await serverLog.waitFor(/send reply size=24 code=0x48470084/, {
    from: worldMark,
    timeout: 10000,
    label: 'RECORDRESULT',
  });
  log('character entered world and autosave completed');
}

async function assertFileSize(filePath, expectedSizes) {
  const sizes = Array.isArray(expectedSizes) ? expectedSizes : [expectedSizes];
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    try {
      const stat = fs.statSync(filePath);
      assert.ok(
        sizes.includes(stat.size),
        `${filePath} size ${stat.size}, expected ${sizes.join(' or ')}`
      );
      return;
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    await delay(100);
  }
  throw new Error(`missing persisted file: ${filePath}`);
}

async function assertPersistedFiles(dataDir) {
  await assertFileSize(path.join(dataDir, 'userdata', '215', `${CHARACTER}.dat`), 16384);
  await assertFileSize(
    path.join(dataDir, 'userdata_backup', '215', `${CHARACTER}.dat`),
    [16384, 24576]
  );
  await assertFileSize(path.join(dataDir, 'userinfo', '205', `${ACCOUNT}.dat`), 240);
  await assertFileSize(path.join(dataDir, 'password', `${ACCOUNT}.pw`), 16);
  log('persisted character files verified');
}

async function sendChat(page, serverLog) {
  const mark = serverLog.mark();
  await clickGame(page, 550, 235);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(300);
  await page.keyboard.type('hello heartbeat fix', { delay: 35 });
  await page.keyboard.press('Enter');
  await serverLog.waitFor(/recv packet code=0x48471001 size=\d+/, {
    from: mark,
    timeout: 5000,
    label: 'CHATMESSAGE',
  });
  const match = await serverLog.waitFor(/chat message length=(\d+)/, {
    from: mark,
    timeout: 5000,
    label: 'CHATMESSAGE parsed',
  });
  log(`chat message received by server (length=${match[1]})`);
}

async function openClanPanel(page, serverLog) {
  const mark = serverLog.mark();
  await page.getByRole('button', { name: 'Clan', exact: true }).click();
  await serverLog.waitFor(/clan ui request req_id=\d+ verb=list/, {
    from: mark,
    timeout: 10000,
    label: 'CLAN_UIREQUEST',
  });
  await page.waitForFunction(
    () => {
      const panel = document.querySelector('.pt-clan');
      return (
        panel &&
        !panel.hidden &&
        panel.textContent.includes('No clan') &&
        panel.textContent.includes('You are not in a clan.')
      );
    },
    null,
    { timeout: 10000 }
  );
  assert.ok(serverLog.count(/clan web request req_id=\d+ page=isclanmember\.asp/) >= 1);
  assert.ok(serverLog.count(/send reply size=84 code=0x50320c21/) >= 1);
  await page.keyboard.press('Escape');
  await delay(300);
  log('clan panel verified without timeout');
}

async function sendSyntheticPosition(serverLog, sitePort) {
  const mark = serverLog.mark();
  const url = `ws://127.0.0.1:${sitePort}/ws.ashx?port=${GAME_PORT}`;
  const greeting = await new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    const timer = setTimeout(() => reject(new Error('WebSocket greeting timeout')), 10000);
    ws.binaryType = 'arraybuffer';
    ws.onerror = () => {
      clearTimeout(timer);
      reject(new Error(`WebSocket bridge error for ${url}`));
    };
    ws.onmessage = (event) => {
      if (!(event.data instanceof ArrayBuffer)) return;
      clearTimeout(timer);
      resolve({ ws, size: event.data.byteLength });
    };
  });
  try {
    assert.equal(greeting.size, 24, 'bridge greeting size');
    await new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(new Error('WebSocket login timeout')),
        10000
      );
      greeting.ws.onmessage = (event) => {
        if (!(event.data instanceof ArrayBuffer)) return;
        if (event.data.byteLength < 8) return;
        const code = new DataView(event.data).getInt32(4, true) >>> 0;
        if (code === 0x48470086) {
          clearTimeout(timer);
          resolve();
        }
      };
      greeting.ws.send(
        encodeLoginPacket({ userId: ACCOUNT, password: PASSWORD })
      );
    });
    greeting.ws.send(encodePositionPacket());
    await serverLog.waitFor(
      /position area=0x00000021 x=1234 y=5678 z=90 life=190\/210/,
      { from: mark, timeout: 5000, label: 'POSITION' }
    );
    log('synthetic POSITION accepted through WebSocket bridge');
  } finally {
    greeting.ws.close();
    await delay(500);
  }
}

async function assertStableFor(serverLog, consoleLines, durationMs, startMark) {
  const heartbeatsBefore = serverLog.count(/send heartbeat size=24 code=0x4847008b/);
  await delay(durationMs);
  const heartbeatsAfter = serverLog.count(/send heartbeat size=24 code=0x4847008b/);
  assert.ok(
    heartbeatsAfter > heartbeatsBefore,
    'server heartbeat should continue during stability window'
  );
  const heartbeatMatches = (serverLog.text.slice(startMark).match(/send heartbeat size=24 code=0x4847008b/g) || []).length;
  assert.ok(heartbeatMatches >= 2, 'at least two heartbeats in stability window');
  const browserText = consoleLines.join('\n');
  assert.doesNotMatch(browserText, /Reconnect Server\(Main\)|Connection lost with Server/);
  log(`session stable for ${durationMs} ms (${heartbeatsAfter - heartbeatsBefore} new heartbeats)`);
}

async function reloadAndSelectCharacter(page, serverLog, options) {
  log('reloading client and selecting persisted character');
  await page.reload({ waitUntil: 'domcontentloaded', timeout: 120000 });
  await page.waitForFunction(() => typeof Module !== 'undefined', null, {
    timeout: 120000,
  });
  await page.evaluate(() => {
    Module.ptDebugInput = 1;
  });
  await page.waitForFunction(
    () => {
      const logElement = document.getElementById('log');
      return logElement && logElement.textContent.includes('[sky]');
    },
    null,
    { timeout: 240000 }
  );
  log(`client reloaded; waiting ${options.bootWaitMs} ms for the login screen`);
  await page.waitForTimeout(options.bootWaitMs);
  await login(page, serverLog);
  const pickMark = serverLog.mark();
  await clickGame(page, 347, 350);
  await page.waitForTimeout(1500);
  await clickGame(page, 344, 576);
  await page.waitForTimeout(1200);
  await clickGame(page, 327, 456);
  await serverLog.waitFor(/recv packet code=0x48470082 size=52/, {
    from: pickMark,
    timeout: 30000,
    label: 'reload GETRECORDDATA',
  });
  await serverLog.waitFor(/send reply size=1808 code=0x48470081/, {
    from: pickMark,
    timeout: 10000,
    label: 'reload RECORDDATA',
  });
  await serverLog.waitFor(/send heartbeat size=24 code=0x4847008b/, {
    from: pickMark,
    timeout: 30000,
    label: 'reload heartbeat',
  });
  return pickMark;
}

async function runE2E(options) {
  const workspace = options.artifactsDir
    ? path.resolve(options.artifactsDir)
    : makeTempWorkspace('pt-e2e-');
  fs.mkdirSync(workspace, { recursive: true });
  const siteDir = path.join(workspace, 'site');
  const dataDir = path.join(workspace, 'data');
  const namesDir = path.join(workspace, 'names');
  const logsDir = path.join(workspace, 'logs');
  fs.mkdirSync(dataDir, { recursive: true });
  fs.mkdirSync(namesDir, { recursive: true });
  fs.mkdirSync(logsDir, { recursive: true });

  const consoleLines = [];
  let server = null;
  let site = null;
  let browser = null;
  let page = null;
  let succeeded = false;

  try {
    if (!(await isPortFree(GAME_PORT))) {
      throw new Error(`port ${GAME_PORT} is already in use`);
    }
    if (!(await isPortFree(BRIDGE_PORT))) {
      throw new Error(`port ${BRIDGE_PORT} is already in use`);
    }
    const sitePort = await getFreePort();
    fs.rmSync(siteDir, { recursive: true, force: true });
    prepareSite({ repoRoot: REPO_ROOT, siteDir });

    const configPath = path.join(REPO_ROOT, '[project]', 'dist', 'server', 'server.ini');
    if (!fs.existsSync(configPath)) {
      throw new Error(`missing server config: ${configPath}`);
    }

    log(`starting server on ${GAME_PORT}/${BRIDGE_PORT}`);
    server = spawnLogged(
      'server',
      process.env.PYTHON || 'python3',
      [
        '-m',
        'server',
        '--config',
        configPath,
        '--data-root',
        dataDir,
        '--name-list',
        namesDir,
        '--host',
        '127.0.0.1',
        '--port',
        String(GAME_PORT),
        '--ws-port',
        String(BRIDGE_PORT),
        '--log-level',
        'DEBUG',
      ],
      {
        cwd: REPO_ROOT,
        env: { ...process.env, PYTHONUNBUFFERED: '1' },
        logPath: path.join(logsDir, 'server.log'),
      }
    );
    await server.waitFor(/listening on 127\.0\.0\.1:10007/, {
      timeout: 20000,
      label: 'server listen',
    });

    log(`starting static site on 127.0.0.1:${sitePort}`);
    site = spawnLogged(
      'site',
      process.env.PYTHON || 'python3',
      [
        path.join(REPO_ROOT, '[project]', 'src', 'web', 'serve.py'),
        String(sitePort),
        siteDir,
      ],
      {
        cwd: REPO_ROOT,
        env: {
          ...process.env,
          PT_GAME_PORTS: String(GAME_PORT),
          PYTHONUNBUFFERED: '1',
        },
        logPath: path.join(logsDir, 'site.log'),
      }
    );
    const baseUrl = `http://127.0.0.1:${sitePort}/`;
    await waitForHttp(`${baseUrl}version.txt`);

    const { chromium } = loadPlaywright();
    const executablePath = findChrome();
    log(`launching Chromium${executablePath ? ` (${executablePath})` : ''}`);
    browser = await chromium.launch({
      executablePath,
      headless: options.headless,
      args: [
        '--no-sandbox',
        '--disable-dev-shm-usage',
        '--use-gl=angle',
        '--use-angle=gl',
        '--ignore-gpu-blocklist',
        '--enable-gpu',
      ],
    });
    const context = await browser.newContext({
      viewport: { width: 1100, height: 850 },
      deviceScaleFactor: 1,
    });
    await context.addInitScript(() => {
      try {
        localStorage.setItem(
          'pt-settings',
          JSON.stringify({ resolution: '800x600', uiLines: 768 })
        );
        localStorage.setItem('ptDownloadMode', 'stream');
      } catch (error) {
        // about:blank can reject localStorage access; the real origin succeeds.
      }
    });
    page = await context.newPage();
    page.on('console', (message) => {
      consoleLines.push(`${message.type()}: ${message.text()}`);
    });
    page.on('pageerror', (error) => {
      consoleLines.push(`pageerror: ${error.message}`);
    });

    await bootClient(page, `${baseUrl}?debugnet`, options);
    await login(page, server);
    await stageShot(page, options, workspace, 'after_login');
    await createCharacter(page, server, options, workspace);
    assertNpcSpawn(server);
    await assertPersistedFiles(dataDir);

    const initialWorldMark = server.mark();
    await assertStableFor(server, consoleLines, options.stabilityMs, initialWorldMark);
    await sendChat(page, server);
    await openClanPanel(page, server);
    await sendSyntheticPosition(server, sitePort);

    const reloadMark = await reloadAndSelectCharacter(page, server, options);
    await assertStableFor(server, consoleLines, options.stabilityMs, reloadMark);

    const logText = await page.locator('#log').textContent();
    const browserText = `${consoleLines.join('\n')}\n${logText || ''}`;
    assert.doesNotMatch(browserText, /Reconnect Server\(Main\)|Connection lost with Server/);
    assert.doesNotMatch(browserText, /pageerror:/);
    const versionCount = server.count(/send reply size=24 code=0x4847008a/);
    assert.equal(versionCount, 3, 'one VERSION greeting per connection (login, bridge, reload)');
    assert.doesNotMatch(server.text, /closing client:/);
    assert.doesNotMatch(server.text, /Traceback/);

    await page.screenshot({ path: path.join(workspace, 'final_world.png') });
    succeeded = true;
    log(`PASS: E2E completed; artifacts: ${workspace}`);
  } catch (error) {
    if (page && !page.isClosed()) {
      try {
        await page.screenshot({ path: path.join(workspace, 'failure.png') });
      } catch (screenshotError) {
        log(`failed to save failure screenshot: ${screenshotError.message}`);
      }
      try {
        fs.writeFileSync(
          path.join(workspace, 'failure_browser_console.log'),
          consoleLines.join('\n')
        );
      } catch (writeError) {
        log(`failed to save browser console: ${writeError.message}`);
      }
    }
    log(`FAIL: ${error.stack || error.message}`);
    throw error;
  } finally {
    if (browser) {
      try {
        await browser.close();
      } catch (error) {
        log(`browser close failed: ${error.message}`);
      }
    }
    if (site) await site.stop();
    if (server) await server.stop();
    if (succeeded && !options.keepArtifacts) {
      fs.rmSync(workspace, { recursive: true, force: true });
    } else {
      log(`artifacts kept at ${workspace}`);
    }
  }
}

async function main() {
  const options = parseCliArgs(process.argv.slice(2));
  if (options.help) {
    console.log(
      'Usage: node tests/e2e/run_e2e.js [--keep] [--artifacts DIR] [--headed] [--boot-wait-ms N] [--stability-ms N]'
    );
    return 0;
  }
  await runE2E(options);
  return 0;
}

if (require.main === module) {
  main().then(
    (code) => {
      process.exitCode = code;
    },
    (error) => {
      console.error(error.message || error);
      process.exitCode = 1;
    }
  );
}

module.exports = { runE2E };
