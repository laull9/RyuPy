"""Actual diagnostic near-HWM page composition; no formal speed or RSS ratio."""
import hashlib,json,pathlib,statistics,sys
P=pathlib.Path;out=P(sys.argv[1]);data=P(sys.argv[2]);oracle=P(sys.argv[3])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
pre=json.loads((out/'calibration-pre.json').read_text());post=json.loads((out/'calibration-post.json').read_text())
assert pre['qualified_measurement_method_only'] and post['qualified_measurement_method_only']
floor=max(pre['observed_low_empty_floor_kib'],post['observed_low_empty_floor_kib'])
minimum=max(32768,8*floor)
before=json.loads((out/'memory-before.json').read_text());after=json.loads((out/'memory-after.json').read_text())
assert before['topology']==after['topology']
def memkey(x):return {p:{k:v for k,v in row.items() if k in ('memory.events','memory.max','memory.swap.max')} for p,row in x['memory'].items()}
assert memkey(before)==memkey(after),'memory quota/events changed'
ident=json.loads((out/'identity.json').read_text());frozen=ident['frozen']
assert ident['product']=='72aa23da344f6bd08b9663d7e0ab9a41af8a050b' and ident['tree']=='63eae2d82557fdced51babdcb36d82a52eae8639'
assert not (data.parent/'native-source').exists()
assert files(data)==frozen['data'] and files(data.parent/'oracle')==frozen['oracle']
assert all(files(P(p))==v for p,v in frozen['products'].items())
assert sha(oracle)==ident['oracle_sha']=='687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23'
checks=(out/'diagnostic-output-checks.tsv').read_text().splitlines();assert len(checks)==6
rows=[]
for i,label in enumerate('CRRCCR'):
    n,l,h,num=checks[i].split('\t');assert (int(n),l,h,int(num))==(i,label,ident['oracle_sha'],1449263)
    final=json.loads((out/f'{i}-{label}-final.json').read_text())
    samples=[json.loads(l) for l in (out/f'{i}-{label}-samples.jsonl').read_text().splitlines()]
    assert final['record']=='sampled_child' and final['exit']==0 and final['group_empty'] and ((final['sample_error_errno']==0 and not final['terminal_esrch_exit_proven']) or (final['sample_error_errno']==3 and final['terminal_esrch_exit_proven']))
    assert final['samples']==len(samples)>0 and max(final['parent_pre_ru_kib'],final['parent_pre_hwm_kib'],final['parent_post_ru_kib'],final['parent_post_hwm_kib'])<=8192
    assert final['hwm_kib']>=minimum
    assert all(s['pid']==final['child_pid'] and s['seq']==j for j,s in enumerate(samples))
    assert all(b['monotonic_ns']>=a['monotonic_ns'] for a,b in zip(samples,samples[1:]))
    assert all(s['Rss']>=0 and s['Pss']>=0 and s['Anonymous']>=0 for s in samples)
    near=max(samples,key=lambda s:s['Rss'])
    gap=abs(final['hwm_kib']-near['Rss'])
    tolerance=max(2048,final['hwm_kib']*.05)
    aligned=gap<=tolerance
    row={'index':i,'arm':label,'child_pid':final['child_pid'],'actual_sampled_run_wait4_hwm_kib':final['hwm_kib'],'sample_count':len(samples),'raw_sample_error_errno':final['sample_error_errno'],'terminal_esrch_exit_proven':final['terminal_esrch_exit_proven'],'max_observed_rollup':near,
         'abs_gap_kib':gap,'allowed_gap_kib':tolerance,'qualifies_as_near_HWM_observation':aligned,'lower_bound_only_if_unaligned':not aligned}
    if label=='R':
        d=json.loads((out/f'{i}-{label}-stats.json').read_text())
        for k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2','jit_methods'):assert type(d[k]) in (int,float) and int(d[k])==d[k] and d[k]>=0
        assert d['jit_methods']==0 and d['alloc_bytes']>0
        row['actual_exit_managed_stats']={k:int(d[k]) for k in ('alloc_bytes','heap_bytes','gc0','gc1','gc2')}
        row['heap_bytes_not_peak_live']=True
    rows.append(row);print('ACTUAL_PEAK_PAGE_SAMPLE',json.dumps(row,sort_keys=True))
summary={'all_six_near_HWM':all(r['qualifies_as_near_HWM_observation'] for r in rows),'formal_RSS_ratio':None,'timing_or_speed_measured':False,'managed_live_peak_proven':False}
if summary['all_six_near_HWM']:
    summary['near_HWM_observation_medians_kib']={}
    for arm in ('C','R'):
        selected=[r['max_observed_rollup'] for r in rows if r['arm']==arm]
        shared=set.intersection(*(set(s) for s in selected))
        summary['near_HWM_observation_medians_kib'][arm]={k:statistics.median(s[k] for s in selected) for k in ('Rss','Pss','Pss_Anon','Pss_File','Pss_Shmem','Anonymous','Private_Clean','Private_Dirty','Shared_Clean','Shared_Dirty','Swap','SwapPss') if k in shared}
summary['interpretation']='OS pages near this diagnostic process HWM only; Anonymous is not necessarily managed heap. Exit GC.GetTotalMemory(false) not live peak; cumulative allocation separate.'
(out/'page-composition-summary.json').write_text(json.dumps(summary,sort_keys=True,indent=2)+'\n')
print('ACTUAL_PEAK_PAGE_DIAGNOSTIC',json.dumps(summary,sort_keys=True))
