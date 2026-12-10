#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0
// Isolated fixtures only: never execute source replacement in this checkout.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';

const source = process.cwd();
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'prepare-manager-test-'));
const runner = path.join(temp, 'runner');
const bin = path.join(temp, 'bin');
fs.mkdirSync(runner); fs.mkdirSync(bin);
const bashPath = spawnSync('bash', ['-c', 'printf %s "$BASH"'], { encoding: 'utf8' }).stdout;
const pins = {
  kernelsu: '0c0fdb960178fa12d80d6cbcfdcb6ad8be6a865d',
  'kernelsu-next': '4c706b5938665866ebe16944a481a7b91e3396af',
  bakasu: '239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb',
};
// Mock the network boundary, not scripts/config or the preparation logic.
fs.writeFileSync(path.join(bin, 'git'), `#!${process.execPath}
const fs=require('node:fs'), path=require('node:path');
const args=process.argv.slice(2);
if(args[0]==='clone') {
 const target=args.at(-1); fs.mkdirSync(path.join(target,'.git'),{recursive:true});
 fs.mkdirSync(path.join(target,'kernel'));
 fs.writeFileSync(path.join(target,'kernel','Kconfig'),'config KSU\\nconfig KSU_SUSFS\\nconfig KSU_SUSFS_TEST\\n');
 fs.writeFileSync(path.join(target,'kernel','Kbuild'),'# upstream Kbuild sentinel\\n');
 fs.writeFileSync(path.join(target,'kernel','Makefile'),'$(error standalone Makefile must not run)\\n');
} else if(args.includes('rev-parse')) {
 console.log(args.includes('--is-shallow-repository') ? 'false' : (process.env.MOCK_BAD_SHA ? 'bad' : process.env.MOCK_SHA));
} else if(args.includes('rev-list')) console.log('4471');
else if(!args.includes('checkout') && !args.includes('apply')) process.exit(2);
`, { mode: 0o755 });
let sequence = 0;
function fixture() {
  const root = path.join(temp, `checkout-${sequence++}`);
  fs.mkdirSync(path.join(root, 'drivers/kernelsu'), { recursive: true });
  fs.mkdirSync(path.join(root, 'scripts/ci'), { recursive: true });
  for (const file of ['Makefile', 'drivers/Kconfig', 'drivers/Makefile']) fs.writeFileSync(path.join(root, file), '# fixture\n');
  // Android has no /usr/bin/env; only adjust the fixture interpreter line.
  fs.writeFileSync(path.join(root, 'scripts/config'), fs.readFileSync(path.join(source, 'scripts/config'), 'utf8').replace(/^#![^\n]*/, `#!${bashPath}`));
  fs.chmodSync(path.join(root, 'scripts/config'), 0o755);
  fs.copyFileSync(path.join(source, 'scripts/ci/prepare-manager.sh'), path.join(root, 'scripts/ci/prepare-manager.sh'));
  // Adapter behavior is tested separately against the real pinned sources.
  // These fixture adapters expose the configuration contract without network or
  // patch-file dependencies; only the routing logic is under test here.
  for (const id of Object.keys(pins)) {
    const dir = path.join(root, 'scripts/ci/susfs', id); fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'apply.sh'), `#!${bashPath}\nset -eu\nprintf '%s\\n' 'config KSU_SUSFS_NATIVE' 'config KSU_SUSFS_BAKASU' >> "$1/kernel/Kconfig"\nprintf '%s\\n' "$1|$2" > "$2/adapter-invoked"\n`);
  }
  fs.copyFileSync(path.join(source, 'drivers/kernelsu/Kconfig'), path.join(root, 'drivers/kernelsu/Kconfig'));
  fs.writeFileSync(path.join(root, 'drivers/kernelsu/Kbuild'), '# vendor sentinel\n');
  fs.writeFileSync(path.join(root, '.config'), 'CONFIG_KSU=y\nCONFIG_KSU_SUSFS=y\nCONFIG_KSU_SUSFS_FUTURE=y\nCONFIG_KSU_HOOK_SUSFS_INLINE=y\nCONFIG_KSU_DYNAMIC_MANAGER=y\nCONFIG_NOMOUNT=y\n');
  return root;
}
function run(root, manager, susfs, nomount, extra = {}) {
  return spawnSync('bash', ['scripts/ci/prepare-manager.sh', manager, susfs, nomount], {
    cwd: root, encoding: 'utf8', env: { ...process.env, PATH: `${bin}:${process.env.PATH}`, CI: 'true', GITHUB_WORKSPACE: root, RUNNER_TEMP: runner, MOCK_SHA: pins[manager] || '', ...extra },
  });
}
function ok(result) { assert.equal(result.status, 0, result.stdout + result.stderr); }
function rejected(result, text) { assert.notEqual(result.status, 0); assert.match(result.stderr, text); }
for (const susfs of ['true', 'false']) for (const nomount of ['true', 'false']) {
  const root = fixture(); ok(run(root, 'finasu', susfs, nomount));
  assert.equal(fs.lstatSync(path.join(root, 'drivers/kernelsu')).isSymbolicLink(), false);
  const config = fs.readFileSync(path.join(root, '.config'), 'utf8');
  assert.match(config, susfs === 'true' ? /^CONFIG_KSU_SUSFS=y$/m : /^# CONFIG_KSU_SUSFS is not set$/m);
  assert.match(config, susfs === 'true' ? /^CONFIG_KSU_HOOK_SUSFS_INLINE=y$/m : /^CONFIG_KSU_HOOK_TRACEPOINT=y$/m);
  assert.match(config, /^# CONFIG_KSU_SUSFS_FUTURE is not set$/m);
  assert.match(config, nomount === 'true' ? /^CONFIG_NOMOUNT=y$/m : /^# CONFIG_NOMOUNT is not set$/m);
}
for (const manager of Object.keys(pins)) for (const nomount of ['true', 'false']) {
  const root = fixture(); ok(run(root, manager, 'false', nomount));
  const target = path.join(root, 'drivers/kernelsu');
  assert.ok(fs.lstatSync(target).isSymbolicLink());
  assert.ok(fs.realpathSync(target).startsWith(runner + '/'));
  assert.equal(fs.readFileSync(path.join(target, 'Kbuild'), 'utf8'), '# upstream Kbuild sentinel\n');
  const config = fs.readFileSync(path.join(root, '.config'), 'utf8');
  assert.match(config, /^# CONFIG_KSU_DYNAMIC_MANAGER is not set$/m);
  assert.match(config, /^# CONFIG_KSU_HOOK_SUSFS_INLINE is not set$/m);
  assert.match(config, /^# CONFIG_KSU_SUSFS_TEST is not set$/m);
  if (manager === 'bakasu') assert.match(config, /^CONFIG_KSU_TRACEPOINT_HOOK=y$/m);
  const env = fs.readFileSync(path.join(root, 'manager-build.env'), 'utf8');
  assert.match(env, /unset KSU_EXPECTED_SIZE KSU_EXPECTED_HASH KSU_EXPECTED_SIZE2 KSU_EXPECTED_HASH2 KSU_SECOND_SIGNATURE_RELEASE/);
  assert.match(env, new RegExp(pins[manager]));
  rejected(run(root, manager, 'false', nomount), /fresh checkout required/);
}
for (const manager of Object.keys(pins)) for (const nomount of ['true', 'false']) {
  const root = fixture(); ok(run(root, manager, 'true', nomount));
  const config = fs.readFileSync(path.join(root, '.config'), 'utf8');
  assert.match(config, /^CONFIG_KSU_SUSFS=y$/m);
  assert.match(config, /^# CONFIG_KSU_HOOK_SUSFS_INLINE is not set$/m);
  assert.match(config, manager === 'bakasu' ? /^CONFIG_KSU_SUSFS_BAKASU=y$/m : /^CONFIG_KSU_SUSFS_NATIVE=y$/m);
  assert.match(config, manager === 'bakasu' ? /^# CONFIG_KSU_SUSFS_NATIVE is not set$/m : /^# CONFIG_KSU_TRACEPOINT_HOOK is not set$/m);
  assert.ok(fs.readFileSync(path.join(root, 'adapter-invoked'), 'utf8').endsWith(`|${root}\n`));
  assert.match(config, nomount === 'true' ? /^CONFIG_NOMOUNT=y$/m : /^# CONFIG_NOMOUNT is not set$/m);
}
rejected(run(fixture(), 'finasu', 'false', 'false', { CI: 'false' }), /CI=true is required/);
rejected(run(fixture(), 'finasu', 'yes', 'false'), /SUSFS must be/);
rejected(run(fixture(), 'unknown', 'false', 'false'), /unknown manager/);
const badPin = fixture(); rejected(run(badPin, 'kernelsu', 'false', 'false', { MOCK_BAD_SHA: '1' }), /pinned tag/);
assert.equal(fs.readFileSync(path.join(badPin, 'drivers/kernelsu/Kbuild'), 'utf8'), '# vendor sentinel\n');
const unsafeTemp = fixture(); rejected(run(unsafeTemp, 'kernelsu', 'false', 'false', { RUNNER_TEMP: unsafeTemp }), /separate from/);
const symlinked = fixture(); fs.renameSync(path.join(symlinked, 'drivers'), path.join(symlinked, 'real-drivers'));
fs.symlinkSync('real-drivers', path.join(symlinked, 'drivers'));
rejected(run(symlinked, 'finasu', 'false', 'false'), /real directory/);
const missingConfig = fixture(); fs.unlinkSync(path.join(missingConfig, '.config'));
rejected(run(missingConfig, 'finasu', 'false', 'false'), /run defconfig first/);
const nested = fixture(); ok(run(nested, 'finasu', 'false', 'false', { GITHUB_WORKSPACE: temp }));
for (const manager of ['finasu', ...Object.keys(pins)]) {
  const check = spawnSync('bash', [path.join(source, 'scripts/ci/prepare-manager.sh'), '--check', manager, 'false', 'true'], {
    cwd: temp, encoding: 'utf8', env: { ...process.env, CI: 'false' },
  });
  ok(check);
}
for (const manager of Object.keys(pins)) {
  ok(spawnSync('bash', [path.join(source, 'scripts/ci/prepare-manager.sh'), '--check', manager, 'true', 'false'], {
    cwd: temp, encoding: 'utf8', env: { ...process.env, CI: 'false' },
  }));
}
const missingAdapter = fixture();
const adapter = path.join(missingAdapter, 'scripts/ci/susfs/kernelsu/apply.sh');
assert.equal(fs.realpathSync(adapter), adapter); fs.unlinkSync(adapter);
rejected(run(missingAdapter, 'kernelsu', 'true', 'false'), /adapter missing/);
console.log('prepare-manager: FinaSU plus all manager/SUSFS/NoMount adapter routes, check-only, pin/env/path/config safety fixtures passed');
console.log(`Isolated fixtures retained at ${temp}`);
