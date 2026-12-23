#!/usr/bin/env python3
import json,os
from pathlib import Path
root=Path(__file__).resolve().parents[2]; common=Path(os.environ.get('COMMON',root)); report=Path(os.environ.get('REPORT',root/'build-report')); report.mkdir(parents=True,exist_ok=True)
def cfg(k):
 for l in (common/'.config').read_text(errors='replace').splitlines() if (common/'.config').exists() else []:
  if l.startswith(k+'='): return l.split('=',1)[1]
 return 'unknown'
items={'zram':'CONFIG_ZRAM','zsmalloc':'CONFIG_ZSMALLOC','lz4':'CONFIG_CRYPTO_LZ4','lz4k':'CONFIG_LZ4K','oplus_sched_tune':'CONFIG_OPLUS_SCHED_TUNE'}
out={'format':'shiyi-inspector-v1','config':{k:cfg(v) for k,v in items.items()},'note':'运行时模块与真机生效状态需使用 ci/device/probe.sh 验证'}
(report/'inspector.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n'); (report/'inspector.md').write_text('# ShiYi Inspector\n\n'+''.join(f'- {k}: `{v}`\n' for k,v in out['config'].items())+'\n> '+out['note']+'\n')
