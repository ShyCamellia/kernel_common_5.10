#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0
// Static source/config contract verification ONLY. This is not a C compiler,
// linker, ABI/signature checker or proof of boot/runtime behavior.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { pathToFileURL } from 'node:url';

const managers = ['kernelsu', 'kernelsu-next', 'bakasu', 'finasu'];
const commands = {
  CMD_SUSFS_ADD_SUS_PATH: ['susfs_add_sus_path', 'KSU_SUSFS_SUS_PATH'],
  CMD_SUSFS_ADD_SUS_PATH_LOOP: ['susfs_add_sus_path_loop', 'KSU_SUSFS_SUS_PATH'],
  CMD_SUSFS_SET_SUS_PATH_UID_FILTER: ['susfs_set_sus_path_uid_filter', 'KSU_SUSFS_SUS_PATH'],
  CMD_SUSFS_HIDE_SUS_MNTS_FOR_NON_SU_PROCS: ['susfs_set_hide_sus_mnts_for_non_su_procs', 'KSU_SUSFS_SUS_MOUNT'],
  CMD_SUSFS_ADD_SUS_KSTAT: ['susfs_add_sus_kstat', 'KSU_SUSFS_SUS_KSTAT'],
  CMD_SUSFS_UPDATE_SUS_KSTAT: ['susfs_update_sus_kstat', 'KSU_SUSFS_SUS_KSTAT'],
  CMD_SUSFS_ADD_SUS_KSTAT_STATICALLY: ['susfs_add_sus_kstat', 'KSU_SUSFS_SUS_KSTAT'],
  CMD_SUSFS_SET_UNAME: ['susfs_set_uname', 'KSU_SUSFS_SPOOF_UNAME'],
  CMD_SUSFS_ENABLE_LOG: ['susfs_enable_log', 'KSU_SUSFS_ENABLE_LOG'],
  CMD_SUSFS_SET_CMDLINE_OR_BOOTCONFIG: ['susfs_set_cmdline_or_bootconfig', 'KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG'],
  CMD_SUSFS_ADD_OPEN_REDIRECT: ['susfs_add_open_redirect', 'KSU_SUSFS_OPEN_REDIRECT'],
  CMD_SUSFS_SHOW_VERSION: ['susfs_show_version', null],
  CMD_SUSFS_SHOW_ENABLED_FEATURES: ['susfs_get_enabled_features', null],
  CMD_SUSFS_SHOW_VARIANT: ['susfs_show_variant', null],
  CMD_SUSFS_ENABLE_AVC_LOG_SPOOFING: ['susfs_set_avc_log_spoofing', null],
  CMD_SUSFS_ADD_SUS_MAP: ['susfs_add_sus_map', 'KSU_SUSFS_SUS_MAP'],
  CMD_SUSFS_SET_PRIORITY_UID_FILTER: ['susfs_set_priority_uid_filter', 'KSU_SUSFS_PRIORITY_UID_FILTER'],
};
const inlineSites = {
  'drivers/input/input.c': ['ksu_handle_input_handle_event'],
  'fs/exec.c': ['ksu_handle_execveat', 'ksu_handle_execveat_sucompat', 'ksu_handle_post_execveat_sucompat', 'ksu_setup_preinit_file', 'ksu_preinit_handle_post_execveat'],
  'fs/open.c': ['ksu_handle_faccessat'], 'fs/stat.c': ['ksu_handle_stat', 'ksu_handle_vfs_fstat'],
  'fs/read_write.c': ['ksu_handle_sys_read'], 'kernel/reboot.c': ['ksu_handle_sys_reboot'],
  'kernel/sys.c': ['ksu_handle_setresuid'],
};

