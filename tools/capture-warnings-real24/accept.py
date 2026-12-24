"""Acceptance of the bounded captureWarnings native contract, never a whole-stdlib claim."""
import json,sys
from pathlib import Path
R=json.loads(Path(sys.argv[1]).read_text())
def sig(row):return tuple(row[n] for n in ('exit','stdout_sha256','stderr_sha256','stdout_B','stderr_B'))
def modes():
    return [k.removeprefix('cp-differential-') for k in R if k.startswith('cp-differential-')]
def rows(mode):
    c=R['cp312-'+mode]; j=R['jit-'+mode]; a=R['moved-'+mode]
    assert R['cp-differential-'+mode]['both_equal'],mode
    assert sig(j)==sig(a),(mode,j,a)
    return c,j
def exact(mode):
    c,j=rows(mode)
    assert c['exit']==0 and sig(c)==sig(j),(mode,c,j)
def guard(mode,detail,code):
    c,j=rows(mode)
    assert c['exit']==0 and sig(c)!=sig(j) and j['exit']==code,(mode,c,j)
    assert detail in j['stdout']+j['stderr'],(mode,j)
    return c,j
def main():
    wanted=['old-default','old-record','old-null','toggle','lazy-null','context-record-first','context-capture-first','context-non-record','stderr-none','rebind-nonempty']
    assert set(modes())==set(wanted)|{'format-order','rebind-getLogger','source-format','public-hook'}
    for m in wanted:exact(m)
    guard('format-order','NotImplementedError: logging.captureWarnings: requires actual native logging.getLogger binding',1)
    guard('rebind-getLogger','NotImplementedError: logging.captureWarnings: requires actual native logging.getLogger binding',1)
    guard('public-hook','NotImplementedError: replacing warnings.showwarning is not supported',1)
    c,j=rows('source-format')
    assert j['exit']==0 and c['exit']==0 and sig(j)!=sig(c) and not j['stderr']
    assert "default-source 'capture_worker.py:5: UserWarning: default-source\\n'" in j['stdout']
    assert "capture-source 'WARNING|py.warnings|capture_worker.py:5: UserWarning: capture-source\\n\\n'" in j['stdout']
    assert 'warnings.warn(text)' in c['stdout'] and '/inputs/capture_worker.py' in c['stdout']
    print('CAPTURE_CORE_ACTUAL_ACCEPTANCE', '10 dual CP', '2 new callable guards', '1 historical public hook guard', '1 raw source-display difference',flush=True)
def extra():
    wanted=['canonical-format','stderr-format','context-raise','format-fails']
    assert set(modes())==set(wanted)|{'rebind-empty-null','rebind-getter-recovery','unknown-capture-flag'}
    for m in wanted:exact(m)
    c,j=guard('rebind-empty-null',"guard logging.captureWarnings: requires actual native logging.NullHandler binding ['format', 'format'] 0",0)
    assert "actual callback ['format', 'format', 'null'] 1" in c['stdout']
    assert "restored ['format', 'format'] 1 True" in j['stdout']
    c,j=guard('rebind-getter-recovery',"guard logging.captureWarnings: requires actual native logging.getLogger binding ['format', 'format'] ''",0)
    assert "actual callback ['format', 'format', 'getter']" in c['stdout']
    assert "restored [] 'WARNING|py.warnings|sys:1: UserWarning: restored\\n\\n'" in j['stdout']
    c,j=guard('unknown-capture-flag','guard logging.captureWarnings: requires ordinary scalar capture argument [] 0',0)
    assert "actual truth ['truth'] 0" in c['stdout']
    print('CAPTURE_EXTRA_ACTUAL_ACCEPTANCE','4 dual CP','3 explicit native guards with no callback consumption',flush=True)
if sys.argv[2]=='core':main()
elif sys.argv[2]=='extra':extra()
else:raise AssertionError(sys.argv[2])
