#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0
// Untrusted workflow inputs are data, never shell or Makefile expressions.
import fs from 'node:fs';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

export function bool(value, fallback = false) {
  if (value === undefined || value === '') return fallback;
  if (value === 'true') return true;
  if (value === 'false') return false;
  throw new Error(`Invalid boolean: ${JSON.stringify(value)}`);
}

export function customizations(env, now = new Date(), random = () => crypto.randomBytes(4).toString('hex')) {
  const dispatch = env.WORKFLOW_EVENT === 'workflow_dispatch';
  const branch = dispatch ? (env.INPUT_BUILTIN_BRANCH ?? 'ShiYi') : 'ShiYi';
  const suffix = dispatch ? (env.INPUT_KERNEL_SUFFIX ?? '') : '';
  // Restrict values before they reach make, shell recipes or generated C strings.
  for (const [name, value] of [['builtin_branch', branch], ['kernel_suffix', suffix]]) {
    if (value && /[^A-Za-z0-9._-]/.test(value)) {
      throw new Error(`${name} must contain only ASCII letters, digits, dot, underscore or hyphen`);
    }
    if (value.length > 64) throw new Error(`${name} is too long`);
  }
  const time = dispatch ? (env.INPUT_BUILD_TIME ?? 'S') : 'S';
  if (time !== 'S' && time !== '-1') {
    const canonical = /^(Sun|Mon|Tue|Wed|Thu|Fri|Sat) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9] UTC [0-9]{4}$/;
    const parsed = new Date(time);
    const normalized = Number.isNaN(parsed.valueOf()) ? '' : parsed.toUTCString();
    const parts = normalized.match(/^([A-Za-z]+), (\d+) ([A-Za-z]+) (\d+) (\d+:\d+:\d+) GMT$/);
    const roundtrip = parts ? `${parts[1]} ${parts[3]} ${parts[2]} ${parts[5]} UTC ${parts[4]}` : '';
    if (!canonical.test(time) || roundtrip !== time) {
      throw new Error('build_time must be S, -1, or a valid English UTC date: Thu Dec 10 15:45:00 UTC 2026');
    }
  }
  // UTC and English names, equivalent to LC_ALL=C date -u.
  const utc = now.toUTCString().match(/^([A-Za-z]+), (\d+) ([A-Za-z]+) (\d+) (\d+:\d+:\d+) GMT$/);
  const timestamp = time === 'S' ? `${utc[1]} ${utc[3]} ${utc[2]} ${utc[5]} UTC ${utc[4]}` : time;
  const rand = suffix === '' ? random() : '';
  return { branch, suffix: suffix === '-1' ? '' : `-${suffix || rand}`, timestamp, rand };
}

export const managerNames = { kernelsu: 'KernelSU', 'kernelsu-next': 'KernelSU-Next', bakasu: 'BakaSU', finasu: 'FinaSU' };

export function artifactName(manager, version, features = {}) {
  if (!Object.hasOwn(managerNames, manager)) throw new Error('Unknown artifact manager');
  if (!/^\d+\.\d+\.\d+(?:[-.][A-Za-z0-9._-]+)?$/.test(version)) throw new Error('Invalid kernel version');
  return [managerNames[manager], version,
    ...(bool(features.susfs) ? ['SUSFS'] : []),
    ...(bool(features.nomount) ? ['NoMount'] : []),
    ...(bool(features.droidspaces) ? ['DS'] : []),
  ].join('-');
}

export function matrix(env) {
  const selected = [
    ['kernelsu', 'INPUT_KERNELSU', false],
    ['kernelsu-next', 'INPUT_KERNELSU_NEXT', false],
    ['bakasu', 'INPUT_BAKASU', false],
    ['finasu', 'INPUT_FINASU', true],
  ].filter(([, key, fallback]) => bool(env[key], fallback));
  if (!selected.length) throw new Error('Select at least one root manager');
  const susfs = String(bool(env.INPUT_SUSFS, true));
  const nomount = String(bool(env.INPUT_NOMOUNT, true));
  const droidspaces = String(bool(env.INPUT_DROIDSPACES, false));
  return { include: selected.map(([manager]) => ({
    manager, susfs, nomount, droidspaces,
    variant: [managerNames[manager], susfs === 'true' && 'SUSFS', nomount === 'true' && 'NoMount', droidspaces === 'true' && 'DS'].filter(Boolean).join(' · '),
  })) };
}

