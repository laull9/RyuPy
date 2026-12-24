import json,sys
from pathlib import Path
rows=json.loads(Path(sys.argv[1]).read_text())
positive=['old-default','old-order','old-registry','old-re','patterns','module-case','line','order','purge','invalid','message-object','empty-rebound']
for mode in positive:
    assert rows['cp-differential-'+mode]['both_equal'],mode
    for stage in ('jit-','moved-'):
        row=rows[stage+mode]
        assert row['CP39'] and row['CP312'] and row['exit']==0,(stage,mode,row)
for mode in ('rebound','rebound-flag'):
    for stage in ('jit-','moved-'):
        row=rows[stage+mode]
        assert row['exit']==1 and row['stdout_B']==0 and 'NotImplementedError: warnings.filterwarnings: requires actual native re.compile bindings' in row['stderr'],(stage,mode,row)
for stage in ('jit-','moved-'):
    row=rows[stage+'public-filters']
    assert row['exit']==1 and row['stdout_B']==0 and "AttributeError: module 'warnings' has no attribute 'filters'" in row['stderr'],(stage,row)
print('WARN_FILTER_ACTUAL_GATE',json.dumps({'strict_dual_CP':len(positive),'explicit_boundary':2,'old_public_filters_boundary':1,'moved':15},sort_keys=True),flush=True)
