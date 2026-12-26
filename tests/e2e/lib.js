'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ROOT_SITE_FILES = [
  'admin.js',
  'clan.js',
  'config.js',
  'display.js',
  'fulldl.js',
  'perf.js',
  'progress.js',
  'settings.js',
  'sw.js',
  'version.txt',
  'web.config',
];

const ROOT_SITE_LINKS = ['data', 'data_manifest.txt', 'data_startup.pack'];

const OUT_SITE_FILES = [
  'game.html',
  'game.js',
  'game.wasm',
  'server_worker.js',
];

function parseCliArgs(argv, env = process.env) {
  const options = {
    artifactsDir: null,
    bootWaitMs: Number(env.E2E_BOOT_WAIT_MS || 66000),
    headless: true,
    help: false,
    keepArtifacts: false,
    stageScreenshots: false,
    stabilityMs: Number(env.E2E_STABILITY_MS || 10000),
  };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--keep') {
      options.keepArtifacts = true;
    } else if (arg === '--headed') {
      options.headless = false;
    } else if (arg === '--stage-screenshots') {
      options.stageScreenshots = true;
    } else if (arg === '--artifacts') {
      const value = argv[++i];
      if (!value) throw new Error('--artifacts requires a directory');
      options.artifactsDir = value;
      options.keepArtifacts = true;
    } else if (arg === '--boot-wait-ms') {
      const value = Number(argv[++i]);
      if (!Number.isFinite(value) || value < 0) {
        throw new Error('--boot-wait-ms requires a non-negative number');
      }
      options.bootWaitMs = value;
    } else if (arg === '--stability-ms') {
      const value = Number(argv[++i]);
      if (!Number.isFinite(value) || value < 0) {
        throw new Error('--stability-ms requires a non-negative number');
      }
      options.stabilityMs = value;
    } else if (arg === '--help' || arg === '-h') {
      options.help = true;
    } else {
      throw new Error(`unknown option: ${arg}`);
    }
  }
  if (!Number.isFinite(options.bootWaitMs) || options.bootWaitMs < 0) {
    throw new Error('E2E_BOOT_WAIT_MS must be a non-negative number');
  }
  if (!Number.isFinite(options.stabilityMs) || options.stabilityMs < 0) {
    throw new Error('E2E_STABILITY_MS must be a non-negative number');
  }
  return options;
}

function gamePoint(rect, gx, gy, baseWidth = 800, baseHeight = 600) {
  return {
    x: rect.x + (gx / baseWidth) * rect.width,
    y: rect.y + (gy / baseHeight) * rect.height,
  };
}

function encodePositionPacket({
  area = 0x21,
  x = 1234,
  y = 5678,
  z = 90,
  life = 190,
  lifeMax = 210,
} = {}) {
  const packet = Buffer.alloc(28);
  packet.writeInt32LE(28, 0);
  packet.writeInt32LE(0x48471002, 4);
  packet.writeInt32LE(area, 8);
  packet.writeInt32LE(x, 12);
  packet.writeInt32LE(y, 16);
  packet.writeInt32LE(z, 20);
  packet.writeInt16LE(life, 24);
  packet.writeInt16LE(lifeMax, 26);
  return packet;
}

function encodeLoginPacket({ userId = 'player', password = 'secret' } = {}) {
  const packet = Buffer.alloc(84);
  packet.writeInt32LE(84, 0);
  packet.writeInt32LE(0x48470085, 4);
  packet.write(userId.slice(0, 31), 20, 'utf8');
  packet.write(password.slice(0, 31), 52, 'utf8');
  return packet;
}

function copyFileChecked(src, dst) {
  if (!fs.existsSync(src)) {
    throw new Error(`missing site file: ${src}`);
  }
  fs.copyFileSync(src, dst);
}

function prepareSite({ repoRoot, siteDir }) {
  fs.mkdirSync(siteDir, { recursive: true });
  for (const name of ROOT_SITE_FILES) {
    copyFileChecked(path.join(repoRoot, name), path.join(siteDir, name));
  }
  for (const name of ROOT_SITE_LINKS) {
    const src = path.join(repoRoot, name);
    if (!fs.existsSync(src)) {
      throw new Error(`missing site resource: ${src}`);
    }
    fs.symlinkSync(src, path.join(siteDir, name), name === 'data' ? 'dir' : 'file');
  }
  const outDir = path.join(repoRoot, '[project]', 'src', 'web', 'out');
  for (const name of OUT_SITE_FILES) {
    copyFileChecked(path.join(outDir, name), path.join(siteDir, name));
  }
  fs.copyFileSync(path.join(siteDir, 'game.html'), path.join(siteDir, 'index.html'));
}

function makeTempWorkspace(prefix = 'pt-e2e-') {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

module.exports = {
  OUT_SITE_FILES,
  ROOT_SITE_FILES,
  ROOT_SITE_LINKS,
  encodeLoginPacket,
  encodePositionPacket,
  gamePoint,
  makeTempWorkspace,
  parseCliArgs,
  prepareSite,
};
