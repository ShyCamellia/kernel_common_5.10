#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
report=Path(os.environ.get('REPORT',root/'build-report')); common=Path(os.environ.get('COMMON',root))
profile=os.environ.get('PROFILE','standard'); data=json.loads((root/'ci/profiles/profiles.json').read_text())
if profile not in data: raise SystemExit('unknown profile: '+profile)
report.mkdir(parents=True,exist_ok=True)
(report/'fragment.config').write_text('\n'.join(data[profile]['fragment'])+'\n' if data[profile]['fragment'] else '')
(report/'profile.json').write_text(json.dumps({'name':profile,**data[profile]},indent=2)+'\n')
if sys.argv[1:] and sys.argv[1]=='verify':
 (report/'profile.verify').write_text('PASS standard unchanged\n' if not data[profile]['fragment'] else 'REVIEW required\n')
