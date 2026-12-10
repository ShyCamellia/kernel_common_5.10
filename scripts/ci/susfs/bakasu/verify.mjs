#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0
// Read-only source contract check after applying both patches in an isolated tree.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const [driver,kernel]=process.argv.slice(2);
if (!driver||!kernel) throw Error('Usage: verify.mjs <patched drivers/kernelsu or upstream/kernel> <patched kernel root>');
const read=(base,p)=>fs.readFileSync(path.join(base,p),'utf8');
const dispatch=read(driver,'supercall/dispatch.c');
const defs=read(kernel,'include/linux/susfs_def.h');
const currentCommands=[...defs.matchAll(/^#define\s+(CMD_SUSFS_\w+)\s+0x[\da-f]+([^\n]*)/gmi)].filter(x=>!x[2].includes('deprecated')).map(x=>x[1]);
const cases=[...dispatch.matchAll(/case\s+(CMD_SUSFS_\w+)\s*:/g)].map(x=>x[1]);
const deprecated=['CMD_SUSFS_ADD_SUS_MOUNT','CMD_SUSFS_ADD_TRY_UMOUNT','CMD_SUSFS_RUN_TRY_UMOUNT','CMD_SUSFS_SHOW_SUS_SU_WORKING_MODE','CMD_SUSFS_IS_SUS_SU_READY','CMD_SUSFS_SUS_SU'];
const commands=currentCommands.filter(x=>!deprecated.includes(x));
for(const cmd of commands) assert(cases.includes(cmd),'missing command '+cmd);
assert.equal(new Set(cases).size,cases.length,'duplicate SUSFS command');
const dp=read(driver,'selinux/sepolicy.c');for(const symbol of ['susfs_add_sus_type','susfs_add_sus_avd_allowed_by_type'])assert(new RegExp(symbol+'\\(').test(dp),'missing registration '+symbol);
const r=read(driver,'selinux/rules.c');assert(r.includes('"zygote", "labeledfs", "filesystem", "unmount"'));assert(r.match(/cache_sid\(\)/g)?.length>=2,'missing SID refresh on policy updates');
const packages=read(driver,'manager/throne_tracker.c');assert(packages.includes('susfs_parse_priority_app_strings()')&&packages.includes('susfs_parse_sus_path_app_strings()'),'missing UID refresh in the actual 5.10 Inline package tracker');
const s=read(driver,'feature/sucompat.c');assert(s.includes('ksu_handle_execveat_ksud(filename, argv, envp, flags)'),'missing Baka boot/ksud lifecycle');assert(s.includes('clear_thread_flag(TIF_PROC_IN_KSU_EXECVE)'),'stale su exec mark');assert(/if \(retval && \*retval < 0\)\s+return 0;/.test(s),'failed exec can install su FD');
const ex=read(kernel,'fs/exec.c');assert(ex.includes('!defined(CONFIG_KSU_SUSFS_BAKASU)'),'Fina runner not isolated');assert(ex.includes('is_su_session = !ksu_handle_execveat(&fd, &filename, &argv, &envp, &flags)'),'missing Baka boot exec dispatch');
const rd=read(kernel,'fs/read_write.c');assert(rd.includes('ksu_handle_sys_read(fd, &buf, &count)'),'Baka read ABI mismatch');
for(const [file,name]of [['runtime/ksud_integration.c','ksu_handle_vfs_fstat'],['runtime/ksud_integration.c','ksu_handle_input_handle_event'],['hook/setuid_hook.c','ksu_handle_setresuid'],['supercall/supercall.c','ksu_handle_sys_reboot']])assert(read(driver,file).includes(name+'('),'missing direct entry '+name);
console.log('PASS Baka Inline source contract:',commands.length,'provider commands, SELinux registration, boot lifecycle, failed exec cleanup, read ABI');