// Preserve newlines/offsets while erasing comments AND string/character literals:
// commented prototypes and log strings must never satisfy symbol checks.
export function codeOnly(text) {
  return text.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'/g,
    value => value.replace(/[^\n]/g, ' '));
}
function configMap(text) {
  const result = new Map();
  for (const line of text.split('\n')) {
    const m = line.match(/^CONFIG_(\w+)=(.*)$/);
    if (m) { if (result.has(m[1])) throw Error(`duplicate CONFIG_${m[1]}`); result.set(m[1], m[2]); }
    const off = line.match(/^# CONFIG_(\w+) is not set$/);
    if (off) { if (result.has(off[1])) throw Error(`duplicate CONFIG_${off[1]}`); result.set(off[1], 'n'); }
  }
  return result;
}
// Three-valued evaluation for CONFIG_* / CMD_* guards. Unknown version/compiler
// conditions are conservatively retained, including both arms. Never eval input.
function condition(expr, cfg, defs) {
  expr = expr.trim();
  while (expr.startsWith('(') && expr.endsWith(')')) {
    let depth = 0, wraps = true;
    for (let i = 0; i < expr.length - 1; i++) { if (expr[i] === '(') depth++; if (expr[i] === ')') depth--; if (!depth) { wraps = false; break; } }
    if (!wraps) break; expr = expr.slice(1, -1).trim();
  }
  for (const op of ['||', '&&']) {
    let depth = 0;
    for (let i = 0; i < expr.length - 1; i++) {
      if (expr[i] === '(') depth++; if (expr[i] === ')') depth--;
      if (!depth && expr.slice(i, i + 2) === op) {
        const a = condition(expr.slice(0, i), cfg, defs), b = condition(expr.slice(i + 2), cfg, defs);
        return op === '&&' ? (a === false || b === false ? false : a === null || b === null ? null : true) : (a === true || b === true ? true : a === null || b === null ? null : false);
      }
    }
  }
  if (expr.startsWith('!')) { const a = condition(expr.slice(1), cfg, defs); return a === null ? null : !a; }
  const m = expr.match(/^(?:defined\s*\(\s*(\w+)\s*\)|defined\s+(\w+)|(\w+))$/);
  if (!m) return null;
  const name = m[1] || m[2] || m[3];
  if (name === '0' || name === '1') return name === '1';
  if (name.startsWith('CONFIG_')) return ['y', 'm'].includes(cfg.get(name.slice(7)));
  if (name.startsWith('CMD_SUSFS_')) return defs.has(name);
  return null;
}
export function activeCode(text, cfg, defs) {
  const stack = []; let active = true;
  return codeOnly(text).split('\n').map(line => {
    const m = line.match(/^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)/);
    if (m) {
      const [, directive, body] = m;
      if (['if', 'ifdef', 'ifndef'].includes(directive)) {
        let value = condition(directive === 'if' ? body : `defined(${body.trim()})`, cfg, defs);
        if (directive === 'ifndef' && value !== null) value = !value;
        stack.push({ parent: active, previous: value }); active = active && value !== false;
      } else if (directive === 'endif') { if (!stack.length) throw Error('unbalanced #endif'); active = stack.pop().parent; }
      else {
        const top = stack.at(-1); if (!top) throw Error(`unbalanced #${directive}`);
        const value = directive === 'else' ? true : condition(body, cfg, defs);
        active = top.parent && top.previous !== true && value !== false;
        top.previous = top.previous === true || value === true ? true : top.previous === null || value === null ? null : false;
      }
      return '';
    }
    return active && !/^\s*#/.test(line) ? line : '';
  }).join('\n');
}
function functions(code) {
  // Declaration prefix + parameter list + opening body excludes extern prototypes
  // and ordinary call statements. Do not balance complete C bodies here: retained
  // alternative version branches can contain mutually exclusive opening braces.
  const found = []; const re = /^[ \t]*(?!return\b|else\b|case\b)(?:[A-Za-z_]\w*[ \t]+|\*[ \t]*)+?([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:__\w+\s*)?\{/gm;
  let m;
  while ((m = re.exec(code))) if (!['if', 'for', 'while', 'switch'].includes(m[1])) found.push({ name: m[1], start: m.index });
  return found;
}
function calls(code, name) {
  const re = new RegExp(`\\b${name}\\s*\\(`, 'g'); let m;
  while ((m = re.exec(code))) {
    const lineStart = Math.max(code.lastIndexOf(';', m.index), code.lastIndexOf('{', m.index), code.lastIndexOf('}', m.index), code.lastIndexOf('\n', m.index)) + 1;
    const prefix = code.slice(lineStart, m.index).trim();
    // Exclude prototypes/definitions, including bare void/int/bool declarations.
    if (/^(?:extern\s+|static\s+|(?:void|int|bool|long|u32|u64|uid_t|struct\s+\w+)\s*\**\s*)/.test(prefix)) continue;
    return true;
  }
  return false;
}
function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(e => {
    const file = path.join(dir, e.name);
    return e.isDirectory() ? walk(file) : /\.[ch]$/.test(e.name) ? [file] : [];
  });
}

export function verify({ manager, root = '.', config = '.config' }) {
  if (!managers.includes(manager)) throw Error(`--manager must be one of ${managers.join(', ')}`);
  root = path.resolve(root); const cfgPath = path.resolve(root, config);
  const cfg = configMap(fs.readFileSync(cfgPath, 'utf8'));
  const read = file => fs.readFileSync(path.join(root, file), 'utf8');
  const rawDefs = read('include/linux/susfs_def.h');
  const defs = new Set([...rawDefs.matchAll(/^\s*#define\s+(CMD_SUSFS_\w+)\s+([^\n]+)/gm)].filter(m => !/deprecated/i.test(m[2])).map(m => m[1]));
  const errors = [], evidence = []; const check = (ok, message) => { if (!ok) errors.push(message); };
  const enabled = cfg.get('KSU_SUSFS') === 'y';
  check(cfg.get('KSU_SUSFS') !== 'm', 'SUSFS provider cannot be selected as a module');
  const yes = name => cfg.get(name) === 'y';
  const no = name => !['y', 'm'].includes(cfg.get(name));
  check(yes('KSU'), 'CONFIG_KSU=y is required for these built-in variants');
  check(!(yes('KSU_HOOK_SUSFS_INLINE') && yes('KSU_HOOK_TRACEPOINT')), 'conflicting FinaSU syscall backends');
  check(!(yes('KSU_MANUAL_HOOK') && (yes('KSU_TRACEPOINT_HOOK') || yes('KSU_SUSFS_NATIVE'))), 'manual and native/tracepoint backends conflict');
  if (!enabled) {
    for (const [name, value] of cfg) if (name.startsWith('KSU_SUSFS_')) check(!['y', 'm'].includes(value), `disabled SUSFS retains CONFIG_${name}=${value}`);
    check(no('KSU_HOOK_SUSFS_INLINE'), 'disabled SUSFS retains FinaSU Inline backend');
    if (manager === 'finasu') check(yes('KSU_HOOK_TRACEPOINT') && no('KSU_SUSFS_NATIVE'), 'FinaSU without SUSFS requires Tracepoint backend');
    else if (manager === 'bakasu') check(yes('KSU_TRACEPOINT_HOOK') && no('KSU_MANUAL_HOOK'), 'BakaSU without SUSFS requires Tracepoint backend');
    else check(no('KSU_SUSFS_NATIVE') && no('KSU_TRACEPOINT_HOOK'), 'native SUSFS backend remains enabled when SUSFS is disabled');
  } else {
    for (const name of ['KSU', 'KSU_SUSFS', 'KALLSYMS_ALL', 'THREAD_INFO_IN_TASK']) check(yes(name), `CONFIG_${name}=y required`);
    check(defs.size === 17, `expected reviewed 17 current commands, found ${defs.size}; review header/contract together`);
    for (const name of defs) check(Object.hasOwn(commands, name), `unreviewed command ${name}`);
    if (manager === 'finasu') {
      check(yes('KSU_HOOK_SUSFS_INLINE') && no('KSU_HOOK_TRACEPOINT'), 'FinaSU SUSFS requires Inline, not Tracepoint');
      check(no('KSU_SUSFS_NATIVE') && no('KSU_TRACEPOINT_HOOK') && no('KSU_MANUAL_HOOK'), 'FinaSU retains another manager/backend selection');
    } else if (manager === 'bakasu') {
      check(yes('KSU_SUSFS_BAKASU'), 'BakaSU SUSFS requires CONFIG_KSU_SUSFS_BAKASU=y');
      check(no('KSU_TRACEPOINT_HOOK') && no('KSU_MANUAL_HOOK'), 'BakaSU SUSFS Inline conflicts with Tracepoint/manual');
      check(no('KSU_HOOK_SUSFS_INLINE') && no('KSU_HOOK_TRACEPOINT') && no('KSU_SUSFS_NATIVE'), 'BakaSU retains FinaSU/native backend selection');
    } else {
      check(yes('KSU_SUSFS_NATIVE'), 'KernelSU/Next SUSFS requires CONFIG_KSU_SUSFS_NATIVE=y');
      for (const name of ['KSU_HOOK_SUSFS_INLINE', 'KSU_HOOK_TRACEPOINT', 'KSU_TRACEPOINT_HOOK', 'KSU_MANUAL_HOOK']) check(no(name), `native SUSFS conflicts with CONFIG_${name}`);
    }
  }
  const driverFiles = walk(path.join(root, 'drivers/kernelsu'));
  const source = driverFiles.map(file => ({ file: path.relative(root, file), raw: fs.readFileSync(file, 'utf8') }));
  const active = source.map(s => ({ ...s, code: activeCode(s.raw, cfg, defs) }));
  const all = active.map(s => s.code).join('\n');
  const functionSet = new Set(active.flatMap(s => functions(s.code).map(f => f.name)));
  const requireDefinition = name => check(functionSet.has(name), `missing active driver function body: ${name}`);
  if (!enabled) {
    for (const file of Object.keys(inlineSites)) {
      const code = activeCode(read(file), cfg, defs);
      check(!/\b(?:ksu_handle_execveat|ksu_setup_preinit_file|ksu_preinit_handle_post_execveat|ksu_susfs_handle_reboot|ksu_handle_sys_read|ksu_handle_vfs_fstat|ksu_handle_input_handle_event)\s*\(/.test(code.replace(/^\s*extern\b[^;]*;/gm, '')), `disabled SUSFS leaves direct contract references in ${file}`);
    }
  }
  if (enabled) {
    const provider = activeCode(read('fs/susfs.c'), cfg, defs);
    const providerDefs = new Set(functions(provider).map(f => f.name));
    const dispatchPattern = manager === 'bakasu' ? /\/supercall\/dispatch\.c$/ : /\/extension\/susfs(?:_native)?\.c$/;
    const dispatchFiles = active.filter(s => dispatchPattern.test('/' + s.file));
    check(dispatchFiles.length > 0, manager === 'bakasu' ? 'missing BakaSU supercall/dispatch.c' : 'missing extension/susfs.c or extension/susfs_native.c');
    const dispatch = dispatchFiles.map(s => s.code).join('\n');
    // Inspect raw (all feature branches) and active cases separately. A disabled
    // feature may omit its case from C, but the reviewed source must implement it.
    const rawDispatch = dispatchFiles.map(s => codeOnly(s.raw)).join('\n');
    for (const command of defs) {
      const entry = commands[command]; if (!entry) continue;
      const [target, feature] = entry;
      const bodyFor = text => text.match(new RegExp(`\\bcase\\s+${command}\\s*:[\\s\\S]*?(?=\\bcase\\s+|\\bdefault\\s*:|$)`))?.[0];
      check(!!bodyFor(rawDispatch) && calls(bodyFor(rawDispatch) || '', target), `${command} lacks a real case -> ${target} call`);
      if (!feature || yes(feature)) {
        check(!!bodyFor(dispatch) && calls(bodyFor(dispatch) || '', target), `${command} missing in active configuration`);
        check(providerDefs.has(target), `${command} provider has no active function body: ${target}`);
      }
    }
    for (const name of ['susfs_set_batch_sid', 'susfs_is_current_zygote_domain', 'susfs_is_current_zygote_next_domain', 'susfs_is_current_ksu_domain', 'susfs_is_current_init_domain', 'susfs_is_current_priv_app_domain']) requireDefinition(name);
    check(calls(active.filter(s => /\/core\/init\.c$/.test('/' + s.file)).map(s => s.code).join('\n'), 'susfs_init'), 'driver core/init.c does not call susfs_init');
    check(providerDefs.has('susfs_init'), 'provider susfs_init has no body');
    const policyCode = active.filter(s => /\/selinux\/rules\.c$/.test('/' + s.file)).map(s => s.code).join('\n');
    if (manager === 'bakasu') check(calls(policyCode, 'cache_sid'), 'BakaSU policy refresh does not call cache_sid');
    else check(calls(policyCode, 'susfs_set_batch_sid'), 'policy refresh does not call susfs_set_batch_sid');
    const sepolicyCode = active.filter(s => /\/selinux\/sepolicy\.c$/.test('/' + s.file)).map(s => s.code).join('\n');
    for (const name of ['susfs_add_sus_type', 'susfs_add_sus_avd_allowed_by_type']) {
      check(calls(sepolicyCode, name), `missing policy registration call ${name}`);
      check(providerDefs.has(name), `missing provider registration function ${name}`);
    }
    for (const name of ['susfs_set_current_proc_no_su', 'susfs_set_current_proc_umounted', 'susfs_set_current_proc_umounted_for_zygote_next']) check(calls(all, name), `missing appflags transition call ${name}`);
    check(calls(all, 'schedule_work') && /\bsusfs_extra_works\b/.test(all), 'missing queued SUSFS extra work');
    // BakaSU 5.10 Inline uses the LSM/throne tracker, not pkg_observer.o.
    // Check the source linked for that path, rather than accepting a dead call.
    const packageCode = active.filter(s => manager === 'bakasu' ? /\/manager\/throne_tracker\.c$/.test('/' + s.file) : /\/manager\/pkg_observer\.c$/.test('/' + s.file)).map(s => s.code).join('\n');
    for (const [name, feature] of [['susfs_parse_sus_path_app_strings', 'KSU_SUSFS_SUS_PATH'], ['susfs_parse_priority_app_strings', 'KSU_SUSFS_PRIORITY_UID_FILTER']]) if (yes(feature)) check(calls(packageCode, name), `missing linked package-list filter refresh ${name}`);
    const kbuild = read('drivers/kernelsu/Kbuild').replace(/^\s*#.*$/gm, '');
    check(manager === 'bakasu' ? /supercall\/dispatch\.o/.test(kbuild) : /extension\/susfs(?:_native)?\.o/.test(kbuild), 'Kbuild does not name the manager SUSFS dispatcher object');
    check(/CONFIG_KSU_SUSFS/.test(read('fs/Makefile')) && /susfs\.o/.test(read('fs/Makefile')), 'fs Makefile lacks SUSFS provider selection');
    if (manager === 'kernelsu' || manager === 'kernelsu-next') {
      const hideCode = active.filter(s => /\/feature\/selinux_hide\.c$/.test('/' + s.file)).map(s => s.code).join('\n');
      for (const name of ['my_write_context', 'my_write_access']) requireDefinition(name);
      for (const name of ['susfs_security_context_to_sid', 'susfs_security_compute_av_user']) check(calls(hideCode, name), `native SELinux hide does not call ${name}`);
      check(/\bbool\s+ksu_selinux_hide_running\b[^;=]*=/.test(hideCode), 'native SELinux hide running flag lacks a definition');
      requireDefinition('ksu_susfs_handle_reboot');
      check(calls(activeCode(read('kernel/reboot.c'), cfg, defs), 'ksu_susfs_handle_reboot'), 'native syscall path does not call SUSFS reboot dispatcher');
    }
    for (const [file, names] of Object.entries(inlineSites)) {
      const code = activeCode(read(file), cfg, defs);
      if (manager === 'finasu') for (const name of names) { check(calls(code, name), `missing active Inline call ${file}:${name}`); requireDefinition(name); }
      else if (manager === 'kernelsu' || manager === 'kernelsu-next') for (const name of names) check(!calls(code, name), `native backend still calls FinaSU Inline entry ${file}:${name}`);
      else for (const name of names) {
        if (['ksu_setup_preinit_file', 'ksu_preinit_handle_post_execveat', 'ksu_handle_execveat_sucompat'].includes(name)) check(!calls(code, name), `BakaSU must not use incompatible FinaSU call ${file}:${name}`);
        else { check(calls(code, name), `missing active BakaSU Inline call ${file}:${name}`); requireDefinition(name); }
      }
      for (const old of ['ksu_vfs_read_hook', 'ksu_input_hook', 'ksu_execveat_hook', 'ksu_init_rc_hook']) check(!new RegExp(`\\b${old}\\b`).test(code), `old conflicting hook ${file}:${old}`);
    }
    evidence.push(`${defs.size} reviewed non-deprecated commands; enabled feature paths checked against provider bodies`);
  }
  for (const file of ['drivers/kernelsu/SOURCE', 'drivers/kernelsu/SUSFS_SOURCE', 'scripts/ci/susfs-manifest.json']) {
    if (fs.existsSync(path.join(root, file))) evidence.push(`${file}: sha256=${crypto.createHash('sha256').update(read(file)).digest('hex')} (identity evidence only; pin policy is separate)`);
  }
  if (errors.length) throw Error(`SUSFS static contract FAILED (${manager}, ${enabled ? 'enabled' : 'disabled'}):\n- ${errors.join('\n- ')}`);
  return { manager, susfs: enabled, root, config: cfgPath, evidence, verification: 'static-source-and-config-only', limitations: 'No compile, link, symbol ABI, runtime or boot validation; unknown non-CONFIG preprocessor branches are conservatively retained.' };
}
function main() {
  const args = process.argv.slice(2), options = {};
  for (let i = 0; i < args.length; i += 2) {
    if (!['--manager', '--root', '--config'].includes(args[i]) || !args[i + 1]) throw Error('usage: check-susfs-contract.mjs --manager kernelsu|kernelsu-next|bakasu|finasu [--root path] [--config .config]');
    const key = args[i].slice(2); if (Object.hasOwn(options, key)) throw Error(`duplicate ${args[i]}`); options[key] = args[i + 1];
  }
  console.log(JSON.stringify(verify(options), null, 2));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { main(); } catch (error) { console.error(error.message); process.exitCode = 1; }
}
