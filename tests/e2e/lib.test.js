'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');

const {
  OUT_SITE_FILES,
  ROOT_SITE_FILES,
  encodeLoginPacket,
  encodePositionPacket,
  gamePoint,
  parseCliArgs,
  prepareSite,
} = require('./lib');

test('gamePoint maps the 800x600 game canvas into the scaled page rect', () => {
  const rect = { x: 252, y: 12, width: 596, height: 447 };
  const point = gamePoint(rect, 400, 300);
  assert.ok(Math.abs(point.x - 550) < 1e-9);
  assert.ok(Math.abs(point.y - 235.5) < 1e-9);
  assert.deepEqual(gamePoint({ x: 0, y: 0, width: 800, height: 600 }, 332, 488), {
    x: 332,
    y: 488,
  });
});

test('encodePositionPacket builds the 28-byte TRANS_PLAYPOS packet', () => {
  const packet = encodePositionPacket({
    area: 0x21,
    x: 1234,
    y: 5678,
    z: 90,
    life: 190,
    lifeMax: 210,
  });
  assert.equal(packet.length, 28);
  assert.equal(packet.readInt32LE(0), 28);
  assert.equal(packet.readInt32LE(4), 0x48471002);
  assert.equal(packet.readUInt32LE(8), 0x21);
  assert.equal(packet.readInt32LE(12), 1234);
  assert.equal(packet.readInt32LE(16), 5678);
  assert.equal(packet.readInt32LE(20), 90);
  assert.equal(packet.readInt16LE(24), 190);
  assert.equal(packet.readInt16LE(26), 210);
});

test('encodeLoginPacket builds the 84-byte ID_GETUSERINFO packet', () => {
  const packet = encodeLoginPacket({ userId: 'player', password: 'secret' });
  assert.equal(packet.length, 84);
  assert.equal(packet.readInt32LE(0), 84);
  assert.equal(packet.readInt32LE(4), 0x48470085);
  assert.equal(packet.subarray(20, 52).toString('utf8').split('\u0000')[0], 'player');
  assert.equal(packet.subarray(52, 84).toString('utf8').split('\u0000')[0], 'secret');
});

test('parseCliArgs accepts progress and artifact options', () => {
  const defaults = parseCliArgs([], {});
  assert.equal(defaults.bootWaitMs, 66000);
  assert.equal(defaults.stabilityMs, 10000);
  assert.equal(defaults.keepArtifacts, false);
  assert.equal(defaults.headless, true);
  assert.equal(defaults.stageScreenshots, false);

  const custom = parseCliArgs(
    ['--keep', '--headed', '--stage-screenshots', '--boot-wait-ms', '50', '--stability-ms', '25'],
    {}
  );
  assert.equal(custom.keepArtifacts, true);
  assert.equal(custom.headless, false);
  assert.equal(custom.stageScreenshots, true);
  assert.equal(custom.bootWaitMs, 50);
  assert.equal(custom.stabilityMs, 25);

  const fromEnv = parseCliArgs([], {
    E2E_BOOT_WAIT_MS: '1234',
    E2E_STABILITY_MS: '4321',
  });
  assert.equal(fromEnv.bootWaitMs, 1234);
  assert.equal(fromEnv.stabilityMs, 4321);

  assert.throws(() => parseCliArgs(['--unknown'], {}), /unknown option/);
  assert.throws(() => parseCliArgs(['--boot-wait-ms', '-1'], {}), /non-negative/);
});

test('prepareSite copies web files and links the shared data tree', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'pt-e2e-lib-'));
  try {
    const repo = path.join(tmp, 'repo');
    const site = path.join(tmp, 'site');
    const out = path.join(repo, '[project]', 'src', 'web', 'out');
    fs.mkdirSync(out, { recursive: true });
    fs.mkdirSync(path.join(repo, 'data'), { recursive: true });
    for (const name of ROOT_SITE_FILES) {
      fs.writeFileSync(path.join(repo, name), `root:${name}`);
    }
    fs.writeFileSync(path.join(repo, 'data_manifest.txt'), 'manifest');
    fs.writeFileSync(path.join(repo, 'data_startup.pack'), 'pack');
    for (const name of OUT_SITE_FILES) {
      fs.writeFileSync(path.join(out, name), `out:${name}`);
    }

    prepareSite({ repoRoot: repo, siteDir: site });

    for (const name of ROOT_SITE_FILES) {
      assert.equal(fs.readFileSync(path.join(site, name), 'utf8'), `root:${name}`);
    }
    for (const name of OUT_SITE_FILES) {
      assert.equal(fs.readFileSync(path.join(site, name), 'utf8'), `out:${name}`);
    }
    assert.equal(fs.readFileSync(path.join(site, 'index.html'), 'utf8'), 'out:game.html');
    assert.ok(fs.lstatSync(path.join(site, 'data')).isSymbolicLink());
    assert.ok(fs.lstatSync(path.join(site, 'data_startup.pack')).isSymbolicLink());
    assert.equal(fs.realpathSync(path.join(site, 'data')), fs.realpathSync(path.join(repo, 'data')));
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