function append(file, entries) {
  if (!file) throw new Error('Missing GitHub output/environment file');
  fs.appendFileSync(file, Object.entries(entries).map(([key, value]) => `${key}=${value}\n`).join(''));
}

function main() {
  const mode = process.argv[2];
  const env = process.env;
  if (mode === 'prepare') {
    customizations(env); // Fail invalid inputs before starting costly matrix jobs.
    append(env.GITHUB_OUTPUT, { matrix: JSON.stringify(matrix(env)) });
  } else if (mode === 'configure') {
    const settings = customizations(env);
    let config = fs.readFileSync('.config', 'utf8');
    config = config.replace(/^(?:CONFIG_LOCALVERSION_AUTO=.*|# CONFIG_LOCALVERSION_AUTO is not set)\n?/gm, '');
    config += '\n# CONFIG_LOCALVERSION_AUTO is not set\n';
    if (settings.branch !== '') {
      config = config.replace(/^(?:CONFIG_LOCALVERSION=.*|# CONFIG_LOCALVERSION is not set)\n?/gm, '');
      config += `CONFIG_LOCALVERSION="-${settings.branch}"\n`;
    }
    fs.writeFileSync('.config', config);
    const values = {
      LOCALVERSION: settings.suffix,
      KBUILD_BUILD_TIMESTAMP: settings.timestamp,
      RAND_STR: settings.rand,
    };
    append(env.GITHUB_ENV, values);
    fs.writeFileSync('build-customization.json', JSON.stringify({ ...settings, ...values }, null, 2) + '\n');
    console.log(JSON.stringify(values));
  } else if (mode === 'check-release') {
    const release = execFileSync('make', ['-s', 'ARCH=arm64', 'kernelrelease'], { encoding: 'utf8' }).trim();
    if (!/^[A-Za-z0-9._+-]+$/.test(release) || Buffer.byteLength(release) > 64) {
      throw new Error(`Invalid UTS_RELEASE (maximum 64 ASCII bytes): ${JSON.stringify(release)}`);
    }
    const version = execFileSync('make', ['-s', 'ARCH=arm64', 'kernelversion'], { encoding: 'utf8' }).trim();
    const name = artifactName(env.MANAGER, version, { susfs: env.SUSFS, nomount: env.NOMOUNT, droidspaces: env.DROIDSPACES });
    const variant = [managerNames[env.MANAGER], bool(env.SUSFS) && 'SUSFS', bool(env.NOMOUNT) && 'NoMount', bool(env.DROIDSPACES) && 'DS'].filter(Boolean).join(' · ');
    append(env.GITHUB_ENV, { KERNEL_VERSION: release, KERNEL_BASE_VERSION: version, ARTIFACT_NAME: name });
    const record = JSON.parse(fs.readFileSync('build-customization.json', 'utf8'));
    fs.writeFileSync('build-customization.json', JSON.stringify({ ...record, manager: managerNames[env.MANAGER], kernelVersion: version, kernelRelease: release, artifactName: name }, null, 2) + '\n');
    if (env.GITHUB_STEP_SUMMARY) fs.appendFileSync(env.GITHUB_STEP_SUMMARY,
      `## ShiYi · Kernel Forge\n\n**${variant}**\n\n| 构建信息 | 内容 |\n| --- | --- |\n| 管理器 | ${managerNames[env.MANAGER]} |\n| 内核版本 | ${version} |\n| 完整版本 | \`${release}\` |\n| SUSFS | ${bool(env.SUSFS) ? '启用' : '关闭'} |\n| NoMount | ${bool(env.NOMOUNT) ? '启用' : '关闭'} |\n| Droidspaces | ${bool(env.DROIDSPACES) ? '启用' : '关闭'} |\n\n产物：\`${name}.zip\`。编译与真机验证范围见仓库文档。\n`);
    console.log(`UTS_RELEASE=${release}\nARTIFACT_NAME=${name}`);
  } else {
    throw new Error('Usage: workflow-inputs.mjs prepare|configure|check-release');
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { main(); } catch (error) { console.error(error.message); process.exitCode = 1; }
}
